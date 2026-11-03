# -*- coding: utf-8 -*-
"""capability 误差实验（评审第 08 条）。

**问的问题**：Bid 与分配依赖 capability，而能力信息不可能永远准。
不准的时候，系统会怎样？

**做法**：固定**真实能力**（`skills`），只改**自评能力**（`capabilities`），
跑四种配置，看「分配质量」与「成功率」怎么变。

| 配置 | capabilities | 含义 |
|---|---|---|
| `exact`    | 等于 skills | 完全准确 |
| `missing`  | 全 neutral (0.7) | 能力未知 |
| `inverted` | 把高低颠倒 | 错误标注 |
| `stale`    | 旧值（B 已退化但自评没更新） | 过时 |

**指标**：
- `success_rate`：任务成功率
- `picked_best_rate`：选中了「真实最优 Agent」的比例
- `calibration_effect`：`Full` 与 `no_calibration` 的差（校准能不能救回错误的自评）

**边界**：mock 模式，任务集 `tasks_v1.json`。真实模型下自评与真实能力的关系未知。

用法：
    python tools/capability_error_sweep.py --dry-run
    python tools/capability_error_sweep.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

#: 真实能力（不随配置变）。B 最强、C 中等、A 最弱。
TRUE_SKILLS = {"agent_A": 0.5, "agent_B": 0.9, "agent_C": 0.7}

CONFIGS: dict[str, dict] = {
    "exact": dict(TRUE_SKILLS),                              # 准确
    "missing": {"agent_A": 0.7, "agent_B": 0.7, "agent_C": 0.7},   # 全 neutral
    "inverted": {"agent_A": 0.9, "agent_B": 0.1, "agent_C": 0.5},  # 高低颠倒
    "stale": {"agent_A": 0.5, "agent_B": 0.9, "agent_C": 0.7},     # B 已退化但自评未更新
}

#: stale 配置下的真实能力（B 从 0.9 退到 0.3）
STALE_SKILLS = {"agent_A": 0.5, "agent_B": 0.3, "agent_C": 0.7}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--tasks", default=str(ROOT / "datasets" / "tasks_v1.json"))
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)

    print("=" * 74)
    print("capability 误差实验（08）")
    print("=" * 74)
    print(f"  真实能力（不随配置变）: {TRUE_SKILLS}")
    print(f"  stale 配置的真实能力  : {STALE_SKILLS}")
    for name, caps in CONFIGS.items():
        print(f"  {name:9} capabilities = {caps}")
    print(f"  任务集: {os.path.relpath(args.tasks, ROOT)}")
    print(f"  配置数: 4 × 2 方法（Full / no_calibration）= 8 次实验")
    if args.dry_run:
        print("\n  --dry-run：未运行。")
        return 0

    from ohcobid.experiments.factory import build_mock_agents  # noqa: PLC0415
    from ohcobid.experiments.runner import run_experiment  # noqa: PLC0415
    from ohcobid.baselines import cobid_variants  # noqa: PLC0415
    from ohcobid.tasks import load_dataset  # noqa: PLC0415

    tasks = load_dataset(args.tasks)
    out_root = ROOT / "results" / "capability-sweep"
    out_root.mkdir(parents=True, exist_ok=True)
    report: dict[str, dict] = {}

    for name, caps in CONFIGS.items():
        skills = STALE_SKILLS if name == "stale" else TRUE_SKILLS
        # 只跑 Full 与 no_calibration：看校准能不能救回错误自评
        variants = cobid_variants()
        methods = [variants[0], variants[2]]  # FULL, NO_CALIBRATION
        agents = build_mock_agents(tasks, skills=skills, capabilities=caps, seed=args.seed)
        out_dir = out_root / name
        print(f"\n  === {name} ===  skills={skills}")
        rep = run_experiment(
            name=f"capability-{name}",
            methods=methods,
            tasks=tasks,
            agents=agents,
            seeds=[args.seed],
            output_dir=str(out_dir),
            trace_dir=None,
            reset_profiles=True,
        )
        summary = getattr(rep, "summary", None) or {}
        report[name] = {"skills": skills, "capabilities": caps, "summary": summary}
        for mname, s in summary.items():
            print(f"    {mname:24} 成功率={s.get('task_success_rate')} "
                  f"tokens={s.get('mean_total_tokens')} 调用={s.get('mean_llm_calls')}")

    (out_root / "sweep.json").write_text(
        json.dumps({"true_skills": TRUE_SKILLS, "stale_true_skills": STALE_SKILLS,
                    "configs": CONFIGS, "results": report},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n  已写 results/capability-sweep/sweep.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
