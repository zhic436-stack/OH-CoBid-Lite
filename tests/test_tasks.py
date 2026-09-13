"""任务集与 validator 的离线测试。

覆盖三类风险：
1. 数据集本身是否合规（规模、类别覆盖、可确定性复现、不泄露答案）；
2. **每个任务的参考解必须通过自己的 validator**（validator 与生成器不自相矛盾）；
3. 错误答案必须被拒绝，且错误类型落在 F1/F4 内。
"""

from __future__ import annotations

import json

import pytest

from ohcobid.protocol import FatalErrorKind
from ohcobid.tasks import (
    CATEGORIES,
    build_dataset,
    get_validator,
    load_dataset,
    registered_names,
    run_validator,
    save_dataset,
)


def _reference_answer(task):
    """该任务的参考解（资源分配任务用 metadata 里记录的最优选择）。"""
    if task.validator == "knapsack_selection":
        return task.metadata["best_selection"]
    return task.expected


# --------------------------------------------------------------------- 数据集本身
def test_dataset_has_expected_shape_and_coverage():
    tasks = build_dataset()
    assert len(tasks) == 30
    assert len({task.task_id for task in tasks}) == 30
    assert {task.category for task in tasks} == set(CATEGORIES)
    for category in CATEGORIES:
        assert sum(1 for task in tasks if task.category == category) == 5


def test_dataset_is_deterministic_for_same_seed():
    assert build_dataset(seed=7) == build_dataset(seed=7)
    assert build_dataset(seed=7) != build_dataset(seed=8)


def test_public_view_hides_expected_answer():
    for task in build_dataset():
        public = task.to_public_dict()
        assert set(public) == {"task_id", "category", "prompt"}
        assert "expected" not in public
        assert "metadata" not in public


def test_dataset_save_and_load_roundtrip(tmp_path):
    tasks = build_dataset(instances_per_template=2)
    path = save_dataset(tasks, tmp_path / "tasks.json", seed=20260913)
    assert path.exists()
    assert load_dataset(path) == tasks


def test_build_dataset_rejects_invalid_instance_count():
    with pytest.raises(ValueError):
        build_dataset(instances_per_template=0)


# --------------------------------------------------------------------- validator 正确性
def test_every_task_validator_is_registered():
    names = registered_names()
    for task in build_dataset():
        assert task.validator in names, f"{task.task_id} 使用了未注册的 validator"


def test_unknown_validator_raises():
    with pytest.raises(KeyError):
        get_validator("no_such_validator")


def test_every_reference_solution_passes_its_validator():
    """最重要的一条：validator 必须认可生成器给出的参考解。"""
    for task in build_dataset():
        outcome = run_validator(
            task.validator, _reference_answer(task), task.expected, task.metadata
        )
        assert outcome.ok is True, f"{task.task_id} 参考解未通过: {outcome.reason}"


def test_empty_answers_are_rejected():
    for task in build_dataset():
        outcome = run_validator(task.validator, "", task.expected, task.metadata)
        assert outcome.ok is False
        assert outcome.kind in (FatalErrorKind.F1_SCHEMA, FatalErrorKind.F4_VERIFIABLE)


def test_wrong_answers_are_rejected_for_every_category():
    by_category = {task.category: task for task in build_dataset()}

    math = by_category["math"]
    assert run_validator(math.validator, math.expected + 1, math.expected, math.metadata).ok is False

    constraint = by_category["constraint"]
    broken = {"x": constraint.expected["x"] + 1, "y": constraint.expected["y"]}
    assert (
        run_validator(constraint.validator, broken, constraint.expected, constraint.metadata).ok
        is False
    )

    resource = by_category["resource"]
    assert (
        run_validator(
            resource.validator, ["__不存在的物品__"], resource.expected, resource.metadata
        ).ok
        is False
    )

    extraction = by_category["extraction"]
    tampered = dict(extraction.expected)
    first_key = next(iter(tampered))
    tampered[first_key] = "__wrong__"
    assert (
        run_validator(extraction.validator, tampered, extraction.expected, extraction.metadata).ok
        is False
    )

    conflict = by_category["conflict"]
    non_conflicting = sorted(set(range(1, 5)) - set(conflict.expected))
    assert (
        run_validator(
            conflict.validator, non_conflicting, conflict.expected, conflict.metadata
        ).ok
        is False
    )

    planning = by_category["planning"]
    reversed_order = list(reversed(planning.expected))
    assert (
        run_validator(
            planning.validator, reversed_order, planning.expected, planning.metadata
        ).ok
        is False
    )


# --------------------------------------------------------------------- 解析容错
def test_numeric_validator_accepts_prose_answer():
    math = next(task for task in build_dataset() if task.category == "math")
    answer = f"计算结果是 {math.expected}。"
    assert run_validator(math.validator, answer, math.expected, math.metadata).ok is True


def test_json_extraction_tolerates_code_fence_and_prose():
    extraction = next(task for task in build_dataset() if task.category == "extraction")
    fenced = (
        "抽取结果如下："
        + chr(10)
        + "```json"
        + chr(10)
        + json.dumps(extraction.expected, ensure_ascii=False)
        + chr(10)
        + "```"
    )
    outcome = run_validator(
        extraction.validator, fenced, extraction.expected, extraction.metadata
    )
    assert outcome.ok is True


def test_json_validator_flags_unparsable_answer_as_schema_error():
    extraction = next(task for task in build_dataset() if task.category == "extraction")
    outcome = run_validator(
        extraction.validator, "我无法完成这个任务。", extraction.expected, extraction.metadata
    )
    assert outcome.ok is False
    assert outcome.kind == FatalErrorKind.F1_SCHEMA


def test_knapsack_validator_rejects_over_capacity_selection():
    resource = next(task for task in build_dataset() if task.category == "resource")
    all_names = [item["name"] for item in resource.metadata["items"]]
    outcome = run_validator(resource.validator, all_names, resource.expected, resource.metadata)
    # 全选必然超容量（capacity = 总占用的一半），因此必须被拒绝
    assert outcome.ok is False


def test_constraint_validator_reports_broken_equation():
    constraint = next(task for task in build_dataset() if task.category == "constraint")
    outcome = run_validator(
        constraint.validator,
        {"x": 999, "y": 999},
        constraint.expected,
        constraint.metadata,
    )
    assert outcome.ok is False
    assert "约束不成立" in (outcome.reason or "")


def test_planning_validator_accepts_alternative_valid_order():
    """拓扑序不唯一：另一个合法顺序也必须通过。"""
    planning = next(task for task in build_dataset() if task.category == "planning")
    dependencies = planning.metadata["dependencies"]
    tasks = list(planning.metadata["tasks"])

    # 独立算出一个合法顺序（不断选"不作为任何未满足依赖后继"的任务），
    # 检验 validator 不是只认 expected
    order: list[str] = []
    remaining = set(tasks)
    pending = [list(pair) for pair in dependencies]
    while remaining:
        ready = sorted(
            name
            for name in remaining
            if all(after != name for _, after in pending)
        )
        assert ready, "依赖关系存在环，生成器有误"
        chosen = ready[0]
        order.append(chosen)
        remaining.discard(chosen)
        pending = [pair for pair in pending if pair[0] != chosen]

    outcome = run_validator(planning.validator, order, planning.expected, planning.metadata)
    assert outcome.ok is True, f"合法拓扑序被拒绝: {outcome.reason}"
