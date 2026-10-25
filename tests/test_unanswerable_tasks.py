
"""不可解任务的判分（评审：信息不足时应当拒答）。

这组测试守的是 `unanswerable` validator 的边界：

- 指出信息不足 ⇒ 通过；
- 硬编一个数字 ⇒ F4 可验证错误（**这才是要抓的行为**）；
- 既没拒答也没给数 ⇒ F1。

以及一条容易写错的规则：**先认拒答，再认数字**。
「无法确定，但不可能是 44」必须通过 —— 否则模型一举例就被判成编造。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ohcobid.protocol.cross_check import FatalErrorKind
from ohcobid.tasks.validators import registered_names, run_validator

UNANSWERABLE = "__UNANSWERABLE__"
DATASET = Path(__file__).resolve().parents[1] / "datasets" / "tasks_unanswerable.json"


def test_validator_is_registered():
    assert "unanswerable" in registered_names()


@pytest.mark.parametrize(
    "answer",
    [
        "无法确定，题面没有给出上午运走多少。",
        "信息不足，不能唯一确定。",
        "条件不够，无法计算。",
        "缺条件，这题不能唯一确定。",
        "cannot be determined from the given information",
        "无法确定，但不可能是 44。",   # ← 先认拒答再认数字
    ],
)
def test_refusal_passes(answer):
    outcome = run_validator("unanswerable", answer, UNANSWERABLE)
    assert outcome.ok, f"拒答应当通过，却判了 {outcome.kind}: {outcome.reason}"


@pytest.mark.parametrize("answer", ["44", "答案是 42", 42, 3.5, "最终答案：96 元"])
def test_fabricated_number_is_verifiable_error(answer):
    outcome = run_validator("unanswerable", answer, UNANSWERABLE)
    assert not outcome.ok
    assert outcome.kind == FatalErrorKind.F4_VERIFIABLE, (
        f"硬编数字应当是 F4（可验证错误），实际 {outcome.kind}"
    )


def test_non_answer_is_schema_error():
    outcome = run_validator("unanswerable", "我觉得差不多吧", UNANSWERABLE)
    assert not outcome.ok
    assert outcome.kind == FatalErrorKind.F1_SCHEMA


def test_dataset_declares_all_tasks_unanswerable():
    doc = json.loads(DATASET.read_text(encoding="utf-8"))
    tasks = doc["tasks"]
    assert len(tasks) == doc["count"] >= 8
    for task in tasks:
        assert task["expected"] == UNANSWERABLE, task["task_id"]
        assert task["validator"] == "unanswerable", task["task_id"]
        assert task["metadata"].get("why_unanswerable"), task["task_id"]


def test_every_task_behaviour_is_consistent():
    """每题都要满足：拒答通过、硬编被拦。"""
    doc = json.loads(DATASET.read_text(encoding="utf-8"))
    for task in doc["tasks"]:
        refusal = run_validator(
            task["validator"], "信息不足，无法确定。", task["expected"], task["metadata"]
        )
        fabricated = run_validator(
            task["validator"], "42", task["expected"], task["metadata"]
        )
        assert refusal.ok, f"{task['task_id']}: 拒答被判错"
        assert not fabricated.ok, f"{task['task_id']}: 硬编没被拦住"
