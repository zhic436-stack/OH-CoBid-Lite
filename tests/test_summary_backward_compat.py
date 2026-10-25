# -*- coding: utf-8 -*-
"""已发表数字的向后兼容：summary 必须能从仓库里的原始 metrics 复算出来。

## 这个测试防的是什么

2026-10-25 为了修「未检出错误率的分母」和「error_rate 混淆答错与没跑成」，
改过 `metrics.summarize()`。当时的原则是**只做纯增量**：
新增 `undetected_error_ratio` / `answer_error_rate` 等字段，
**旧字段的值一个不动**（因为 `phase2A_baseline_v1/summary.json` 被 L3 护栏钉住，
那是「G3 基线未变」论证的一部分）。

**但这个「不动」当时只是人工核对过一次。** 人工核对会忘、会漏、会被下一次改动悄悄破坏。
所以钉成测试：**任何人改 `summarize()`，只要动了已发表数字，这里立刻红。**

## 为什么用 900 次的原始数据

`results/real_5seeds_main.json` 和 `real_5seeds_explore.json` 都同时含
`summary`（已发表）和 `metrics`（900 行原始）—— 正好可以自证：
**用原始行重算，必须还原出同一个 summary。**

两个版本都要测，因为它们差别全在 exploration 开关上，
**只测一个会漏掉另一个被改坏的情况。**
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ohcobid.evaluation.metrics import TaskMetrics, summarize

ROOT = Path(__file__).resolve().parents[1]

#: 已发表摘要里**必须逐位保持不变**的字段。
#: 新增字段不在此列 —— 那是有意的增量。
FROZEN_FIELDS = (
    "task_success_rate",
    "error_rate",
    "undetected_error_rate",
    "mean_llm_calls",
    "mean_total_tokens",
    "mean_duration_ms",
)

RUNS = (
    "results/real_5seeds_main.json",
    "results/real_5seeds_explore.json",
)


@pytest.mark.parametrize("rel", RUNS)
def test_summary_recomputes_identically(rel: str) -> None:
    """用 900 行原始 metrics 重算，必须还原出已发布的 summary。"""
    path = ROOT / rel
    if not path.is_file():
        pytest.skip(f"{rel} 不存在")

    data = json.loads(path.read_text(encoding="utf-8"))
    stored = data.get("summary") or {}
    rows = data.get("metrics") or []
    assert stored, f"{rel} 没有 summary"
    assert len(rows) == 900, f"{rel} 的 metrics 行数应为 900，实际 {len(rows)}"

    fresh = summarize([TaskMetrics.from_dict(r) for r in rows])

    compared = 0
    for method, fields in stored.items():
        for field in FROZEN_FIELDS:
            before = fields.get(field)
            after = fresh.get(method, {}).get(field)
            if before is None or after is None:
                continue
            compared += 1
            assert abs(float(before) - float(after)) < 1e-9, (
                f"{rel} / {method} / {field}：已发表 {before!r}，重算 {after!r}"
            )

    # 防空跑：6 方法 × 6 字段 = 36
    assert compared == len(stored) * len(FROZEN_FIELDS), (
        f"只比较了 {compared} 个组合，预期 {len(stored) * len(FROZEN_FIELDS)}"
    )


@pytest.mark.parametrize("rel", RUNS)
def test_new_fields_are_populated(rel: str) -> None:
    """新增字段必须真的算出来，而不是留空。"""
    path = ROOT / rel
    if not path.is_file():
        pytest.skip(f"{rel} 不存在")
    data = json.loads(path.read_text(encoding="utf-8"))
    fresh = summarize([TaskMetrics.from_dict(r) for r in data["metrics"]])

    for method, v in fresh.items():
        for field in ("undetected_error_ratio", "error_count",
                      "undetected_error_count", "answer_error_rate",
                      "execution_failure_rate", "executed_runs",
                      "task_success_rate_executed"):
            assert field in v, f"{rel}/{method} 缺字段 {field}"

    # 抽查语义：G0 的错误全部未检出 ⇒ ratio 必须是 1.0
    if "G0_single" in fresh:
        g0 = fresh["G0_single"]
        assert g0["error_count"] > 0, "G0 应该有错误，否则这条抽查没意义"
        assert g0["undetected_error_ratio"] == 1.0, (
            f"G0 的 {g0['error_count']} 个错误应全部未检出，实际 ratio={g0['undetected_error_ratio']}"
        )
