# -*- coding: utf-8 -*-
"""自证校验**接进主判定路径**了没有。

## 为什么要有这个测试

外部评审第 1 条：`cobid.py` 与 `metrics.py` 用的是**同一个** `run_validator(..., expected)`，
所以「错答进入执行 0/20」是**结构性保证**，不是检出能力。
`self_proving.py` 写好了、测过了，但**在 `src/` 里没有任何调用者** —— 等于没接。

（2026-10-29 之前的事实：`grep self_proving src/` 零命中。）

## 这个测试证明什么

1. `collect_metrics()` 现在会**并行**算一路 `self_prove()`，结果落在同一条 `TaskMetrics` 里；
2. 那一路**真的不读 `expected`** —— 所以把它判错的东西改了，它仍然独立给结论；
3. `summarize()` 把「一致 / 误杀 / 漏过 / 不可判」分开统计，
   **「判不了」不算「判错」**。

## 它不证明什么

不证明自证器的**准确率**。准确率要拿真实运行数据量
（`docs/SELF-PROVING-EXPERIMENT.md` 有 978 个文件的复评结果）。
这里只钉住「接上了、而且判不了与判错分开」这两件事。
"""

from __future__ import annotations

from ohcobid.baselines.base import MethodResult
from ohcobid.evaluation.metrics import TaskMetrics, collect_metrics, judge, summarize
from ohcobid.evaluation.metrics import TaskSpec as _TS  # noqa: F401  (类型提示用)


def _task(**over) -> object:
    from ohcobid.tasks.schemas import TaskSpec

    base = dict(
        task_id="t-proof-1",
        category="resource",
        prompt="从若干物品里选一组使价值最大且不超容量",
        expected=9,
        validator="numeric_exact",
        metadata={
            "capacity": 10,
            "items": [
                {"name": "A", "size": 5, "value": 5},
                {"name": "B", "size": 5, "value": 4},
                {"name": "C", "size": 3, "value": 3},
            ],
        },
    )
    base.update(over)
    return TaskSpec(**base)


def _metrics(answer: str, expect_ok: bool, **over) -> TaskMetrics:
    task = _task(**over)
    outcome = judge(task, answer)
    assert outcome.ok is expect_ok, f"前置：expected 判定应为 {expect_ok}，实际 {outcome.ok}"
    return collect_metrics(
        method_name="G3_ohcobid_full",
        task=task,
        result=MethodResult(method="G3_ohcobid_full", task_id=task.task_id, answer_text=answer),
        outcome=outcome,
        seed=0,
        duration_ms=1.0,
        transports=[],
        llm_clients=[],
    )


def test_self_prove_is_actually_wired() -> None:
    """**这条是 ADR 式的**：没有它，`self_prove` 就可能再次变成没人调用的孤儿。"""
    m = _metrics("9", expect_ok=True)
    assert m.self_prove_kind is not None, "self_prove 没被调用：collect_metrics 没接上"
    assert m.self_prove_kind in ("self_proved", "structure_only", "unprovable")


def test_wrong_answer_is_marked_by_both_paths() -> None:
    """错答：`expected` 那路判错，自证那路也应判错（本题可重算）。"""
    m = _metrics("7", expect_ok=False)
    assert m.correct is False
    assert m.self_prove_kind in ("self_proved", "structure_only"), (
        f"这道题应当可自证，实际 kind={m.self_prove_kind}、reason={m.self_prove_reason}"
    )
    assert m.self_prove_ok is False, f"自证应判错，实际 {m.self_prove_ok}"


def test_unprovable_is_not_counted_as_wrong() -> None:
    """**判不了 ≠ 判错。** 缺 metadata 时必须落 `unprovable`，不能伪装成判了。"""
    task = _task(metadata={})  # 把 items/capacity 抽掉
    outcome = judge(task, "9")
    m = collect_metrics(
        method_name="G3",
        task=task,
        result=MethodResult(method="G3", task_id=task.task_id, answer_text="9"),
        outcome=outcome,
        seed=0,
        duration_ms=1.0,
        transports=[],
        llm_clients=[],
    )
    assert m.self_prove_kind == "unprovable", (
        f"缺 metadata 应判为 unprovable，实际 {m.self_prove_kind}"
    )


def test_summary_separates_unprovable_from_miss() -> None:
    """汇总必须把「判不了」与「漏过」分开 —— 混在一起就把能力说大了。"""
    ok = _metrics("9", expect_ok=True)
    wrong = _metrics("7", expect_ok=False)
    report = summarize([ok, wrong])["G3_ohcobid_full"]
    assert report["runs"] == 2
    assert report["self_prove_judged"] == 2
    assert report["self_prove_unprovable"] == 0
    assert report["self_prove_false_kill"] == 0
    assert report["self_prove_miss"] == 0
    assert report["self_prove_agreement"] == 1.0


