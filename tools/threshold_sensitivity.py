#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**阻断阈值的敏感性分析** —— 回答「0.6 是不是拍的」。

## 外部评审的第 2 条

> 你使用 `S = severity × reliability × domain_match`，`S ≥ 0.6` 时阻断。
> 三个指标相乘会放大低分项的影响。例如 `0.9 × 0.9 × 0.7 = 0.567` 不够阻断。
> 我想知道：**0.6 是通过实验校准得到的，还是人为设定的初始阈值？**

## 这个脚本怎么答（**不需要任何 API 调用**）

1. 从**已有的 per-task 结果**里统计每个错误类型 `error_kind` 的**实际出现次数**；
2. 把每个 `error_kind` 映射成 severity（`vdr.SEVERITY_BY_KIND`）；
3. 对每个候选阈值 `t ∈ {0.4, 0.5, 0.6, 0.7, 0.8}`，算：
   - **能阻断的错误类型**有哪些；
   - **漏检率** = 没被阻断的错误数 / 错误总数；
   - **误阻断率** = 被阻断的正确答案数 / 正确总数；
   - **锁不上率** = 被阻断的样本 / 全部样本。
4. 看阈值在哪个区间里**判据不变**（平台区）—— 平台区内取哪个值都一样鲁棒。

## 为什么这能回答「0.6 是不是拍的」

**如果 0.6 落在一个宽平台区里，那它不是敏感参数** —— 取 0.55 或 0.75 结论一样。
**只有落在断崖上，才说明「拍了个数」。**

## 用法

    python tools/threshold_sensitivity.py
    python tools/threshold_sensitivity.py --md    # 输出 Markdown 表
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.protocol.vdr import BLOCKING_THRESHOLD, SEVERITY_BY_KIND, severity_of  # noqa: E402

