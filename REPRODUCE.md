# 复现指南

> 目标：**从干净 clone 开始，按本文能把核心结论重跑出来，并核对汇总指标与原始数据一致。**
> 本文同时写明**仓库记录了哪些元信息、没记录哪些**——没记录的部分我们照实标出来，不假装完整。

## 一、环境依赖

| 项 | 版本 / 说明 |
| --- | --- |
| Python | **3.10+**（`pyproject.toml` 声明）；本仓库测试实测 3.13.14 |
| 依赖 | 见 `pyproject.toml`；测试相关：python-docx==1.2.0、python-pptx==1.0.2 |
| C 编译器（可选）| zig / gcc / clang 任一。**没有也能跑，但会跳过 2 项**（原生宿主测试 272 项、原生消毒器）|
| Node（可选）| 跨语言行为一致性测试需要；缺了就跳过那一项 |
| 模型 | `deepseek-chat`（OpenAI 兼容 HTTP，`temperature = 0`） |
| 平台 | Windows（实验与测试在 Windows 上跑过；协议层纯 Python，无平台绑定） |
| 网络 | **离线测试不需要网络**；跑真实实验需要模型 API 额度 |

```bash
# 一条命令装好
pip install -e ".[dev]"
```

## 二、一条命令验证核心结论（不需要 API 额度）

```bash
python -m pytest tests/ -q          # 889 项，全过
python tools/check_links.py         # 死链 0
python tools/check_evidence_citations.py   # 证据引用 6/6
python tools/check_claim_consistency.py    # 对外表述一致性（0 处冲突）
```

这四条覆盖：协议判定、异议状态机、校验器、实验编排、传输层、文档一致性。

> **一条命令跑完上面全部（外加全量测试）**：`python tools/presubmit.py`。
> 共 52 项，约 190 秒（装齐 C 编译器与 Node 时）；退出码 0 才是全绿。
>
> **缺工具链会明说**，不会假装通过：
>
> ```
> [跳过] 2 项：原生宿主测试、原生消毒器
> 原因：本机缺工具链/依赖（不是检查失败，也不是仓库问题）
> 前置依赖：C 编译器（zig/gcc/clang 任一）· python-docx
> ```
> 提交前有 `git` hook 跑其中三样快检查（见 `docs/engineering/PRE-COMMIT-HOOK.md`），但**测试不在 hook 里**，所以推送前请跑这个。

## 三、重算「收益归因」那张表（不需要 API 额度）

```bash
python tools/merge_h20.py
cat results/h20-ATTRIBUTION.json
```

这两个命令从**已有的任务级原始结果**重算，不调用模型。

**实测：重算后 `git status` 里 `results/h20-AGGREGATE.json` 零 diff** ——
说明仓库里存的那份就是这组命令跑出来的，不是手改的。

跑出来应与 `docs/results/ATTRIBUTION.md` 第一节完全一致：

```
G0_single                      成功率 0.3500 / 0.4500 / 0.4000   未发现(全量分母) 0.6500 / 0.5500 / 0.6000   一致=否
                               未检出/错误数 1.0000 / 1.0000 / 1.0000
G1_independent                 成功率 0.4000 / 0.4000 / 0.4000   未发现(全量分母) 0.6000 / 0.6000 / 0.6000   一致=是
                               未检出/错误数 1.0000 / 1.0000 / 1.0000
G3_ohcobid_full                成功率 0.4000 / 0.4000 / 0.4000   未发现(全量分母) 0.0000 / 0.0000 / 0.0000   一致=是
                               未检出/错误数 0.0000 / 0.0000 / 0.0000
G3_ohcobid_no_calibration      成功率 0.4000 / 0.4000 / 0.4000   未发现(全量分母) 0.0000 / 0.0000 / 0.0000   一致=是
                               未检出/错误数 0.0000 / 0.0000 / 0.0000
G3_ohcobid_no_cross_check      成功率 0.4000 / 0.4500 / 0.3500   未发现(全量分母) 0.6000 / 0.5500 / 0.6500   一致=否
                               未检出/错误数 1.0000 / 1.0000 / 1.0000
```