def test_self_prove_does_not_read_expected() -> None:
    """**核心**：把 `expected` 改成一个荒谬值，自证那路的结论不能跟着改。

    这一条直接对着评审第 1 条 —— 如果它跟着变，说明它其实也读了 expected。
    """
    m_normal = _metrics("7", expect_ok=False)
    # expected 改成字符串垃圾：`expected` 那路会判错（numeric_exact 取不到数），
    # 但自证那路只看 metadata + answer，**结论不该变**。
    m_tampered = _metrics("7", expect_ok=False, expected="\u4e0d\u662f\u6570\u5b57")
    assert m_tampered.self_prove_ok == m_normal.self_prove_ok
    assert m_tampered.self_prove_kind == m_normal.self_prove_kind

# ---------------------------------------------------------------- 回归（评审实测）
def test_knapsack_item_names_with_digits_must_pass() -> None:
    """**回归 1**：`["w1","w2","w3","w5"]` 必须判对。

    外部评审 2026-10-29 用真实数据重放时发现：`_numeric` 抓「最后一个数字」，
    于是从 `"w5"` 里读出 `5.0`，报「声明价值 5.0 ≠ 175」——
    **43 条正确答案全部被判错（特异度 0）**。这条钉住它。
    """
    from ohcobid.validation.self_proving import self_prove

    task = {
        "category": "knapsack",
        "metadata": {
            "capacity": 10,
            "items": [
                {"name": "w1", "size": 2, "value": 30},
                {"name": "w2", "size": 3, "value": 40},
                {"name": "w3", "size": 4, "value": 55},
                {"name": "w5", "size": 1, "value": 50},
            ],
        },
    }
    ok, kind, reason = self_prove(task, '["w1","w2","w3","w5"]')
    assert kind == "self_proved", f"应可自证，实际 kind={kind} reason={reason}"
    assert ok is True, f"这组选择总价值 175 = DP 最优，应判对，实际 {ok}: {reason}"


def test_label_form_conflict_answer_is_unprovable_not_wrong() -> None:
    """**回归 2**：`["甲","乙"]` 必须落 `unprovable`，**不能算判错**。

    外部评审实测：`_prove_conflict` 把「元素不是规则编号」报成 `ok=False`，
    而 `structure_only` 又被算进可判 —— 于是 36 条 label 形式的正确答案成了假杀。
    """
    from ohcobid.validation.self_proving import self_prove

    task = {"category": "conflict", "metadata": {"note": "没有 rules 字段"}}
    ok, kind, reason = self_prove(task, '["甲","乙"]')
    assert kind == "unprovable", (
        f"label 形式的答案判不了，必须落 unprovable，实际 kind={kind} reason={reason}"
    )
    assert ok is False


def test_free_text_answer_is_unprovable_not_false_kill() -> None:
    """**回归 3**：长自由文本里提到所有物品名，不能因此判错。

    G2 的长答案会在推理里列出 alpha/beta/gamma/delta/eps，
    原来的正则全命中 -> 总重 90 > 50 -> 假杀。
    """
    from ohcobid.validation.self_proving import self_prove

    task = {
        "category": "resource",
        "metadata": {
            "capacity": 50,
            "items": [
                {"name": "alpha", "size": 20, "value": 10},
                {"name": "beta", "size": 20, "value": 10},
                {"name": "gamma", "size": 20, "value": 10},
                {"name": "delta", "size": 20, "value": 10},
                {"name": "eps", "size": 10, "value": 5},
            ],
        },
    }
    prose = '我先比较 alpha、beta、gamma、delta、eps 的重量，最后选 ["alpha","beta"]。'
    ok, kind, reason = self_prove(task, prose)
    assert kind == "unprovable", (
        f"自由文本形状判不了，必须落 unprovable（不能假杀），实际 kind={kind} reason={reason}"
    )


def test_structure_only_is_not_counted_as_judged() -> None:
    """`structure_only` 不算可判 —— 它只验形状，没有任何语义判断。"""
    from ohcobid.evaluation.metrics import TaskMetrics, summarize

    m1 = TaskMetrics(method="G3", task_id="a", category="c", seed=0,
                     correct=True, self_prove_kind="self_proved", self_prove_ok=True)
    m2 = TaskMetrics(method="G3", task_id="b", category="c", seed=0,
                     correct=True, self_prove_kind="structure_only", self_prove_ok=False)
    rep = summarize([m1, m2])["G3"]
    assert rep["self_prove_judged"] == 1, "只有 self_proved 算可判"
    assert rep["self_prove_structure_only"] == 1, "structure_only 单列"
    assert rep["self_prove_false_kill"] == 0, "structure_only 不能被算成假杀"