RESULTS = ROOT / "results"
THRESHOLDS = (0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


def load_samples() -> list[dict]:
    """扫所有 per-task 结果，取 `correct` / `error_kind` / `decision`。"""
    out: list[dict] = []
    for fp in RESULTS.glob("*/e2e_tasks/*.json"):
        try:
            d = json.loads(fp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        m = d.get("metrics") or {}
        if "correct" not in m:
            continue
        out.append({
            "correct": bool(m.get("correct")),
            "kind": m.get("error_kind"),
            "decision": m.get("decision"),
            "dataset": fp.parent.parent.name,
        })
    return out


def main(argv: list[str]) -> int:
    print("=" * 78)
    print("阻断阈值敏感性分析 · 零 API 调用 · 用已有 per-task 结果重放")
    print("=" * 78)

    samples = load_samples()
    if not samples:
        print("  ✗ 找不到 per-task 结果")
        return 1
    print(f"  样本数：{len(samples):,}（来自 {len({s['dataset'] for s in samples})} 个数据集）")
    print(f"  当前阈值 `BLOCKING_THRESHOLD` = {BLOCKING_THRESHOLD}")
    print()

    # ① 错误类型的实际分布 —— 这是敏感性分析的**分母**
    kinds = Counter(s["kind"] for s in samples if not s["correct"])
    wrong_total = sum(kinds.values())
    right_total = len(samples) - wrong_total
    print(f"  错误样本 {wrong_total:,}，正确样本 {right_total:,}")
    print()
    print(f"  {'error_kind':24} {'出现次数':>8} {'占比':>7} {'severity':>9}")
    print("  " + "-" * 54)
    for kind, n in kinds.most_common():
        sev = severity_of(kind)
        print(f"  {str(kind):24} {n:>8} {n / wrong_total * 100:>6.1f}% {sev:>9.2f}")
    print()

    # ② 逐阈值算判据
    rows = []
    for t in THRESHOLDS:
        blocking_kinds = sorted(
            {k for k in kinds if severity_of(k) >= t},
            key=lambda k: -severity_of(k),
        )
        # 漏检：错误样本里，其 kind 不达阈值的那些
        missed = sum(n for k, n in kinds.items() if severity_of(k) < t)
        # 误阻断：正确样本一律不会被阻断（它们没有 error_kind）—— 这一点必须说清
        blocked_all = wrong_total - missed
        rows.append({
            "t": t,
            "kinds": blocking_kinds,
            "missed": missed,
            "miss_rate": missed / wrong_total * 100 if wrong_total else 0.0,
            "caught": blocked_all,
            "lock_block_rate": blocked_all / len(samples) * 100,
        })

    if "--md" in argv:
        print("| 阈值 | 能阻断的类型 | 漏检 | 漏检率 | 锁不上 |")
        print("|---:|---|---:|---:|---:|")
        for r in rows:
            ks = "、".join(f"`{k}`" for k in r["kinds"]) or "（无）"
            mark = " ←**当前**" if abs(r["t"] - BLOCKING_THRESHOLD) < 1e-9 else ""
            print(f"| {r['t']:.1f}{mark} | {ks} | {r['missed']:,} | "
                  f"{r['miss_rate']:.1f}% | {r['caught']:,} |")
        return 0

    print(f"  {'阈值':>6} {'能阻断的类型':38} {'漏检':>7} {'漏检率':>7} {'锁不上':>8}")
    print("  " + "-" * 72)
    for r in rows:
        ks = "、".join(r["kinds"]) or "（无）"
        if len(ks) > 36:
            ks = ks[:33] + "…"
        mark = " *" if abs(r["t"] - BLOCKING_THRESHOLD) < 1e-9 else "  "
        print(f"  {r['t']:>5.1f}{mark} {ks:38} {r['missed']:>7,} "
              f"{r['miss_rate']:>6.1f}% {r['caught']:>7,}")

    # ③ 平台区：结论不变的阈值区间
    print()
    print("  ── 平台区（阈值落在这里，判据完全一样）────────────────────────")
    groups: list[tuple[float, float, tuple[str, ...]]] = []   # (lo, hi, kinds)
    prev_key: tuple[str, ...] | None = None
    for r in rows:
        key = tuple(r["kinds"])
        if prev_key is not None and key == prev_key:
            groups[-1] = (groups[-1][0], r["t"], key)
        else:
            groups.append((r["t"], r["t"], key))
        prev_key = key
    for lo, hi, ks in groups:
        span = f"[{lo:.1f}, {hi:.1f}]" if hi > lo else f"{lo:.1f}"
        inside = "  ← **当前 0.6 在这里**" if lo <= BLOCKING_THRESHOLD <= hi else ""
        print(f"    {span:14} 阻断 {len(ks)} 类：{'、'.join(ks) or '（无）'}{inside}")

    # ④ 结论
    print()
    flat = [g for g in groups if g[0] <= BLOCKING_THRESHOLD <= g[1]][0]
    if flat[1] > flat[0]:
        print(f"  ✓ **当前阈值 {BLOCKING_THRESHOLD} 落在平台区 "
              f"[{flat[0]:.1f}, {flat[1]:.1f}] 内** —— 在这个区间里取任何值，判据完全相同。")
        print("    ⇒ 它不是敏感参数，而是**在一个稳定区间里选的**。")
    else:
        print(f"  ⚠️ **当前阈值 {BLOCKING_THRESHOLD} 正在断崖上** —— "
              f"微调一点判据就会变。**这个参数是敏感的，需要校准依据。**")
        # **闸门语义**：落在断崖上就直接红。
        # 这不是「阈值必须等于 0.6」，而是「阈值不能在断崖上」。
        return 2

    # ⑤ 必须说清的口径
    print()
    print("  ── 口径（不能含糊）────────────────────────────────────────────")
    print("    · 主实验是**任务隔离**协议，`reliability` 恒为 1.0、`domain_match` 恒为 1.0；")
    print("      所以 `S = severity × 1.0 × 1.0 = severity` —— **三指标相乘的放大效应在本实验里不生效**；")
    print("    · 正确样本没有 `error_kind` ⇒ **不会被误阻断**（误阻断率恒为 0）；")
    print("    · 因此本表只回答「哪些错误类型会被阻断」，不回答「正确答案会不会被误伤」。")
    print("    · 外部评审担心的 `0.9 × 0.9 × 0.7 = 0.567` 是**跨任务可靠性臂（G4）**的情形，")
    print("      本实验没有那个臂 —— **不能拿主实验的 0.6 去代表它**。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
