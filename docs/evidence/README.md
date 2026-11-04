# 证据报告

每个结论的出处。返回总索引 → [`../README.md`](../README.md)

本目录有两类东西：

1. **报告**（`.md`）—— 人写的分析，下表逐个列出；
2. **原始产物**（`.txt` / `.jpeg` / `.jpg` / `.json` / `.log`）—— 设备与工具的直接输出，**不逐条列**，
   按下面的命名规则说明。它们被报告正文引用，引用位置在那里。

## 先看这两份

| 文档 | 讲什么 |
|---|---|
| [`NUMBER-PROVENANCE.md`](NUMBER-PROVENANCE.md) | 每个数字怎么算出来的 |
| [`CLAIM-EVIDENCE-MATRIX.md`](CLAIM-EVIDENCE-MATRIX.md) | 主张 → 证据的索引 |

## 其余报告（按主题）

| 文档 | 讲什么 |
|---|---|
| [`ADAPTATION-EVIDENCE.md`](ADAPTATION-EVIDENCE.md) | OpenHarmony 适配证据表 |
| [`CROSS-NODE-EVIDENCE.md`](CROSS-NODE-EVIDENCE.md) | 跨节点通信：节点标识 / 消息追踪 / 双向收发 |
| [`C-BRIDGE-RECONNECT.md`](C-BRIDGE-RECONNECT.md) | C 桥断线重连 |
| [`NATIVE-TIMELINE.md`](NATIVE-TIMELINE.md) | 原生层总账 |
| [`DEVICE-PERFORMANCE.md`](DEVICE-PERFORMANCE.md) | 设备侧性能与稳定性实测 |
| [`OHOS-SCOREBOARD.md`](OHOS-SCOREBOARD.md) | 鸿蒙含量计分板 |
| [`SELF-PROVING-EXPERIMENT.md`](SELF-PROVING-EXPERIMENT.md) | 独立校验器实测：1,264 个任务文件重评 |
| [`SELF-PROVING-VALIDATOR.md`](SELF-PROVING-VALIDATOR.md) | 不依赖标准答案的在线校验器 |
| [`THRESHOLD-SENSITIVITY.md`](THRESHOLD-SENSITIVITY.md) | 阻断阈值 0.6 的敏感性与边界 |
| [`VDR-GATE-AUDIT.md`](VDR-GATE-AUDIT.md) | VDR 异议门控审计 |
| [`E2E-CLICK-EVIDENCE.md`](E2E-CLICK-EVIDENCE.md) | 端到端截图证据：真实点击 → 请求 → 界面更新 |
| [`EMULATOR-NEW-BUILD-EVIDENCE.md`](EMULATOR-NEW-BUILD-EVIDENCE.md) | 模拟器上新构建的实机证据 |
| [`RESOURCE-BENCHMARK-2026-10-30.md`](RESOURCE-BENCHMARK-2026-10-30.md) | 资源开销基准 |

## 原始产物（按命名规则）

这些是**设备与工具的直接输出**，不逐条列 —— 被上面那些报告的正文按文件名引用。

| 前缀 | 是什么 | 数量 |
|---|---|---:|
| `hilog-*` | hilog 实录（按业务事件分：`appevent` / `bid-vectors` / `c0b1-business` / `c13-*` / `cross-device-vdr` / `cross-node-agent` 等）| 16 |
| `emulator-*` | 模拟器截图（`.jpeg`）与终端输出（`.txt`），带时间戳 | 15 |
| `harmonyos-*` | 早期 HarmonyOS 终端截图（`.jpg`）与访问日志（`.json`） | 5 |
| `offline-dp-demo-*` | 端侧离线 DP 演示的六张截图：`before` / `form` / `run` / `hmac` / `final` / `strategy` | 6 |
| `ohos-*build*.log` · `ohos-testrun-*` | 构建与测试运行日志 | 3 |
| `hlog-ocvdr-fixture-*` · `hlog-ocmac-*` | 复用演示与 HMAC 的 hilog 实录 | 2 |
| `hypium-16-tests-*` | hypium 16 条单测的设备实录 | 1 |
| `reuse-fixture-*` | 另一个包名的 app（一行依赖）走同一门控的前后对比 | 2 |
| `uitest-*` | UI 测试的 JSON 结果：网关启动 / 权限拒绝 / 分布式演示 | 3 |
| `dual-device-*` | 双设备 A→B 协商的完整记录 | 1 |
| `screens/` | README 与文档正文引用的成品截图 | 目录 |
| `formal/` | TLA+ 形式化验证的 TLC 输出 | 目录 |
| `latest/` | 最近一次运行的软链式快照 | 目录 |

**为什么要保留失败的运行**：它们是「被推翻的假设」那几节的原始记录。
某次运行成没成功，看它自己带的判定文件，不看目录名。

## 引用约定

正文引用这些产物时**用相对文件名**，不要用绝对路径 —— 绝对路径在别人的机器上一律失效。
`python tools/check_links.py` 会查 `../../` 越界与死链。