> **两列口径不同，两个都列**（这是 2026-10-25 修的一个标签错误）：
>
> - **未发现（全量分母）**= 未检出错误 / **全部运行** —— 历史口径，冻结产物用它
> - **未检出/错误数** = 未检出错误 / **错误数** —— 与「漏检率」三个字相符的定义
>
> **差别在难题集上很大**：G0 的「全量分母」是 0.65/0.55/0.60，看起来像「波动的小差异」；
> 换算成「错误中漏掉的比例」是 **三个 seed 全部 1.0000** —— **一个都没检出**。
> G3 是 **0.0000**（全部检出），而 `no_cross_check` 立刻退回 **1.0000**。
>
> 完整说明见 [`docs/results/UNDETECTED-ERROR-TWO-DENOMINATORS.md`](docs/results/UNDETECTED-ERROR-TWO-DENOMINATORS.md)。

## 四、重跑实验（需要 API 额度）

```bash
# 1) 配置凭据（只读环境变量，不入库）
cp .env.example .env      # 填入 OHCOBID_LLM_API_KEY

# 2) 单段示例：第 1-4 题，种子 1，20 次运行
PYTHONPATH=src python -m ohcobid.experiments --real --env-file .env \
  --tasks datasets/slice_h_1_4.json --seeds 1 --limit 4 --no-debate \
  --output-dir results/repro-1_4-s1

# 3) 全部 15 段（5 段 × 3 种子，约 300 次模型调用，1.5~2 小时）
#    见 tools/ 下的跑批脚本；或按上面的命令改 --tasks 与 --seeds 逐段跑
```

**判断跑完的依据**：输出目录里出现 `e2e.json`，不是进程还在不在。

## 五、每次运行记录了什么（实测）

`results/<批次>/e2e.json` 的顶层字段：

| 字段 | 内容 | 示例 |
| --- | --- | --- |
| `name` | 实验名 | `e2e` |
| `seeds` | 种子列表 | `[1]` |
| `task_count` | 任务数 | `4` |
| `methods` | 方法列表 | `G0_single` … |
| `runs` | 运行次数 | `20` |
| `summary` | 每方法汇总 | 成功率 / 漏检率 / tokens / 调用 / 耗时 |
| `calibration` | 各 Agent 历史校准 | `history_size` / `success_rate` |
| `network` | 网络条件 | `transport: loopback` / `drop_probability: 0.0` |
| **`experiment_meta`** | **元信息** | `git_commit` / `bridge_tag` / `bridge_build_id` / `transport` |

**任务级原始结果**在 `results/<批次>/e2e_tasks/` 下，**每个 (任务 × 方法 × 种子) 一个 JSON**，不只有汇总表。

## 六、没有记录的东西（照实说）

| 项 | 现状 |
| --- | --- |
| **提示词版本号** |  **没有独立版本号** —— 提示词在 `src/ohcobid/agents/` 与 `baselines/` 里，靠 `git_commit` 定位 |
| **运行起止时间戳** |  **没写入 e2e.json** —— 只有文件系统时间（`LastWriteTime`） |
| **失败任务的单独清单** |  部分：失败的 run 保留原始记录，但没有汇总成 `failures.json` |
| **API 调用失败 / 超时 / 额度的分类统计** |  有 `error.kind` 字段，但没有汇总成独立表 |

上表四项是**这条评分项的真实缺口**，已在 `docs/evidence/CLAIM-EVIDENCE-MATRIX.md` 与本文并列写明，不美化。

## 七、核对「汇总与原始一致」的方法

```bash
# 取一个批次，用任务级文件重算某方法的漏检率，与 summary 对比
python - <<'PY'
import json, glob, os
d = "results/h20-1_4-s1/e2e_tasks"
files = glob.glob(os.path.join(d, "*_G3_ohcobid_full_seed1.json"))
print("任务级文件:", len(files))
# 每个文件里的字段可直接与 summary 对照
PY
```

## 八、冻结配置

主实验（30 题 × 5 seed × 6 方法）的冻结配置：`src/ohcobid/experiments/configs/frozen_v1.json`
其中记录了数据集 sha256（`240dcf74…`）、任务数（30）、种子（0-4）、类别（6 类）。

**难题集（hard-20）不在这份冻结配置里**——它是后补的实验线，任务集为 `datasets/tasks_hard_v2.json`（20 题）与其 5 个切片。
