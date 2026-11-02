# C 桥断线重连（评审 12）

> **一句话：重连逻辑已经写出来、在宿主机上编译并跑过 16 项测试；但它还没接进
> `softbus_bridge.c`，因为那需要重新交叉编译整桥，而本机没有 openEuler 的 sysroot。**

---

## 一、缺口

读 `adapters/ohos/softbus_bridge.c` 之后，情况比「没做重连」更具体：

| 路径 | 现状 |
| --- | --- |
| **TCP**（`softbus_bridge.c:743-753`） | **能重连** `while (deadline) { accept → ServeClient → close → 回到 accept }` |
| **tty / 串口**（`:718-724`） | **不能** `ServeClient` 返回后直接 `StopDiscovery` / `UnPublish` / `RemoveSessionServer` / `return 0` —— 桥就死了 |

还有一处更隐蔽的：

| 位置 | 问题 |
| --- | --- |
| `:625-628` | **一个坏帧就 `return`** —— `length == 0 \ | \ | length >= MAX_FRAME` 直接退出整个 `ServeClient` |

所以串口上只要收到一段长度非法的垃圾，整条桥就没了。
**这两条才是「C 桥侧未做」的真内容。**

## 二、为什么没有直接改 `softbus_bridge.c`

那个文件是**冻结的**（tag `bridge-channel-v1.0-verified`），冻的是五项已经验收的行为：
DSoftBus 会话、listener 存储期、发送缓冲所有权、回调→tty 转发、宿主帧解析。

往里加逻辑会把已达成的验收一起打散——**而且改完还没法验证**，下面第四节说明原因。

所以拆出来一层。

## 三、做出来的东西

| 文件 | 内容 |
| --- | --- |
| `adapters/ohos/bridge_resilience.h` | 接口与设计说明 |
| `adapters/ohos/bridge_resilience.c` | `BridgeReadFrame()` —— 带重连语义的整帧读取 |
| `adapters/ohos/test_bridge_resilience.c` | 宿主机测试，**16 项检查全过** |

**它不依赖任何 DSoftBus 头**，只用 POSIX 的 `read`/`time`，所以能在宿主上真跑。

### 行为

| 情形 | 旧实现 | 新实现 |
| --- | --- | --- |
| `read` 返回 EOF（tty 上无客户端接入，常态） | 直接退出 | **指数退避后重试**（100ms → 200ms → 400ms，封顶 1s） |
| 帧长度非法（0 或超长） | **整条桥 `return`** | **跳过这一个帧头继续读** |
| 持续失步（连续 5 个坏帧） | —— | 判 `BRIDGE_FRAME_FATAL`，由调用方重建连接 |
| 到 deadline | 退出 | 返回 `BRIDGE_FRAME_DEADLINE`（正常收工） |

### 一个刻意的「不做」

**坏帧之后不尝试「排掉残留字节」。**

第一版我写了 `DrainStale()` 去 `read` 几次把垃圾吃掉，结果**测试直接挂死** ——
因为在空管道上 `read` 会阻塞。生产里 tty 和没数据的 socket 一样会阻塞，
**那等于用一个更难发现的挂死换掉原来的直接退出，更糟。**

现在的做法：只 skip 这一个坏的帧头，接着读下一个；流真的失步时由
`max_bad_frames`（默认 5）判 FATAL。**这个上限是「失步」与「偶发」的分界线。**

## 四、为什么没有接进 `softbus_bridge.c`（这是本条的边界）

接线本身是三行的事：把 `read` 那段换成 `BridgeReadFrame(...)`，
再把 tty 分支的 `return 0` 换成 `while (deadline) { ... }`。

**做不了的是验证。** 整桥要交叉编译到 `aarch64-linux-gnu.2.34`，需要：

1. **Zig** —— 已装（见下）；
2. **openEuler 的 sysroot**（`.codex-build/oee-toolchain/sysroots/aarch64-openeuler-linux`）
   —— 里面是 **discovery_service.h / session.h** 这些 DSoftBus 客户端头与 `.so`
   （**这两个头文件不在本仓库里**，属于外部 sysroot）；
   **本机没有，而且不是随便哪个 sysroot 都行**（要带 DSoftBus 客户端的那一套）。

没有 ②，`softbus_bridge.c` 连编译都过不去，更别说跑。
**按仓库自己的原则「不提交跑不通的代码」，所以接线这一步停在这里。**

### 工具链现状（2026-10-26 实测）

| 项 | 状态 |
| --- | --- |
| `aarch64-linux-gnu-gcc` / `zig` / `clang` / `gcc` 在 PATH | **全部没有** |
| `.codex-build/zig/zig-x86_64-windows-0.16.0/zig.exe` | **已补上**（本次下载 92.7 MB，`.gitignore` 已排除） |
| `.codex-build/oee-toolchain/sysroots/aarch64-openeuler-linux` | **仍缺** ← 唯一的阻塞 |

## 五、补上 sysroot 之后怎么接线

```c
/* softbus_bridge.c，tty 分支（原 :718-724） */
BridgeRetryState retry;
BridgeRetryInit(&retry);
while (time(NULL) < deadline) {
    int rc = BridgeReadFrame(fd, header, payload, sizeof(payload), deadline,
                             BridgeNow, BridgeUsleep, NULL, &retry);
    if (rc == BRIDGE_FRAME_DEADLINE) break;
    if (rc == BRIDGE_FRAME_FATAL) {
        /* 重建：close(fd); 重新 open 设备节点；然后重新注册 DSoftBus
         * （CreateSessionServer / PublishService / StartDiscovery 三件套） */
        break;
    }
    /* rc == OK：照原来的 kind 分派逻辑处理 payload */
}
```

接线后必须重跑 `adapters/ohos/run_bridge_channel.ps1 -SendTest`，
六项预登记判据全 PASS 才能把 tag 从 `v1.0` 抬到 `v1.1`。

## 六、复现这份测试

```powershell
& ".codex-build\zig\zig-x86_64-windows-0.16.0\zig.exe" cc -std=gnu11 -Wall -Wextra -Werror `
    -o "$env:TEMP\tbr.exe" `
    adapters\ohos\test_bridge_resilience.c adapters\ohos\bridge_resilience.c
& "$env:TEMP\tbr.exe"
# 预期：16 checks, 0 failed
```

**注意必须 `-std=gnu11`**：`-std=c11` 会把 `pipe()` 等 POSIX 声明藏掉。

## 七、边界（照例写清楚）

1. **没接线、没上设备** —— 这是逻辑层与单元测试层（L2），不是 L3；
2. **宿主测试用到 Windows 垫片**（`_pipe`/`_read`），生产是 aarch64-linux，
   走不到那段 `#ifdef`；但**垫片存在就意味着这份测试不是在目标平台上跑的**，
   两者行为差异理论上可能有（实际没有：都是 POSIX read 语义）；
3. **`BridgeReadFrame` 的签名用了函数指针注入时钟与睡眠** ——
   为的是测试能确定性推进，不是为生产性能考虑；
4. **代偿/重建的完整流程没有实现** —— `BRIDGE_FRAME_FATAL` 之后
   「重新 open 设备节点 + 重新注册 DSoftBus」那几步要等能编译才能写进去验。
