# 现场演示流程（固定顺序，5 分钟）

> 目的：让评委在**自己手上**看到能跑的东西，而不是听我们说。
> 每一步都给出「失败时怎么办」，现场不慌。

## 0. 开场（20 秒，不放 PPT）

> 早上五台设备要一起决定走哪条路。难点不是连不上，是意见不一致时谁说了算。
> 我们做的事：让每台设备都能反对，但反对必须带证据。

## 1. 当场跑三个「看得见结论」的（60 秒）—— 别跑全量

**2026-11-20 重排。** 原来这一步是「干净 clone 跑整套 pytest，约 53 秒」，
现在实测 **78 秒**（测试从 889 涨上来了），**台上 78 秒全是干等，不能这么演**。

换成三个加起来 **6 秒**的，每个都当场出结论：

```bash
# ① 0.2 秒：评委给答案，门控当场判（让评委说一个数，填进去）
python tools/demo_live.py --answer '{"x":13,"y":12,"z":12}'   # 锁不上
python tools/demo_live.py --answer '{"x":6,"y":12,"z":12}'    # 可以锁

# ② 2.6 秒：Python / ArkTS / C 三份实现，15 条行为逐条一致
python -m pytest -q tests/test_vdr_behavior_conformance.py

# ③ 3.1 秒：10,000 轮并发，零静默损坏
python -m pytest -q tests/test_concurrency_consistency.py
```

想让评委看「拿手就能跑」，用**上面第② ③ 条**——它们本身就是测试，
不需要再等整套跑完。要不要现场 `git clone` 一份新的，看时间够不够；
不够就直说「这是干净 clone 跑过的，原始输出在 `results/`」，**不要假装刚 clone**。

- **失败时**：直接给评委看 `results/` 里已存的 `e2e.json` 原始数据。
- **不要说**「在我机器上是好的」。

## 1b. 鸿蒙侧检查（20 秒，可选）

```bash
python ohos-app/verify-structure.py    # 105 项（旧文档写 87，已过时）
python ohos-app/contract-test.py       # 15 项
```

这两条是 3 秒级的，串在第 1 步后面不拖时间。**105 不是 87** ——
2026-11 之前一直是 87，结构检查加了一批之后变成 105，旧演示稿没跟着改。

## 2. 难题集数据（60 秒）—— 最硬的差异点

打开 [`results/hard-10-ANALYSIS-3SEED.md`](../../../results/hard-10-ANALYSIS-3SEED.md)：

> 单 Agent 漏检率：未检出/**全部运行** **0.6000 / 0.6000 / 0.6000**；未检出/**错误数** **1.0000 / 1.0000 / 1.0000**
> 全机制：两个口径都是 **0.0000 / 0.0000 / 0.0000**

一句话：**简单题上成功率都到顶看不出差别；把题变难，单 Agent 的错误 12 个里头 12 个没人发现（100%），我们一个都没放过。**

> 不要把这句说成「单 Agent 60% 的错误没人发现」—— 0.6000 的分母是**全部运行**，
> 不是**错误数**。按错误数算是 100%。见 `docs/results/UNDETECTED-ERROR-TWO-DENOMINATORS.md`。

- **追问「题是不是挑的」**：`datasets/tasks_hard_v1.json` 10 道题全在仓库，`tools/build_hard_tasks.py` 是生成脚本，expected 由代码算出并逐题过 validator 自检。
- **追问「seed 是不是挑的」**：三份 `e2e.json` 分别在 `results/hard-b{1,2,3}`、`-s2`、`-s3` 里。

> ⚠️ **这里有两套题，别混。**
> 上面 `hard-10` 是 **10 道题**的老批次；仓库主表（README / 作品简介）用的是
> **`hard_v2`，20 道题 × 3 seed = 60 次**，数字是 **错答进入执行 0.0000，Debate 0.5167**。
> 评委若拿 README 对，说「10 道」会对不上。**现场统一说 20 题那套**，
> 除非他明确问最早那批。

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
