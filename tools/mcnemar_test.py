#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同一批题上两个方法的 McNemar 精确检验。

## 为什么需要这个工具

`docs/` 里出现过 **p = 0.2188**（G1 vs G3 在难题集上的准确率差异）。
但那个数**在 `results/` 与 `tools/` 里都找不到来源** ——
它是某次手算之后写进文档的。

**这正是本项目自己那条硬规矩要禁止的东西**：
「手写事实源会与实验脱钩；自动生成才不可能脱钩。」
一个不可复现的 p 值，比没有 p 值更糟 —— 它看起来像证据。

## 它算什么

McNemar 检验用于**同一批题目上的两个配对方法**：

    只算「方向性不一致」的四格：
      b = A 对、B 错
      c = A 错、B 对
    在 H0（两者等效）下，b ~ Binomial(b+c, 0.5)
    ⇒ 精确二项检验 p = 2 × min(P(X ≤ min(b,c)), 0.5)

**为什么不用卡方**：卡方需要 b+c 足够大做近似。本项目的 n 只有 20 题，
approximation 不可靠，所以用**精确**检验。

## 为什么「不显著」也要报

难题集上 G3 的准确率（0.600）低于 G1（0.750）。
**p 不显著意味着「这 20 题不足以说 G3 更差」** ——
如果不报 p，读者会以为那个差距是真的。
**报「不显著」是在约束自己，不是粉饰。**

## 用法

    python tools/mcnemar_test.py                     # 默认：G1 vs G3，难题集
    python tools/mcnemar_test.py --method-a G0_single --method-b G3_ohcobid_full
    python tools/mcnemar_test.py --write             # 写 results/hetero-stats.json
