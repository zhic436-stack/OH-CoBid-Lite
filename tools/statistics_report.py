"""从已存档的结果生成统计报告（W4：Statistics → Final Report）。

统计方法复用 src/ohcobid/evaluation/statistics.py，本文件只是入口。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ohcobid.evaluation.report import (
    build_report,
    load_task_metrics,
    sha256_file,
    summary_lines,
)

CLAIM = (
    "openEuler Embedded 22.03-LTS-SP4 + DSoftBus 兼容栈 + QEMU + LD_PRELOAD shim；"
    "不是 OpenHarmony 真机"
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 W4 统计报告")
    parser.add_argument("--source", default="results/real_5seeds_explore.json")
    parser.add_argument("--out", default="results/statistics_report.json")
    parser.add_argument("--n-boot", type=int, default=10000)
    args = parser.parse_args(argv)

    metrics = load_task_metrics(args.source)
    report = build_report(metrics, n_boot=args.n_boot)
    report["source"] = {
        "path": args.source,
        "sha256": sha256_file(args.source),
    }
    report["claim_boundary"] = CLAIM

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写出 " + str(out))
    for line in summary_lines(report):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
