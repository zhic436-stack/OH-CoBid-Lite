# -*- coding: utf-8 -*-
"""异构对照分析：三家模型的错误是否真的不重叠。

这是「AI 公司」能不能立住的实证：
* 如果 deepseek 错 A 题、glm 错 B 题、gpt 错 C 题 → 异构有价值（错误分布不重叠）
* 如果三家错同一批题 → 异构没价值（只是同一个盲区的三份副本）

分析对象：
  results/hetero-B-s1   异构组（A=deepseek, B=glm, C=gpt）
  results/h20-*-s1      同构组（三 Agent 全 deepseek，取 seed 1）
"""

from __future__ import annotations

import collections
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HETERO = os.path.join(ROOT, "results", "hetero-B-s1")


def load_task_records(pattern: str) -> dict[str, dict]:
    """读 e2e_tasks/*.json，返回 {task_id: 记录}（只取 G3 全机制）。"""
    out: dict[str, dict] = {}
    for p in glob.glob(pattern):
        try:
            j = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        if j.get("method") != "G3_ohcobid_full":
            continue
        out[j.get("task_id")] = j
    return out


def summarize(recs: dict[str, dict], label: str) -> dict:
    """统计：成功率、选中谁、每题的 correct。"""
    correct = {t: bool((r.get("metrics") or {}).get("correct")) for t, r in recs.items()}
    sel = collections.Counter((r.get("result") or {}).get("selected_agent") for r in recs.values())
    ok = sum(correct.values())
    print(f"\n=== {label} ===")
    print(f"  题目数 : {len(correct)}")
    print(f"  成功率 : {ok}/{len(correct)} = {ok/len(correct):.4f}" if correct else "  无数据")
    print(f"  选中分布: {dict(sel)}")
    wrong = sorted(t for t, c in correct.items() if not c)
    print(f"  答错的题: {wrong if wrong else '无'}")
    return {"correct": correct, "selected": dict(sel), "ok": ok, "n": len(correct),
            "wrong": wrong, "tokens": sum((r.get("metrics") or {}).get("total_tokens") or 0
                                          for r in recs.values()) / max(1, len(recs))}


def main() -> int:
    hetero = load_task_records(os.path.join(HETERO, "e2e_tasks", "*.json"))
    homo = {}
    for d in sorted(glob.glob(os.path.join(ROOT, "results", "h20-*-s1"))):
        homo.update(load_task_records(os.path.join(d, "e2e_tasks", "*.json")))

    h = summarize(hetero, "B 组：异构（deepseek + glm + gpt）")
    o = summarize(homo, "A 组：同构（三 Agent 全 deepseek，seed 1）")

    if not h["correct"]:
        print("\n  ⚠ 异构组还没有数据，等跑完再看。")
        return 0

    print("\n" + "=" * 70)
    print("核心问题：三家模型的错误是否重叠？")
    print("=" * 70)
    print(f"  异构组答错: {h['wrong']}")
    print(f"  同构组答错: {o['wrong']}")

    common = set(h["wrong"]) & set(o["wrong"])
    only_h = set(h["wrong"]) - set(o["wrong"])
    only_o = set(o["wrong"]) - set(h["wrong"])
    print(f"\n  两组都错（共同盲区）: {sorted(common) if common else '无'}")
    print(f"  只有异构组错      : {sorted(only_h) if only_h else '无'}")
    print(f"  只有同构组错（异构带来的修复）: {sorted(only_o) if only_o else '无'}")

    print("\n  判读规则：")
    print("    · 若「只有同构组错」非空 → 异构确实修掉了同构修不掉的错，有价值")
    print("    · 若「两组都错」很大且「只有同构组错」为空 → 异构没带来独立判断")
    print("    · n 很小，结论只能当方向，不当统计证据")

    out = os.path.join(ROOT, "results", "hetero-ANALYSIS.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"hetero": h, "homo": o,
                   "common_wrong": sorted(common), "only_hetero_wrong": sorted(only_h),
                   "only_homo_wrong": sorted(only_o)}, fh, ensure_ascii=False, indent=2)
    print(f"\n  已写 {os.path.relpath(out, ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
