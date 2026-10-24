# -*- coding: utf-8 -*-
"""只跑 G2_debate 到 hard-20，补齐第五组对比。

背景
----
hard-20 的 15 个批次都是用 ``--no-debate`` 跑的（G2 最耗时），所以五组对比缺了 G2。
CLI 没有 ``--methods`` 参数，所以这个脚本直接调库、自己筛出 G2 一个方法。

成本预估
-------
20 题 x 3 seed = 60 次运行；每次 6 次模型调用 → 约 360 次调用，约 85K tokens。

用法
----
    python tools/run_g2_hard20.py --dry-run      # 只打印计划，不调用模型
    python tools/run_g2_hard20.py                # 真跑

脚本只写 ``results/h20-g2-<段>-s<seed>``，不覆盖已有的 15 个批次。
"""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

SEGMENTS = ("1_4", "5_8", "9_12", "13_16", "17_20")
SEEDS = (1, 2, 3)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只打印计划")
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--segments", default=",".join(SEGMENTS))
    args = ap.parse_args(argv)

    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    segs = [s for s in args.segments.split(",") if s.strip()]
    runs = 20 * len(seeds)  # 5 段 x 4 题 = 20 题，每 seed 一轮
    calls = runs * 6        # G2 一轮辩论 = 6 次调用

    print("=" * 70)
    print("只跑 G2_debate 到 hard-20（补第五组对比）")
    print("=" * 70)
    print(f"  题数      : 20（5 段 x 4 题）")
    print(f"  种子      : {seeds}")
    print(f"  方法      : G2_debate（一轮辩论，6 次调用/次）")
    print(f"  运行次数  : {runs}")
    print(f"  模型调用  : 约 {calls} 次")
    print(f"  预估 tokens: 约 {runs * 1413 // 1000}K（按历史 1413 tokens/次）")
    print(f"  输出目录  : results/h20-g2-<段>-s<seed>")
    print()

    plan = []
    for seed in seeds:
        for seg in segs:
            plan.append((seg, seed, os.path.join(ROOT, "results", f"h20-g2-{seg}-s{seed}")))
    for seg, seed, out in plan:
        exists = os.path.isdir(out)
        print(f"  {'[已存在，跳过]' if exists else '[待跑]':<14} {os.path.relpath(out, ROOT)}")

    if args.dry_run:
        print("\n  --dry-run：未调用模型，未写任何文件。")
        return 0

    # —— 真跑 ——
    from ohcobid.experiments.__main__ import build_methods  # noqa: PLC0415
    from ohcobid.experiments.runner import run_experiment   # noqa: PLC0415
    from ohcobid.baselines.debate import DebateMethod        # noqa: PLC0415

    methods = build_methods(real=True, env_file=os.path.join(ROOT, ".env"), recv_timeout=2.0)
    g2 = [m for m in methods if isinstance(m, DebateMethod)]
    if not g2:
        print("  ✗ build_methods 里没有 DebateMethod，中止", file=sys.stderr)
        return 2
    print(f"\n  已筛出方法: {[m.name for m in g2]}")

    for seg, seed, out in plan:
        if os.path.isdir(out):
            continue
        tasks_path = os.path.join(ROOT, "datasets", f"slice_h_{seg}.json")
        print(f"\n  === {seg} / seed {seed} ===")
        print(f"      任务集: {os.path.relpath(tasks_path, ROOT)}")
        print(f"      输出  : {os.path.relpath(out, ROOT)}")
        run_experiment(
            tasks_path=tasks_path,
            seeds=[seed],
            methods=g2,
            output_dir=out,
            trace_dir=os.path.join(ROOT, "logs"),
        )
        print("      完成")
    print("\n  全部完成。下一步：把 results/h20-g2-* 并入 merge_h20.py。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())