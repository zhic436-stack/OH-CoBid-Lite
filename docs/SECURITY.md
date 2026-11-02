# 部署安全与故障可诊断性

> 对应评审第 14 条：密钥泄露、请求失败、服务不可用，都可能让演示和复现失败。
> 本文逐条核实并给出证据。

## 一、仓库与历史里有没有真实 API Key

**结论：没有。** 实测三项：

| 检查 | 方法 | 结果 |
| --- | --- | --- |
| 工作区文件内容 | 正则扫 `sk-…` / `AKIA…` / `ghp_…` / `key.secret` 四种模式 | 命中 **4 处，全部在本地 `.env`** |
| `.env` 是否被跟踪 | `git ls-files .env` | **未跟踪** |
| `.env` 是否进过历史 | `git log --all -- .env` | **0 条提交** |
| 历史里涉及 env/secrets 的路径 | `git rev-list --all --objects` 过滤 | **只有 `.env.example`** |
| `.env.example` 内容 | 读取 | `DEEPSEEK_API_KEY=`（**空值**） |

⇒ **本地 `.env` 里的 4 个 key 从未被提交**，公开仓库里没有任何真实凭据。

### 我们做的防护

```
.gitignore 里有 .env
.env.example 里有注释：「.env 已被 .gitignore 忽略，请不要把它提交进仓库」
```

### 仍需注意

- 这 4 个 key 在**本地磁盘**上，任何能读本机文件的人都能拿到；
- 如果这些 key 曾经截图、贴到聊天里，应当**轮换**（这一点我们自己做不到，需要你在平台上操作）。

## 二、超时、错误分类与受控重试

代码位置：`src/ohcobid/llm/openai_compatible.py`

| 机制 | 实现 |
| --- | --- |
| 超时 | `timeout: float = 60.0`（可配置） |
| 重试退避 | `retry_backoff: float = 1.0`（指数退避） |
| 失败统一包装 | 超时、限流、网络中断都变成 `LLMResponse.error`，由基类捕获 |
| 上层记账 | 统一按 **F3 Execution Error** 记账 |

设计意图（代码注释原文）：

> 一次网络抖动不该毁掉整轮批量实验。

## 三、失败时不会静默返回"成功"

这是评审最关心的一条。核实结果：

`src/ohcobid/evaluation/metrics.py:101-107`：

```python
if execution_error is not None:
    return CheckOutcome(ok=False, kind=FatalErrorKind.F3_EXECUTION, reason=execution_error, verifiable=False)
```

⇒ **执行失败时 `ok=False`，不会当作成功**。
⇒ 上层 `error_detected`（`metrics.py:156`）只在 `outcome.ok` 为真时才不标记，所以**执行错误不会被算成"答对了"**。

**没有"失败但返回 lock"的路径**：G3 的 `lock_disputed` 与执行的 `ok` 是两个独立字段，
执行失败时 `ok=False` 已经决定了它不计入成功。

## 四、断网 / 超时 / 额度不足时的表现

| 条件 | 系统行为 | 能否诊断 |
| --- | --- | --- |
| 断网 | `LLMResponse.error` 带 `kind`，任务记为 `F3_EXECUTION` | 看 `error_kind` |
| API 超时（>60s） | 同上 | 是 |
| 额度不足 | 服务端返回错误 → `LLMResponse.error` | 是 |
| 传输中断（设备侧） | `recv(timeout)` 返回 `None` → `CheckStatus.DISPUTED` + trace「未收到结果（F3）」 | trace 里能看到 |

**这四种情况的共同点：都不会静默成功。**

## 五、这批实验里实际发生过几次失败

**300 次难题集运行中：`retries = 0`、`transport_failures = 0`、`broadcast_drops = 0`。**

⇒ 说明这一批**没有触发过任何失败路径**。
⇒ 这不是"系统不会失败"，而是 `temperature = 0` + 全 loopback 的条件下没遇到。
⇒ **真实网络下的失败率我们给不出数据**——这是 `docs/COST-LATENCY.md` 第六节登记的缺口。

## 六、演示时的降级预案

| 风险 | 预案 |
| --- | --- |
| 现场 API 不可用 | `tools/demo_g3.py` 是**离线**的（零模型调用），演示走它 |
| 网络断 | 演示视频可离线播放；截图与终端日志已入库 |
| 额度耗尽 | 离线演示不受影响；真实实验需要重新充值，不在演示链路上 |

## 七、复现本文的检查

```bash
# 1) 扫描工作区是否藏 key（只报 .env 就安全）
grep -rIlE "sk-[A-Za-z0-9]{20,}" --exclude-dir=.git . || echo "无命中"

# 2) 确认 .env 从未提交
git log --all --oneline -- .env        # 应为空

# 3) 确认 .env.example 是空值
grep DEEPSEEK_API_KEY .env.example      # 应为 DEEPSEEK_API_KEY=
```
