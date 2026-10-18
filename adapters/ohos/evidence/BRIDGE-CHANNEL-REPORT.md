# 宿主 ↔ 客户机字节通道验证报告（QEMU pci-serial）


## 一、这套通道是什么

    Python（宿主，`adapters/ohos/bridge_host.py`，**监听方**）
        ▲ ▼   TCP 127.0.0.1:19627 / 19628（QEMU 以 client 模式**反连**）
    QEMU chardev（`socket`）→ `-device pci-serial`（16550）
        ▲ ▼
    客户机 `/dev/ttyS0`（内核 `8250_pci`；`/proc/tty/driver/serial` 第 0 行 `uart:16550A port:00001000 irq:49`）
        ▲ ▼
    `softbus_bridge`（设备侧桥，帧格式 `[4 字节大端长度][UTF-8 JSON]`）

为什么不用 `-netdev user` hostfwd：见 L3-REPORT 第十七节（slirp 在本配置下 ARP 不通，已否定）。

## 二、判定（预先登记的判据：宿主收到 `devices` 应答）

证据目录：`evidence/qemu-runs/20260916-123832-bridge/`

> **引用更正（2026-09-16）**：本节原先写的是 `20260916-123124-bridge`。那个目录的
> `verdict.txt` 是 `CHANNEL_OK=False / VERDICT=BRIDGE_CHANNEL_FAILED`，`host-bridge.log` 里
> 只有 `HOST_DISCOVER`、**没有**下面引用的 `HOST_DONE ... devices=True` ， 拿失败运行去支撑
> 「已验证」的结论，是证据链里最不能留的错。逐行比对 `host-bridge.log` 后确认本节证据实际来自
> `20260916-123832-bridge`（12:38 起跑、12:39 落判，`CHANNEL_OK=True`）。错因是落笔时把目录名
> 写成了相邻一次的失败运行。现在成功那条与失败的反例**都已登记**进 `evidence/citations.json`，
> 由 `tools/check_evidence_citations.py` 逐条核对，「拿失败运行当成功证据」不再依赖人眼。

    宿主侧（host-bridge.log / host-bridge.json）
      HOST_LISTEN port=19627 / port=19628
      HOST_ACCEPT port=19627 / port=19628          ← QEMU 反连成功
      HOST_DISCOVER port=19627 devices=0 reply={"kind": "devices", "devices": []}
      HOST_DISCOVER port=19628 devices=0 reply={"kind": "devices", "devices": []}
      HOST_DONE port=19627 devices=True / port=19628 devices=True
    客户机侧（bridge-log-12346.log / bridge-log-12347.log）
      BRIDGE_RAW_MODE path=/dev/ttyS0 tcsetattr=0 errno=2
      BRIDGE_TERMIOS icanon=0 echo=0 isig=0 vmin=1 vtime=0
      BRIDGE_CHANNEL path=/dev/ttyS0 seconds=240
      BRIDGE_HELLO
      BRIDGE_DISCOVER devices=0

判定：`VERDICT=BRIDGE_CHANNEL_VERIFIED`。
**宿主→客户机→宿主 一次完整往返，两个节点各自独立成立。**

## 三、修掉的两个真 bug（都在设备侧桥里）

1. **`recv()`/`send()` 用在了字符设备上**（`softbus_bridge.c`）。
   字符设备不是 socket，`recv()` 立即以 ENOTSOCK 失败返回 -1；叠加为修「桥秒退」而加的
   EOF 容忍重试，故障形态变成**每 100ms 静默重试、永不报错、永不读到**。
   证据：宿主发 229 字节、客人 UART `rx:229`（硬件计数器完全对上），而桥日志**一条数据行都没有**。
   证据目录：`evidence/qemu-runs/20260916-122135-serial-diag/`（`verdict.txt` 同时给出宿主侧
   `HOST_RAW_RX_LEN=32` 与客人侧 `tx:32 rx:229`，两个来源各记各的，不互相顶替）。
   修法：统一改用 `read`/`write`（socket 上二者与 `recv`/`send(...,0)` 等价），
   并让首次读错误必须打印 `BRIDGE_READ_ERROR errno=N`，重试必须伴随可观测的失败信号。

2. **JSON 字段标记不匹配**。桥用字面量 `"kind":"` 搜索，而 Python `json.dumps` 默认输出
   `{"kind": "hello"}`（冒号后有空格），于是每一帧都解析失败：日志表现为 `BRIDGE_KIND_MISSING` ×13
   （正好等于重试次数）。修法：宿主改用紧凑分隔符 `separators=(",", ":")`，桥侧同时容忍冒号后空白，
   并把「线上字节必须含 `"kind":"`」钉进回归测试。

## 四、同一轮里被测装置本身骗过我三次（都记下来）

