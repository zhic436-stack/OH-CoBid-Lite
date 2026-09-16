"""G4_objection_loop 小规模实验驱动：配置隔离检查 → 运行 → 指标 → 裁决。

判据在本模块里**写死**（跑之前就存在，跑完不改），裁决结果连同判据原文一起落盘，
任何人可以核对「当初说好什么」与「实际拿到多少」——沿用 cross_device.py 的做法。

边界（用户拍板）
----------------
* 不修改 frozen_v1、不覆盖 G3、不改变已有实验结果文件；
* 单独配置（frozen_objection_v1.json）、单独输出目录（results/objection_v1）；
* 规模 30 tasks × 1 seed，只比较 G3_ohcobid_full；
* 不跑 900 runs、不动通信层、不动 baseline。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
RESULTS_DIR = REPO_ROOT / "results"
DEFAULT_NAME = "objection_v1"
DEFAULT_OUTPUT = RESULTS_DIR / DEFAULT_NAME
DEFAULT_TRACE = REPO_ROOT / "logs" / DEFAULT_NAME
TASKS_JSON = REPO_ROOT / "datasets" / "tasks_v1.json"
FROZEN = REPO_ROOT / "src" / "ohcobid" / "experiments" / "configs" / "frozen_objection_v1.json"
#: 只读不写的对照产物目录——用来证明我们没有覆盖它。
PHASE2A_DIR = RESULTS_DIR / "phase2A_baseline_v1"

# ↓↓↓ 预登记判据：跑之前就写在这里，跑完不改 ↓↓↓
REGISTERED: Mapping[str, Any] = {
    "declared": "跑之前登记，跑完不改",
    "task_count": 30,
    "seed_count": 1,
    "expected_methods": ["G3_ohcobid_full", "G4_objection_loop"],
    "expected_runs": 60,
    "primary": "detected_and_resolved_rate > 0（G3 按定义为 0；机制存在的意义就是把它抬起来）",
    "secondary": [
        "lock_disputed 占比：G4 不高于 G3（注意 G4 口径更严格，下降含语义收紧成分）",
        "mean_llm_calls：G4 <= 1.20（成本不许失控）",
    ],
    "guard": [
        "undetected_error_rate：G4 不高于 G3（不许变差）",
        "task_success_rate：只观察，不设硬目标（不宣称优于 G3）",
    ],
}


def preflight(output_dir: Path) -> dict[str, Any]:
    """配置隔离检查：跑之前必须全绿。"""
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    # 1) 复用已有护栏测试：既有实验链的五个文件没被动过 + 冻结配置语义未变
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_vdr_isolation.py", "-q"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=600,
    )
    add("护栏测试 tests/test_vdr_isolation.py 全过", proc.returncode == 0,
        "exit=" + str(proc.returncode))

    # 2) 输出目录不得是 Phase 2-A 的目录，也不得是 results 根
    out = output_dir.resolve()
    add("输出目录与 Phase 2-A 隔离", out != PHASE2A_DIR.resolve(), str(out))
    add("输出目录不是 results 根", out != RESULTS_DIR.resolve(), str(out))

    # 3) 方法集必须恰好是 G3 + G4
    cfg = json.loads(FROZEN.read_text(encoding="utf-8"))
    add("方法集 = [G3_full, G4_objection_loop]",
        list(cfg["methods"]) == list(REGISTERED["expected_methods"]), ",".join(cfg["methods"]))
    add("runs_expected = 60", cfg["sample"]["runs_expected"] == 60,
        str(cfg["sample"]["runs_expected"]))

    return {"ok": all(c["ok"] for c in checks), "checks": checks}


def _parse_vdr_counters(records_dir: Path) -> dict[str, Any]:
    """从逐运行记录里解析 G4 写出的 VDR 指标行。"""
    totals = {"detected": 0, "resolved": 0, "unresolved": 0, "disputed": 0, "attempts": 0}
    runs_with_objection = 0
    rates: list[float] = []
    for path in sorted(records_dir.glob("*_G4_objection_loop_seed0.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        line = next(
            (t for t in (data.get("result", {}).get("trace") or data.get("trace") or [])
             if t.startswith("VDR detected=")),
            None,
        )
        if not line:
            continue
        fields = dict(part.split("=", 1) for part in line.split()[1:] if "=" in part)
        for key in totals:
            totals[key] += int(fields.get(key, 0))
        if int(fields.get("detected", 0)) > 0:
            runs_with_objection += 1
        if fields.get("rate", "n/a") != "n/a":
            rates.append(float(fields["rate"]))
    totals["runs_with_objection"] = runs_with_objection
    totals["detected_and_resolved_rate"] = (sum(rates) / len(rates)) if rates else None
    return totals


def evaluate(report: Mapping[str, Any], vdr_totals: Mapping[str, Any]) -> list[dict[str, Any]]:
    summary = report.get("summary") or {}
    g3 = summary.get("G3_ohcobid_full") or {}
    g4 = summary.get("G4_objection_loop") or {}
    results: list[dict[str, Any]] = []

    def add(name: str, ok: bool | None, detail: str) -> None:
        results.append({"criterion": name, "ok": ok, "detail": detail})

    total_runs = (g3.get("runs") or 0) + (g4.get("runs") or 0)
    add("runs == 60", total_runs == 60, "runs=" + str(total_runs))

    rate = vdr_totals.get("detected_and_resolved_rate")
    add(
        "主指标 detected_and_resolved_rate > 0",
        (rate is not None and rate > 0),
        "rate=" + ("n/a" if rate is None else "{0:.4f}".format(rate))
        + "  有异议的 run=" + str(vdr_totals.get("runs_with_objection")),
    )

    disputed3 = g3.get("lock_disputed_ratio")
    disputed4 = g4.get("lock_disputed_ratio")
    add("G4 未检出错误 <= G3", (g4.get("undetected_error_rate") or 0) <= (g3.get("undetected_error_rate") or 0),
        "G3={0} G4={1}".format(g3.get("undetected_error_rate"), g4.get("undetected_error_rate")))
    add("G4 mean_llm_calls <= 1.20", (g4.get("mean_llm_calls") or 0) <= 1.20,
        "G4=" + str(g4.get("mean_llm_calls")))
    add("lock_disputed 占比（G3 -> G4）", None,
        "G3={0} G4={1}（口径不同，仅观察）".format(disputed3, disputed4))
    add("成功率（只观察，不设硬目标）", None,
        "G3={0} G4={1}".format(g3.get("task_success_rate"), g4.get("task_success_rate")))
    return results


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="G4_objection_loop 小规模实验")
    parser.add_argument("--name", default=DEFAULT_NAME)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--trace-dir", type=Path, default=DEFAULT_TRACE)
    parser.add_argument("--tasks", type=Path, default=TASKS_JSON)
    parser.add_argument("--seeds", default="0")
    parser.add_argument("--model", default=None)
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--limit", type=int, default=0, help=">0 时只跑前 N 个任务（冒烟）")
    parser.add_argument("--run", action="store_true", help="不加此开关只做配置隔离检查")
    args = parser.parse_args(argv)

    print("=== 配置隔离检查 ===")
    report = preflight(args.output_dir)
    for item in report["checks"]:
        print("[{0}] {1} :: {2}".format("OK  " if item["ok"] else "FAIL", item["check"], item["detail"]))
    if not report["ok"]:
        print("preflight FAILED —— 不进入运行")
        return 2
    if not args.run:
        print("preflight OK（未加 --run，仅检查）")
        return 0

    sys.path.insert(0, str(REPO_ROOT / "src"))
    from ohcobid.baselines import FULL
    from ohcobid.baselines.cobid import CoBidMethod
    from ohcobid.baselines.cobid_objection import G4, CoBidObjectionMethod
    from ohcobid.experiments.factory import build_real_agents
    from ohcobid.experiments.runner import run_experiment
    from ohcobid.tasks import load_dataset

    tasks = list(load_dataset(str(args.tasks)))
    if args.limit:
        tasks = tasks[: args.limit]
    seeds = [int(part) for part in args.seeds.split(",") if part.strip()]
    agents = build_real_agents(model=args.model, env_file=args.env_file)
    methods = [CoBidMethod(name=FULL), CoBidObjectionMethod(name=G4)]

    print("任务 {0} 个 · seed {1} · 方法 {2}".format(len(tasks), seeds, [m.name for m in methods]))
    run_experiment(
        name=args.name,
        methods=methods,
        tasks=tasks,
        agents=agents,
        seeds=seeds,
        output_dir=str(args.output_dir),
        trace_dir=str(args.trace_dir),
        transport_mode="loopback",
    )

    artifact = args.output_dir / (args.name + ".json")
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    vdr_totals = _parse_vdr_counters(args.output_dir / (args.name + "_tasks"))
    verdict = {
        "name": args.name,
        "registered_criteria": REGISTERED,
        "preflight": report,
        "vdr_totals": vdr_totals,
        "results": evaluate(payload, vdr_totals),
        "summary": payload.get("summary"),
    }
    (args.output_dir / "verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print()
    print("=== 裁决 ===")
    for item in verdict["results"]:
        flag = "-" if item["ok"] is None else ("OK" if item["ok"] else "FAIL")
        print("[{0:4}] {1} :: {2}".format(flag, item["criterion"], item["detail"]))
    print("VDR 汇总:", json.dumps(vdr_totals, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
