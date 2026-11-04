# engine/ 目录说明

引擎本体：编排、调度、网关、工作区、评审门。加上跑过的证据。

## 一分钟看懂

| 你想做什么 | 从这里开始 |
|---|---|
| 看引擎做了什么 | [`EVIDENCE-RUNS/r191/`](EVIDENCE-RUNS/r191)（一次完整跑：24/24 闭包审计）|
| 看机制设计 | 根目录 [`ENGINE-OVERVIEW.md`](../ENGINE-OVERVIEW.md) |
| 跑测试 | 仓库根 `python -m pytest -q`；本目录的 `test_*.py` 属引擎侧，多数需要真实模型凭据 |
| 看历史证据 | 本目录各 `*.md` 报告 + `EVIDENCE-RUNS/` + `results/` |
| 看计划锁的 DAG | [`P1A-Plan-Lock-DAG.md`](P1A-Plan-Lock-DAG.md) |

## 顶层是什么

**167 个 Python 文件、43,719 行**，分三类：

| 类别 | 内容 |
|---|---|
| 引擎主流程 | `orchestrator.py`、`project_pipeline.py`、`gateway.py`、`run_store.py`、`workspace.py`、`review_gate.py`、`planner_dispatch.py` 等 |
| 阶段脚本 | `phase1a_*.py` – `phase4b_*.py`：各阶段的一次性驱动，被 `EVIDENCE-RUNS/` 记录 |
| 引擎侧测试 | `test_*.py`，多数需要真实模型凭据（`engine/.env`）|

## 子目录

| 目录 | 文件数 | 内容 |
|---|---:|---|
| `EVIDENCE-RUNS/` | 3 | 一次完整跑的结果（`pipeline-result.json`、`closure-24of24.log`）|
| `results/` | 411 | 各阶段运行输出 |
| `canary/` | 125 | 金丝雀运行记录 |
| `real-runs/` | 13 | 真实模型运行记录 |
| `competition-evidence-audit/` | 112 | 证据审计：台账与库存快照 |
| `competition-delivery/` | 172 | 交付包快照 |
| `demo-runs/` · `demo-ws/` | 431 | 演示工作区快照 |
| `borrow-matrix/` · `docs/` · `sandbox/` · `test-fixtures/` | 21 | 辅助材料 |

## 一次完整跑的入口

```
engine/EVIDENCE-RUNS/r191/
  pipeline-result.json   ← 逐任务结果
  closure-24of24.log     ← 只读闭包审计日志（24/24）
```

**口径**：本目录的测试与实验是**引擎侧**的；仓库默认 `pytest` 只跑 `tests/`（离线集合）。两者不要混为一谈。

## 这些脚本能不能在本机重跑

**大部分能，一小部分不能** —— 说清楚比含糊过去好：

| 类别 | 能不能重跑 | 说明 |
|---|---|---|
| 引擎主流程（`orchestrator.py` 等） | 能 | 纯 Python，路径已按 `__file__` 推 |
| `test_*.py` 引擎侧测试 | 能，但**需要真实模型凭据** | `engine/.env` |
| 阶段脚本 `phase1a_*.py` – `phase4b_*.py` | **多数能，但产出会写到本目录** | 原来是写回原项目（`D:\CoBid-Desk`），已改成 `HERE`-relative |
| 4 个脚本 | **不能，除非你有原项目** | 见下 |

那 4 个脚本（`audit_runstore_impact.py` / `phase2b_material_pack.py` /
`phase2c_artifact_production.py` / `phase2d_final_closure.py`）**需要原项目
CoBid-Desk 的源码**才能跑。它们读环境变量 `COBID_CORE`：

```bash
# 有原项目时：
export COBID_CORE=/path/to/CoBid-Desk      # Windows: $env:COBID_CORE="D:\CoBid-Desk"
python engine/phase2d_final_closure.py

# 没有时：
# phase2d_final_closure.py 会直接报错退出（明确说明缺什么），不会跑到一半才失败
```

`.project_memory/` 是本地的、被 `.gitignore` 忽略的工作目录（存放 `WORKLOG.md`），
不在仓库里。阶段脚本会往那里追加日志，缺失时会自动创建。

## 大文件

| 文件 | 大小 | 为什么留 |
|---|---|---|
| `competition-evidence-audit/phase1/evidence-digest-ledger.json` | 9.66MB | 每条证据的摘要台账，被审计文档逐条引用 |
| `competition-evidence-audit/phase1/evidence-inventory.json.gz` | 3.43MB | 证据库存快照，用于复核台账是否覆盖完整 |

只需要结论的话不必读这两个：`competition-evidence-audit/` 下的 `*.md` 报告，数字都是从它们算出来的。
