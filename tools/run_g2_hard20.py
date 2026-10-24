# -*- coding: utf-8 -*-
"""只跑 G2_debate 到 hard-20，补齐第五组对比。

做法：包装 CLI 的 ``build_methods``，让它只返回 DebateMethod，
然后直接调用 CLI 的 ``main(argv)``——这样装配逻辑（agent 构建、任务加载、
冻结校验、落盘）全部复用已验证的代码路径，只把方法集缩小到 G2。

成本：60 次运行（20 题 x 3 seed），每次 6 次调用 ≈ 360 次。

用法：
    python tools/run_g2_hard20.py --dry-run
    python tools/run_g2_hard20.py
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

SEGMENTS = ("1_4", "5_8", "9_12", "13_16", "17_20")
SEEDS = "1,2,3"


def main(argv=None) -> int:
    ap_args = list(sys.argv[1:] if argv is None else argv)
    dry = "--dry-run" in ap_args
    ap_args = [a for a in ap_args if a != "--dry-run"]

    print("=" * 74)
    print("只跑 G2_debate 到 hard-20（补第五组对比）")
    print("=" * 74)
    print(f"  题数   : 20（5 段 x 4 题）")
    print(f"  种子   : {SEEDS}")
    print(f"  方法   : G2_debate（一轮辩论 = 6 次调用/次）")
    print(f"  运行数 : 60  x 6 = 约 360 次模型调用")
    print(f"  输出   : results/h20-g2-s<seed>")
    if dry:
        print("\n  --dry-run：未调用模型。")
        return 0

    import ohcobid.experiments.__main__ as cli_mod  # noqa: PLC0415
    from ohcobid.baselines.debate import DebateMethod  # noqa: PLC0415

    _orig = cli_mod.build_methods

    def _only_debate(**kwargs):
        return [m for m in _orig(**kwargs) if isinstance(m, DebateMethod)]

    cli_mod.build_methods = _only_debate  # type: ignore[assignment]

    rc = 0
    for seed in SEEDS.split(","):
        out = os.path.join(ROOT, "results", f"h20-g2-s{seed}")
        if os.path.isdir(out) and os.path.isfile(os.path.join(out, "e2e.json")):
            print(f"  [跳过] {os.path.relpath(out, ROOT)} 已存在")
            continue
        print(f"\n  === seed {seed} -> {os.path.relpath(out, ROOT)} ===")
        argv_cli = [
            "--real",
            "--env-file", os.path.join(ROOT, ".env"),
            "--tasks", os.path.join(ROOT, "datasets", "tasks_hard_v2.json"),
            "--seeds", str(seed),
            "--warmup-epochs", "2",
            "--output-dir", out,
        ]
        rc = cli_mod.main(argv_cli)
        print(f"  seed {seed} 退出码 = {rc}")

    cli_mod.build_methods = _orig  # type: ignore[assignment]
    print("\n  全部完成。下一步：把 results/h20-g2-s* 并入 merge_h20.py。")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())