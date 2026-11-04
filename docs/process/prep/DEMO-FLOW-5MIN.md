# 现场演示流程（固定顺序，5 分钟）

> 目的：让评委在**自己手上**看到能跑的东西，而不是听我们说。
> 每一步都给出「失败时怎么办」，现场不慌。

## 0. 开场（20 秒，不放 PPT）

> 早上五台设备要一起决定走哪条路。难点不是连不上，是意见不一致时谁说了算。
> 我们做的事：让每台设备都能反对，但反对必须带证据。

## 1. 干净 clone 跑测试（90 秒）—— 证明"拿到手就能跑"

```bash
git clone <仓库地址> && cd OH-CoBid-Lite
python -m pytest -q --ignore=tests/test_bridge_channel_evidence.py   --ignore=tests/test_robustness.py --ignore=tests/test_l4_gateway_relay.py   # 约 53 秒
python tools/check_links.py                                                  # 期望：死链 0，结论 △ 通过
python ohos-app/verify-structure.py                                          # 87 项
python ohos-app/contract-test.py                                             # 15 项
```

- **失败时**：说明是干净 clone 的**首次**运行，直接给评委看 `results/` 里已存的 `e2e.json` 原始数据。
- **不要说**「在我机器上是好的」。

## 2. 难题集数据（60 秒）—— 最硬的差异点

打开 [`results/hard-10-ANALYSIS-3SEED.md`](../../../results/hard-10-ANALYSIS-3SEED.md)：

> 单 Agent 漏检率：未检出/**全部运行** **0.6000 / 0.6000 / 0.6000**；未检出/**错误数** **1.0000 / 1.0000 / 1.0000**
> 全机制：两个口径都是 **0.0000 / 0.0000 / 0.0000**

一句话：**简单题上成功率都到顶看不出差别；把题变难，单 Agent 的错误 12 个里头 12 个没人发现（100%），我们一个都没放过。**

> 不要把这句说成「单 Agent 60% 的错误没人发现」—— 0.6000 的分母是**全部运行**，
> 不是**错误数**。按错误数算是 100%。见 `docs/results/UNDETECTED-ERROR-TWO-DENOMINATORS.md`。

- **追问「题是不是挑的」**：`datasets/tasks_hard_v1.json` 10 道题全在仓库，`tools/build_hard_tasks.py` 是生成脚本，expected 由代码算出并逐题过 validator 自检。
- **追问「seed 是不是挑的」**：三份 `e2e.json` 分别在 `results/hard-b{1,2,3}`、`-s2`、`-s3` 里。

## 3. 只读看板（60 秒）

```bash
python tools/dashboard_v2_server.py      # 打开提示的地址
```

- 「成本对比」页是**已有 artifact 的只读呈现**，不是现场算的；
- 侧栏会显示**访问终端的真实 User-Agent**（手机/平板访问时即出现设备信息）。

## 4. 真机留证（60 秒）

```bash
hdc list targets                          # 应列出设备
type logs\run-once-audit.jsonl           # 服务端写的审计流水（该文件不入库）
```

- **口径**：鸿蒙端是**交互控制台 + 传输通道**，协商在主机侧；**未在 OpenHarmony 真机部署**。
- **追问「App 用了分布式能力吗」**：
  「OpenHarmony 分布式能力只经 ArkTS 暴露、无 Python 绑定；我们把协议与传输解耦，是**刻意的架构决策**，传输层已有冻结的桥（`bridge-channel-v1.0-verified` / `cb285c3`，4 条 / 808 字节 / 零丢包）。」

## 5. 出示 KEPT 清单（30 秒）—— 证明我们没藏东西

打开 [`adapters/ohos/evidence/qemu-runs-KEPT.md`](../../../adapters/ohos/evidence/qemu-runs-KEPT.md)：

> 清理时保留了被证据文档点名的 7 轮 QEMU 运行；删除的 113 轮名单也在这份文件里，原始内容仍在 git 历史中可回溯。

## 红线（现场绝对不说的话）

1. 「900 次实验跑在跨设备上」→ 实际**全部在 loopback**，跨设备由冻结的桥单独主张；
2. 「L4 决策是真实模型在设备上做的」→ **决策是 mock**；
3. 「我们在 OpenHarmony 真机部署了」→ **未部署**；
4. 任何百分比 token 节省 → 只给表格与来源。

---
