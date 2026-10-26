# -*- coding: utf-8 -*-
"""`validator_strength.py` 的纯逻辑：分臂、锁计数、异议逐字一致的对照。

## 这个模块在验证什么

它比较两个 arm：`base`（原 validator）与 `truth`（原 validator + 真值复校）。
想证明的是「**只把再验证那一步换掉，其他东西一个字都没动**」。

所以它的辅助函数里有几条关键不变量值得单独测：

- `_truth_validator`：原 validator **不通过**时，必须**原样返回**原 outcome
  （含 `reason`）—— 否则两臂交付的异议文本就不一样了，「只换了再验证」这句话就假了；
- `_objection_identity`：两臂的异议必须逐字相同，这是那条不变量的**实测**；
- `_lock_counts`：按 `lock_decision` 计数，键是决策名不是布尔。
"""
from __future__ import annotations

from ohcobid.experiments import validator_strength as vs
from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind


# ── _validator_for ───────────────────────────────────────────────────────
class _Case:
    """最小可用的 case 替身：只需要 `validator` 与 `truth_check`。"""

    def __init__(self, validator, truth_check=lambda a: True, correct_answer="42"):
        self.case_id = "c1"
        self.validator = validator
        self.truth_check = truth_check
        # `_truth_validator` 在假闭环分支里会把正确答案写进 reason，
        # 所以 case 必须有这个字段
        self.correct_answer = correct_answer


def test_validator_for_returns_original_on_base_arm():
    """`base` 臂**必须**直接返回原 validator（不是包一层）—— 包装会改变行为。"""
    orig = lambda a: CheckOutcome(ok=True)
    case = _Case(orig)
    assert vs._validator_for(case, "base") is orig


def test_truth_validator_passes_through_when_base_fails():
    """**核心不变量**：原 validator 判否时，`truth` 臂要原样返回那个 outcome。

    返回一个新的 `CheckOutcome(ok=False)` 也会让测试「看起来通过」，
    但 `reason` 文本会变 —— 而异议内容正是两臂对比时要保持不变的东西。
    """
    original = CheckOutcome(ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="原话：超出容量")
    case = _Case(lambda a: original)
    out = vs._validator_for(case, "truth")("任意答案")
    assert out is original          # 同一个对象，逐字相同
    assert out.reason == "原话：超出容量"


def test_truth_validator_passes_through_when_truth_check_ok():
    """原 validator 通过、真值也通过 ⇒ 仍然返回原 outcome（不动）。"""
    original = CheckOutcome(ok=True)
    case = _Case(lambda a: original, truth_check=lambda a: True)
    assert vs._validator_for(case, "truth")("x") is original


def test_truth_validator_overrides_only_on_false_closure():
    """**只在这一种情况下**换掉结论：形式通过但真值不通过（假闭环）。"""
    case = _Case(lambda a: CheckOutcome(ok=True), truth_check=lambda a: False)
    out = vs._validator_for(case, "truth")("x")
    assert out.ok is False
    assert out.kind == FatalErrorKind.F4_VERIFIABLE
    assert "真值复校" in out.reason


# ── _cell_key ────────────────────────────────────────────────────────────
def test_cell_key_is_task_set_slash_arm():
    assert vs._cell_key("ill_posed", "truth") == "ill_posed/truth"


# ── _lock_counts ─────────────────────────────────────────────────────────
def test_lock_counts_groups_by_decision():
    rows = [
        {"lock_decision": "lock"},
        {"lock_decision": "lock"},
        {"lock_decision": "pass"},
    ]
    assert vs._lock_counts(rows) == {"lock": 2, "pass": 1}


def test_lock_counts_empty_is_empty_dict():
    assert vs._lock_counts([]) == {}


# ── _objection_identity ──────────────────────────────────────────────────
def test_objection_identity_counts_only_paired_rows():
    """只比较「两臂都有记录」的案例；单臂的样本不参与（不能算作一致）。"""
    # ⚠️ 必须用 `_cases()` 里的**真实** case_id —— `_objection_identity`
    # 是「遍历所有任务集 × 所有案例、按 id 去 index 里找」，编一个 id 它会直接跳过，
    # `compared` 就是 0（第一版踩过）。
    task_set = vs.TASK_SETS[0]
    case_id = vs._cases(task_set)[0].case_id
    rows = [
        {"task_set": task_set, "case_id": case_id, "validator_arm": "base",
         "objection_delivered": "超出容量"},
        {"task_set": task_set, "case_id": case_id, "validator_arm": "truth",
         "objection_delivered": "超出容量"},
    ]
    out = vs._objection_identity(rows)
    assert out["compared"] == 1
    assert out["identical"] == 1
    assert out["mismatched"] == []


def test_objection_identity_flags_a_differing_objection():
    """两臂异议文本不同时必须记进 `mismatched` —— 那说明「只换了再验证」不成立。"""
    task_set = vs.TASK_SETS[0]
    case_id = vs._cases(task_set)[0].case_id
    rows = [
        {"task_set": task_set, "case_id": case_id, "validator_arm": "base",
         "objection_delivered": "原话 A"},
        {"task_set": task_set, "case_id": case_id, "validator_arm": "truth",
         "objection_delivered": "原话 B"},
    ]
    out = vs._objection_identity(rows)
    assert out["compared"] == 1
    assert out["identical"] == 0
    assert out["mismatched"] == [task_set + "/" + case_id]