"""
from __future__ import annotations

import glob
import json
import sys
from collections import defaultdict
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "hetero-stats.json"


def collect(glob_pat: str = "results/h20-*/e2e.json",
            agg: str = "all_seeds") -> dict[str, dict[str, dict[str, bool]]]:
    """→ {task_id: {method: correct}}

    `agg` 有两种口径，**结论会不一样**：

      "all_seeds"   三个 seed 全对才算「这题会对」——**保守**，衡量稳定性
      "any_record"  任一 seed 对就算对 ——**宽松**，衡量「至少对过一次」

    ⚠️ 2026-10-27 实测：难题集上 G1 与 G3
       按记录   G1 0.750 / G3 0.600  ⇒ 看起来 G3 更差
       按题全对 G1 0.400 / G3 0.400  ⇒ **两者在 20 题上完全一致，0 分歧**

    **⇒ 「G3 不如 G1」这句话完全依赖聚合口径。** 所以两个都要报。
    """
    per: dict[str, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for fp in glob.glob(str(ROOT / glob_pat)):
        try:
            d = json.loads(Path(fp).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for r in d.get("metrics") or []:
            tid = str(r.get("task_id"))
            m = str(r.get("method"))
            per[tid][m].append(bool(r.get("correct")))
    if agg == "all_seeds":
        return {tid: {m: all(v) for m, v in md.items()} for tid, md in per.items()}
    if agg == "any_record":
        return {tid: {m: any(v) for m, v in md.items()} for tid, md in per.items()}
    raise ValueError(f"未知 agg: {agg}")


def mcnemar_exact(b: int, c: int) -> float:
    """精确二项检验的双侧 p 值。b、c 是两格不一致计数。"""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    # P(X <= k)，X ~ Bin(n, 0.5)
    tail = sum(comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def compare(data: dict, a: str, b: str) -> dict:
    """比较两个方法。只统计**两个方法都跑过**的任务。"""
    both = concordant = 0
    only_a = only_b = 0
    a_right = b_right = 0
    for tid, per in data.items():
        if a not in per or b not in per:
            continue
        both += 1
        oa, ob = per[a], per[b]
        if oa:
            a_right += 1
        if ob:
            b_right += 1
        if oa and not ob:
            only_a += 1
        elif ob and not oa:
            only_b += 1
        else:
            concordant += 1
    p = mcnemar_exact(only_a, only_b)
    return {
        "n_tasks": both,
        f"{a}_accuracy": round(a_right / both, 4) if both else None,
        f"{b}_accuracy": round(b_right / both, 4) if both else None,
        "only_a_right": only_a,
        "only_b_right": only_b,
        "concordant": concordant,
        "mcnemar_exact_p": round(p, 4),
        "significant_at_0.05": p < 0.05,
        "note": (
            "n 很小（每个方法独立单元是题数，不是记录数）。"
            "p >= 0.05 只说明『这批判题不足以判定两者不同』，"
            "**不说明两者等效**。"
        ),
    }


def _cross_compare(het: dict, homo: dict, method: str,
                   *, label_hetero: str, label_homo: str) -> dict:
    """同一方法在**两组不同数据**上的比较（异构 vs 同构）。

    注意这不是标准的 McNemar —— 它假设两组的**题目集合相同**，
    只是跑的配置不同。本项目满足这一点（同一套 20 题）。

    ⚠️ docs 里长期引用的 `p = 0.2188` 就是这个对比的数
    （G3 异构 0.600 vs G3 同构 0.400，b+c=6，2×7/64=0.21875）。
    之前它没有任何文件来源，现在由本函数算、由 results/hetero-stats.json 存。
    """
    both = b = c = 0
    het_right = homo_right = 0
    for tid in set(het) & set(homo):
        if method not in het[tid] or method not in homo[tid]:
            continue
        both += 1
        h, o = het[tid][method], homo[tid][method]
        if h:
            het_right += 1
        if o:
            homo_right += 1
        if h and not o:
            b += 1
        elif o and not h:
            c += 1
    p = mcnemar_exact(b, c)
    return {
        "method": method,
        "data_hetero": label_hetero,
        "data_homogeneous": label_homo,
        "n_tasks": both,
        "hetero_accuracy": round(het_right / both, 4) if both else None,
        "homogeneous_accuracy": round(homo_right / both, 4) if both else None,
        "only_hetero_right": b,
        "only_homogeneous_right": c,
        "mcnemar_exact_p": round(p, 4),
        "significant_at_0.05": p < 0.05,
    }

def main(argv: list[str]) -> int:
    a = "G1_independent"
    b = "G3_ohcobid_full"
    pat = "results/h20-*/e2e.json"
    for i, x in enumerate(argv):
        if x == "--method-a" and i + 1 < len(argv):
            a = argv[i + 1]
        if x == "--method-b" and i + 1 < len(argv):
            b = argv[i + 1]
        if x == "--glob" and i + 1 < len(argv):
            pat = argv[i + 1]

    data = collect(pat, agg="all_seeds")
    if not data:
        print(f"[失败] {pat} 里没有数据")
        return 1
    data_any = collect(pat, agg="any_record")

    res = compare(data, a, b)
    res_any = compare(data_any, a, b)

    print("=" * 70)
    print(f"McNemar 精确检验：{a} vs {b}")
    print("=" * 70)
    print(f"  数据            {pat}")
    print(f"  共同任务数      {res['n_tasks']}")
    print(f"  {a} 准确率  {res[f'{a}_accuracy']}")
    print(f"  {b} 准确率  {res[f'{b}_accuracy']}")
    print()
    print(f"  只有 {a} 对    {res['only_a_right']}   (b)")
    print(f"  只有 {b} 对    {res['only_b_right']}   (c)")
    print(f"  两者一致        {res['concordant']}")
    print()
    print(f"  **精确 p 值    {res['mcnemar_exact_p']}**")
    print(f"  0.05 显著？     {'是' if res['significant_at_0.05'] else '**否**'}")
    print()
    print(f"  **另一种聚合口径**（任一 seed 对就算对）：")
    print(f"    {a} 准确率 {res_any[f'{a}_accuracy']} · {b} 准确率 {res_any[f'{b}_accuracy']}")
    print(f"    只有 {a} 对 {res_any['only_a_right']} · 只有 {b} 对 {res_any['only_b_right']}")
    print(f"    精确 p = {res_any['mcnemar_exact_p']}")
    print()
    print("  读法：")
    print("    · 配对的独立单元是**题数**，不是记录数（同题多 seed 不独立）")
    print("    · p >= 0.05 只说明「这批题不足以判定两者不同」")
    print("    · **不说明「两者等效」** —— 那是把「证据不足」说成「证据表明没有」")

    if "--write" in argv:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        merged = dict(res)
        merged["alt_aggregation_any_record"] = res_any
        merged["aggregation_warning"] = (
            "两个口径的结论可能不同 —— 对外报数时必须写明用的是哪个。"
        )

        # 第二个对比：**同一个方法，异构组 vs 同构组**。
        # 这两个数（0.600 vs 0.400）在 docs 里被反复引用，
        # 但之前没有任何文件存过它 —— 现在一起算出来存上。
        het = collect("results/hetero-B-s1/e2e.json", agg="all_seeds")
        homo = collect("results/h20-*/e2e.json", agg="all_seeds")
        merged["hetero_vs_homogeneous_G3"] = _cross_compare(
            het, homo, "G3_ohcobid_full",
            label_hetero="results/hetero-B-s1/e2e.json",
            label_homo="results/h20-*/e2e.json",
        )

        OUT.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n  ✓ 已写 {OUT.relative_to(ROOT)}")
        print("  （写进 results/ 之后，`preflight.py --build` 才能把它登记进 claims.json）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