1. **chardev 方向**：QEMU `server=on` 的监听是一次性的，被一次 connect/disconnect 就毁掉，
   客户机 tty 此后恒 EOF（桥随即自杀）。改为宿主持有监听、QEMU 反连。
   附带发现：**本机 QEMU 构建拒绝 `reconnect`**（`Invalid parameter 'reconnect'`）。
2. **网络模式**：`run_qemu_pair.ps1` 默认 `Multicast`，本机 `bind 230.0.0.1` 失败；
   L3 一直显式用 `-NetworkMode Socket`，本轮统一。
3. **判定脚本自己读早了结果文件**（文件刚创建还没写完）→ 通道已通的两次运行仍报 FAILED。
   现在改为 `WaitForExit` + 带重试的解析。

## 五、被推翻的假设（避免下次重犯）

- 「宿主 connect 成功 = 通道可用」，否，见第三节。
- 「桥开在 `/dev/ttyS1`」，否，ttyS1..3 是 `uart:unknown` 的空节点，真端口是 `/dev/ttyS0`。
- 「规范模式（canonical）让 `read()` 不返回」，**否**。桥自证：`tcsetattr=0`、
  `icanon=0 echo=0 isig=0 vmin=1 vtime=0`，且带换行的变体也无效。

## 六、残留反对与边界（引用结论时必须一起写）

1. 本报告验证的是**传输通道**：`devices=[]` 是因为本轮没有跑 CoAP 发现，`HOST_DISCOVER devices=0`
   表示桥如实回报「当前 0 个设备」。**不等于发现了对端**，发现能力另见 L3 报告。
2. 本报告对应的早期桥版本中，`send` 仍是桩（`BRIDGE_SEND_UNSUPPORTED`）。后续 C 桥已接入
   DSoftBus session，并在 `20260921-223749-l4` 完成 L4 mock 协商验收；请以该运行目录的
   `node*-l4-bridge.log`、`l4-relay.json` 与 `l4-verdict.json` 为准。
3. 全部结论仅适用于 **openEuler Embedded 的 DSoftBus 兼容栈跑在 QEMU 上**，
   **不是 OpenHarmony 真机**。
4. 通道依赖 QEMU chardev 与 `pci-serial`：真机上应改用真实串口/USB 转串口或网络通道，行为需重测。

## 七、复现

    # 一键：停旧对 → 等端口真可绑 → 宿主监听 → 起 QEMU(Socket + 反向 chardev)
    #      → provision → 部署桥 → /dev/ttyS0 起桥 → 放行 → 判定
    pwsh adapters/ohos/run_bridge_channel.ps1

    # 方向性诊断（三个独立计数器：宿主原始字节 / 客户机 UART rx·tx / 桥日志）
    pwsh adapters/ohos/diagnose_serial_channel.ps1

## 八、本轮新增的回归测试

`tests/test_bridge_channel_evidence.py`（7 项，全过），核心是**反假成功**：
静默对端必须判失败、原始字节数不得为空成功、go 之前一个字节都不许发、
线上字节必须匹配桥的解析标记、以及 hello 不得被当作需要应答的握手
（产品契约见 `src/ohcobid/transport/dsoftbus.py`：hello 只发不等，`discover`→`devices` 才是活性判据）。

## 九、证据引用索引（机器可核验）

本报告在提交面引用的每一个证据目录都登记在 `evidence/citations.json`，
由 `tools/check_evidence_citations.py` 核对「断言 → 目录 → 期望裁决 → 是否已入库」：

| 章节 | 证据目录 | 期望裁决 |
|---|---|---|
| 二 | `evidence/qemu-runs/20260916-123832-bridge/` | `CHANNEL_OK=True`、`VERDICT=BRIDGE_CHANNEL_VERIFIED`、两个端口各 `HOST_DONE ... devices=True` |
| 二（反例，曾被误引） | `evidence/qemu-runs/20260916-123124-bridge/` | `CHANNEL_OK=False`、`VERDICT=BRIDGE_CHANNEL_FAILED`，且 `host-bridge.log` **不含** `HOST_DONE` |
| 三 | `evidence/qemu-runs/20260916-122135-serial-diag/` | 客人 UART `rx:229`、宿主 `HOST_RAW_RX_LEN=32` |

    python tools/check_evidence_citations.py

**本报告的现行验收判据已升级为六项跑前预登记判据**（`OPEN_OK` / `CALLBACK_ENTER` /
`CALLBACK_BODY` / `TTY_FORWARD` / `recv_frames` / `bad_frames=0`），那一轮证据在
`evidence/qemu-runs/20260916-200336-bridge/`，登记在 `bridge-six-criteria` 条目下。
本报告一至八节记录的是**六项判据之前**的通道打通过程，两者不要混引。
