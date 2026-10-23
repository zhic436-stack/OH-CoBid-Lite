# -*- coding: utf-8 -*-
"""合并 20 题难题集的三 seed 结果，输出对外口径表。

目录约定（由 run 脚本产生）：
  seed 1: results/h20-b1（第 1-4 题）、results/h20-5_8-s1、results/h20-9_12-s1、
          results/h20-13_16-s1、results/h20-17_20-s1
  seed 2 / seed 3: 同样的 5 段，后缀 -s2 / -s3

用法：python tools/merge_h20.py
"""
import json
import os
from collections import OrderedDict

ROOT = r"D:\OH-CoBid-Lite"
RES = os.path.join(ROOT, "results")
METHODS = [
    "G0_single",
    "G1_independent",
    "G3_ohcobid_full",
    "G3_ohcobid_no_calibration",
    "G3_ohcobid_no_cross_check",
]

SEGMENTS = ["1_4", "5_8", "9_12", "13_16", "17_20"]


def dirs_for_seed(seed: int) -> list[str]:
    # 第 1 段（题 1-4）在 seed 1 上叫 h20-b1（试点遗留命名），其余一律 h20-<段>-s<seed>
    out = []
    for seg in SEGMENTS:
        if seg == "1_4" and seed == 1:
            out.append(os.path.join(RES, "h20-b1"))
        else:
            out.append(os.path.join(RES, "h20-%s-s%d" % (seg, seed)))
    return out


def load_summary(path: str) -> dict | None:
    p = os.path.join(path, "e2e.json")
    if not os.path.isfile(p):
        return None
    try:
        return json.load(open(p, encoding="utf-8")).get("summary") or {}
    except Exception:
        return None


def merge(seed: int) -> dict[str, dict[str, float]]:
    agg = {m: {"runs": 0, "ok": 0.0, "ue": 0.0, "tok": 0.0, "call": 0.0, "dur": 0.0}
           for m in METHODS}
    missing = []
    for d in dirs_for_seed(seed):
        s = load_summary(d)
        if s is None:
            missing.append(os.path.basename(d))
            continue
        for m in METHODS:
            x = s.get(m) or {}
            n = x.get("runs") or 0
            if not n:
                continue
            a = agg[m]
            a["runs"] += n
            a["ok"] += (x.get("task_success_rate") or 0) * n
            a["ue"] += (x.get("undetected_error_rate") or 0) * n
            a["tok"] += (x.get("mean_total_tokens") or 0) * n
            a["call"] += (x.get("mean_llm_calls") or 0) * n
            a["dur"] += (x.get("mean_duration_ms") or 0) * n
    if missing:
        print(f"  [提醒] seed {seed} 缺这些段: {missing}")
    out = {}
    for m in METHODS:
        a = agg[m]
        n = a["runs"] or 1
        out[m] = {
            "runs": a["runs"],
            "success_rate": round(a["ok"] / n, 4),
            "undetected_error_rate": round(a["ue"] / n, 4),
            "tokens": round(a["tok"] / n, 1),
            "llm_calls": round(a["call"] / n, 2),
            "duration_ms": round(a["dur"] / n, 0),
        }
    return out


def main() -> int:
    print("=" * 78)
    print("20 题难题集 · 三 seed 合并结果")
    print("=" * 78)
    per_seed = {s: merge(s) for s in (1, 2, 3)}

    for m in METHODS:
        row = [per_seed[s][m] for s in (1, 2, 3)]
        if not any(r["runs"] for r in row):
            continue
        ue = " / ".join(f"{r['undetected_error_rate']:.4f}" for r in row)
        ok = " / ".join(f"{r['success_rate']:.4f}" for r in row)
        tok = sum(r["tokens"] for r in row) / 3
        cal = sum(r["llm_calls"] for r in row) / 3
        dur = sum(r["duration_ms"] for r in row) / 3
        consistent = "是" if len({round(r["undetected_error_rate"], 4) for r in row}) == 1 else "否"
        print(f"{m:30} 成功率 {ok:26} 未发现 {ue:26} 一致={consistent}")
        print(f"{'':30} tokens={tok:.1f} calls={cal:.2f} duration={dur:.0f}ms runs/seed={row[0]['runs']}")

    out = os.path.join(RES, "h20-AGGREGATE.json")
    json.dump(per_seed, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n写入:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())