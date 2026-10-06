#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""2x2 消融分析器（先对现有 seed-0 产物跑通分析管线，零 API 调用）。

用途：
  1) --analyze-existing ：读仓库里现有 per-task 产物，按 (exploration × cross_check) 分格，输出每格指标 + 缺格报告
  2) --real            ：调用实验 harness 跑 2×2×30×seed0（120 次真模型）—— 需绑定与配额，跑完再分析

输出：results/ablation-2x2-seed0/{analysis.json, 2x2.md}
"""
import argparse
import glob
import io
import json
import os
import re
import sys

OH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(OH, "results", "ablation-2x2-seed0-analysis")  # 与分析目标目录分离：harness 独占 -seed0/，分析产物写 -analysis/

ARM_RE = re.compile(r"^(?P<task>[a-z]+_\d+)_(?P<arm>[A-Za-z0-9_]+?)_seed(?P<seed>\d+)\.json$")


def arm_to_cell(arm: str) -> str:
    """把臂名映射到 2x2 的格。exploration 未在臂名里体现 ⇒ 只有 cross_check 维度可直接判。"""
    if "no_cross_check" in arm:
        return "cross_check=off"
    if "no_calibration" in arm:
        return "cross_check=on/calibration=off"
    if arm in ("G3_ohcobid_full",):
        return "cross_check=on"
    return "other:" + arm


def load_metrics(path):
    try:
        j = json.load(io.open(path, encoding="utf-8", errors="replace"))
    except Exception:                                                     # noqa: BLE001
        return None
    m = j.get("metrics") or {}
    res = j.get("result") or {}
    r = j.get("result") or {}
    m2 = j.get("metrics") or {}
    ok = None
    for k in ("passed", "correct", "is_correct", "success", "task_success", "score"):
        if k in r:
            ok = r[k] if not isinstance(r[k], (int, float)) or r[k] <= 1 else r[k]
            break
    und = None
    for src_ in (r, m2):
        for k in ("undetected_error", "undetected", "missed_error"):
            if k in src_:
                und = src_[k]
                break
        if und is not None:
            break
    return {
        "task_set": os.path.basename(os.path.dirname(path)),
        "success_raw": ok,
        "success": ok,
        "undetected": und,
        "task": j.get("task_id"),
        "arm": j.get("method"),
        "seed": j.get("seed"),
        "llm_calls": m.get("llm_calls", m.get("calls")),
        "tokens": m.get("tokens", m.get("total_tokens")),
        "objections": m.get("objections", m.get("objection_count")),
        "family": j.get("family") or m.get("family"),
    }


def analyze_existing():
    files = [p for p in glob.glob(os.path.join(OH, "results", "**", "*_seed*.json"), recursive=True)]
    cells = {}
    families = set()
    no_family = 0
    rows = 0
    for p in files:
        m = ARM_RE.match(os.path.basename(p))
        if not m:
            continue
        rec = load_metrics(p)
        if not rec:
            continue
        rows += 1
        cell = "%s | seed%s" % (arm_to_cell(rec["arm"] or m.group("arm")), m.group("seed"))
        cell = "%s | %s" % (cell, rec.get("task_set") or "unknown")
        c = cells.setdefault(cell, {"n": 0, "success": 0, "undetected": 0, "calls": [], "tokens": [], "tasks": set(), "success_known": 0})
        c["n"] += 1
        sv = rec.get("success")
        if isinstance(sv, bool):
            c["success_known"] += 1
            if sv:
                c["success"] += 1
        elif isinstance(sv, (int, float)):
            c["success_known"] += 1
            if sv >= 0.5:
                c["success"] += 1
        if rec["undetected"] in (True, 1):
            c["undetected"] += 1
        if isinstance(rec["llm_calls"], (int, float)):
            c["calls"].append(rec["llm_calls"])
        if isinstance(rec["tokens"], (int, float)):
            c["tokens"].append(rec["tokens"])
        c["tasks"].add(rec["task"])
        if rec["family"]:
            families.add(str(rec["family"]))
        else:
            no_family += 1

    summary = {}
    for cell, c in sorted(cells.items()):
        summary[cell] = {
            "n": c["n"],
            "distinct_tasks": len(c["tasks"]),
            "success_rate": (round(c["success"] / c["success_known"], 4) if c["success_known"] else None),
            "success_field_present": c["success_known"],
            "undetected_errors": c["undetected"],
            "mean_llm_calls": round(sum(c["calls"]) / len(c["calls"]), 3) if c["calls"] else None,
            "mean_tokens": round(sum(c["tokens"]) / len(c["tokens"]), 2) if c["tokens"] else None,
        }

    missing = {
        "cross_check=on | exploration=on": "无 per-task 产物（只有顶层 mock_expl_on.json 汇总）",
        "cross_check=off | exploration=on": "完全缺失（连汇总都没有匹配的一份）",
        "cross_check=off | exploration=off": "缺失",
        "cross_check=on | exploration=off": "缺失",
    }
    out = {
        "generated_at": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "analyze-existing",
        "files_scanned": len(files),
        "rows_used": rows,
        "cells": summary,
        "family_values_seen": sorted(families),
        "rows_without_family_field": no_family,
        "two_by_two_status": {
            "available": "只有 cross_check 维度可按臂名区分，且全部仅 seed0；exploration 维度在 per-task 层缺失",
            "missing_cells": missing,
            "verdict": "现有产物不足以做 2×2 交互效应结论；需补跑（2×2×30×seed0 = 120 次）",
        },
    }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--analyze-existing", action="store_true")
    ap.add_argument("--real", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    if a.real:
        print("REAL RUN 需绑定与配额：请以 --real 触发的运行器执行（本轮未启用，避免未经确认的消耗）")
        return 2
    out = analyze_existing()
    io.open(os.path.join(OUT, "analysis.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    md = [u"# 2×2 消融：现有产物核对（analyze-existing）", u"",
          u"生成时间：%s ｜ 扫描文件 %d ｜ 采用行 %d" % (out["generated_at"], out["files_scanned"], out["rows_used"]), u"",
          u"| 格（按臂名） | n | 去重题数 | 成功率 | 未发现错误 | 平均调用 | 平均 tokens |", u"|---|---|---|---|---|---|---|"]
    for k, v in out["cells"].items():
        md.append(u"| %s | %d | %d | %s | %d | %s | %s |" % (
            k, v["n"], v["distinct_tasks"], v["success_rate"], v["undetected_errors"],
            v["mean_llm_calls"], v["mean_tokens"]))
    md += [u"", u"## 2×2 缺格状态", u"", u"- %s" % out["two_by_two_status"]["verdict"]]
    for k, v in out["two_by_two_status"]["missing_cells"].items():
        md.append(u"- `%s`：%s" % (k, v))
    md += [u"", u"## family 维度", u"",
           u"- 出现过的 family 取值：%s" % (out["family_values_seen"] or u"（无）"),
           u"- 缺 family 字段的行数：%d" % out["rows_without_family_field"], u""]
    io.open(os.path.join(OUT, "2x2.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md))
    print("scanned=%d rows=%d cells=%d family_rows_missing=%d"
          % (out["files_scanned"], out["rows_used"], len(out["cells"]), out["rows_without_family_field"]))
    for k, v in out["cells"].items():
        print("  %-42s n=%-4d tasks=%-3d success=%s calls=%s tokens=%s"
              % (k, v["n"], v["distinct_tasks"], v["success_rate"], v["mean_llm_calls"], v["mean_tokens"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
