# engine/ 目录说明

> 这个目录是引擎全量：源码、测试、报告、证据。**打开时会看到很多 `_fire_rNNN.py`，它们是证据，不是垃圾。**
> 本文件解释为什么目录长这样，以及从哪里开始读。

## 一分钟看懂

| 你想做什么 | 从这里开始 |
|---|---|
| 看引擎做了什么 | [`EVIDENCE-RUNS/r191/`](EVIDENCE-RUNS/r191)（一次完整跑：24/24 闭包审计）|
| 看机制设计 | 根目录 [`ENGINE-OVERVIEW.md`](../ENGINE-OVERVIEW.md) |
| 跑测试 | 仓库根 `python -m pytest -q`（`tests/` 那套）；本目录的 `test_*.py` 属引擎侧，多数需真实模型凭据 |
| 看历史证据 | 本目录各 `*.md` 报告 + `EVIDENCE-RUNS/` |

## 为什么顶层有这么多文件

`engine/` 顶层共 **556** 个文件 + **14** 个子目录。多数是**一次性驱动脚本**，它们被流水线日志逐条登记，构成「这一轮由谁跑、跑了什么」的历史记录 —— 所以**刻意保留在原来的位置**，没有归档进子目录：

| 前缀 | 数量 | 用途 | 是否可删 |
|---|---|---|---|
| `_fire_rNNN.py` | **153** | 逐轮触发脚本，被 `EVIDENCE-RUNS/r191/pipeline-result.json` 记录 | ❌ 不删（历史事件记录）|
| `_audit*.py` / `_closure*.py` | 3 / 2 | 审计与闭包检查脚本 | ❌ 同上 |
| `test_*.py` | 72 | 引擎侧测试（多数需要真实模型凭据，`engine/.env`）| ❌ 保留 |
| `*.md` | 36 | 各阶段报告 | ❌ 证据 |
| 其他 | 290 | 引擎主流程与配置 | 视情况 |

## 子目录

- `.project_memory/`（0 文件）
- `EVIDENCE-RUNS/`（3 文件）
- `_tmp_worker_prov.json/`（1 文件）
- `borrow-matrix/`（10 文件）
- `canary/`（125 文件）
- `competition-delivery/`（172 文件）
- `competition-evidence-audit/`（112 文件）
- `demo-runs/`（391 文件）
- `demo-ws/`（40 文件）
- `docs/`（6 文件）
- `real-runs/`（13 文件）
- `results/`（411 文件）
- `sandbox/`（4 文件）
- `test-fixtures/`（1 文件）

## 一次完整跑的入口

```
engine/EVIDENCE-RUNS/r191/
  pipeline-result.json   ← 逐任务结果
  closure-24of24.log     ← 只读闭包审计日志（24/24）
```

**口径**：本目录的测试与实验是**引擎侧**的；仓库默认 `pytest` 只跑 `tests/`（离线集合）。两者不要混为一谈。

## 大文件说明

`engine/` 里有两个大文件，都是**审计原始数据**，不是可以随手删的构建产物：

| 文件 | 大小 | 为什么留 |
|---|---|---|
| `competition-evidence-audit/phase1/evidence-digest-ledger.json` | 9.66MB | 每条证据的摘要台账，被审计文档逐条引用；删了引用就断 |
| `competition-evidence-audit/phase1/evidence-inventory.json.gz` | 3.43MB | 证据库存快照（压缩）；用于复核台账是否覆盖完整 |

如果只需要结论，不必读这两个文件——看 `evidence-audit` 目录下的 `*.md` 报告即可，报告里的数字都从这两个文件算出来。

