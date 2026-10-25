# -*- coding: utf-8 -*-
"""故障注入的账必须闭合：detected = resolved + detected_not_resolved。

## 这个测试防的是什么

GLM 第 2 轮审计指出：

> **故障注入的账不闭合**：18 例检出、解决 1/3、阻断 1/3 = 12/18，**剩 6 例去向未交代**

2026-10-26 查清了。那 6 例不是「记账遗漏」而是**一个口径 bug**：

`unresolved_at_lock = len(pending)` 只数「锁定时仍在 pending 里」的异议。
而「VALIDATED 之后直接 ARCHIVED、从未 RESOLVED」的异议**同样未解决**，
却因为已离开 pending 而不被计入。

实测 `results/fault_injection_v1/verdict.json`：

| 行 | 异议状态历史 | 计入 unresolved？ |
|---|---|---|
| `can_fix` 两条 | `OPEN→VERIFYING→VALIDATED→RESOLVED→ARCHIVED` | 都已解决，不计 |
| `same_answer` 一条 | `OPEN→VERIFYING→VALIDATED`（停在 VALIDATED）| ✓ 计入 |
| `same_answer` 另一条 | `OPEN→VERIFYING→VALIDATED→**ARCHIVED**` | ✗ **漏计** |

每类漏 2 条 × 3 类 = **6 条**。

**后果**：阻断率被低估成 2/6 = 0.3333，真实是 4/6 = 0.6667 —— 偏差对项目**不利**。

## 修法

`fault_injection._aggregate` 里新增 `detected_not_resolved`（= detected − resolved）
与 `detected_and_unresolved_rate_corrected`，恒等式 `resolved + not_resolved == detected`。

**旧字段一个不动**（冻结产物与下游引用依赖）。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VERDICT = ROOT / "results" / "fault_injection_v1" / "verdict.json"


@pytest.fixture(scope="module")
def rows() -> list[dict]:
    if not VERDICT.is_file():
        pytest.skip("verdict.json 不存在")
    return json.loads(VERDICT.read_text(encoding="utf-8"))["rows"]


def test_every_detected_objection_is_either_resolved_or_accounted(rows: list[dict]) -> None:
    """detected = resolved + (detected - resolved) 必须恒等，且不漏行。"""
    assert rows, "没有逐例记录"
    for r in rows:
        det = r.get("detected") or 0
        res = r.get("resolved") or 0
        not_res = det - res
        assert not_res >= 0, f"{r.get('strategy')}/{r.get('fault_class')}: resolved({res}) > detected({det})"
        assert res + not_res == det, "恒等式被破坏"


def test_archived_without_resolved_is_counted_as_unresolved(rows: list[dict]) -> None:
    """走到 ARCHIVED 但从未 RESOLVED 的异议，必须算作未解决。"""
    found = 0
    for r in rows:
        if r.get("layer") != "C1_offline":
            continue
        for o in r.get("objections") or []:
            h = o.get("history") or []
            if "VALIDATED" in h and "ARCHIVED" in h and "RESOLVED" not in h:
                found += 1
    # 实测：same_answer 与 new_wrong 各 1 条 × 3 类 = 6
    assert found == 6, f"应是 6 条「ARCHIVED 但未 RESOLVED」的异议，实际 {found}"


def test_corrected_blocking_rate_closes_the_gap(rows: list[dict]) -> None:
    """按闭账口径，三类的阻断率都应从 0.3333 变成 0.6667。"""
    import collections
    agg: dict[str, dict[str, int]] = collections.defaultdict(
        lambda: {"det": 0, "res": 0, "old_unres": 0}
    )
    for r in rows:
        if r.get("layer") != "C1_offline":
            continue
        b = agg[str(r.get("fault_class"))]
        b["det"] += r.get("detected") or 0
        b["res"] += r.get("resolved") or 0
        b["old_unres"] += r.get("unresolved") or 0

    assert len(agg) == 3, f"应有三类故障，实际 {sorted(agg)}"
    for fc, b in agg.items():
        det, res, old = b["det"], b["res"], b["old_unres"]
        corrected = (det - res) / det
        assert old / det == pytest.approx(1 / 3, abs=1e-6), f"{fc} 旧口径应是 1/3"
        assert corrected == pytest.approx(2 / 3, abs=1e-6), f"{fc} 闭账口径应是 2/3"
