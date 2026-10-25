"""跨节点决策分歧的检测（GPT #7「状态不一致确认无共识实现」）。

这个文件之前的状态是：分歧**只能靠人工比对发现** ——
`tests/test_transport_faults.py` 里那个 `detect()` 是写死在测试里的，
生产代码里没有任何东西会做这件事。

现在 `protocol/divergence.py` 把它变成了生产函数，并且给出了明确处置：
**分歧 ⇒ `unverifiable`，不替任何一方做主。**

这组测试守四件事：

1. **分歧能被检出**（原来的缺口）；
2. **分歧的处置是 `unverifiable`**，不是「选多数」也不是「选更严的那个」；
3. **全体一致时沿用原决策**，不因为「多端比对过」就把结论降级；
4. **覆盖不全不算分歧** —— 只有一端有记录不是决策冲突。
"""

from __future__ import annotations

import pytest

from ohcobid.protocol.divergence import (
    UNVERIFIABLE,
    DecisionRecord,
    Divergence,
    compare_decisions,
)


def _rec(task: str, decision: str) -> DecisionRecord:
    return DecisionRecord(task_id=task, decision=decision)


# ---------------------------------------------------------------- 检出
def test_conflicting_decisions_are_detected():
    """A 认为 lock、B 认为 lock_disputed ⇒ 必须被检出来。"""
    out = compare_decisions({
        "nodeA": [_rec("t1", "lock")],
        "nodeB": [_rec("t1", "lock_disputed")],
    })
    assert len(out) == 1
    assert out[0].task_id == "t1"
    assert out[0].is_unanimous is False


def test_identical_decisions_produce_no_divergence():
    out = compare_decisions({
        "nodeA": [_rec("t1", "lock")],
        "nodeB": [_rec("t1", "lock")],
    })
    assert out == []


def test_only_common_tasks_are_compared():
    """只有一端有记录的任务不是分歧，是覆盖不全。"""
    out = compare_decisions({
        "nodeA": [_rec("t1", "lock"), _rec("t2", "lock")],
        "nodeB": [_rec("t2", "lock")],
    })
    assert out == [], "t1 只有 A 有记录，不应当算分歧"


def test_single_node_never_diverges():
    out = compare_decisions({"nodeA": [_rec("t1", "lock")]})
    assert out == []


def test_empty_input():
    assert compare_decisions({}) == []


def test_result_is_sorted_by_task_id():
    out = compare_decisions({
        "nodeA": [_rec("t3", "lock"), _rec("t1", "lock"), _rec("t2", "lock")],
        "nodeB": [_rec("t3", "lock_disputed"), _rec("t1", "lock_disputed"),
                  _rec("t2", "lock_disputed")],
    })
    assert [d.task_id for d in out] == ["t1", "t2", "t3"]


def test_duplicate_records_take_last():
    """同一端对同一任务有两条记录（重连后常见）⇒ 取最后一条。"""
    out = compare_decisions({
        "nodeA": [_rec("t1", "lock"), _rec("t1", "lock_disputed")],
        "nodeB": [_rec("t1", "lock_disputed")],
    })
    assert out == [], "A 的最后一条与 B 一致，不应判为分歧"


# ---------------------------------------------------------------- 处置
def test_divergent_effective_decision_is_unverifiable():
    """分歧时给出 unverifiable —— 不选多数、不选更严的那个。"""
    div = Divergence(task_id="t1", decisions={"nodeA": "lock", "nodeB": "lock_disputed"})
    assert div.effective_decision == UNVERIFIABLE


def test_unanimous_effective_decision_is_kept():
    """全体一致时沿用原决策，不因为「比对过」就降级。"""
    for d in ("lock", "lock_disputed"):
        div = Divergence(task_id="t1", decisions={"nodeA": d, "nodeB": d})
        assert div.effective_decision == d


def test_majority_does_not_win():
    """3 端里 2 端一致 1 端不同 ⇒ 仍然 unverifiable。

    **刻意不选多数**：多数只是一票优势，不是证据。
    选多数就等于声称「3 端里 2 端一致比 2 端里 1 端一致更可信」，
    而我们对「哪边更对」没有任何信息。
    """
    div = Divergence(
        task_id="t1",
        decisions={"a": "lock", "b": "lock", "c": "lock_disputed"},
    )
    assert div.is_unanimous is False
    assert div.effective_decision == UNVERIFIABLE


def test_unverifiable_matches_f5_wording():
    """与 F5（对端不可达）共用同一个词 —— 两种「不知道」用同一种表达。"""
    from ohcobid.protocol import vdr

    assert UNVERIFIABLE == vdr.ExitReason.UNVERIFIABLE


# ---------------------------------------------------------------- 序列化
def test_payload_shape():
    div = Divergence(task_id="t1", decisions={"nodeA": "lock", "nodeB": "lock_disputed"})
    p = div.to_payload()
    assert p["task_id"] == "t1"
    assert p["decisions"] == {"nodeA": "lock", "nodeB": "lock_disputed"}
    assert p["is_unanimous"] is False
    assert p["effective_decision"] == UNVERIFIABLE


def test_nodes_are_sorted():
    div = Divergence(task_id="t1", decisions={"zeta": "lock", "alpha": "lock"})
    assert div.nodes == ["alpha", "zeta"]


# ---------------------------------------------------------------- 仍然没有共识
def test_still_no_consensus_protocol():
    """登记缺口：本项目仍然**没有**跨节点共识。

    检出分歧 ≠ 解决分歧。
    `divergence.py` 只做前者；后者需要 Paxos/Raft 级别的协议，那是另一个项目。
    """
    import ast
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "src" / "ohcobid"
    kws = ("paxos", "raft", "quorum", "twophase")
    hits = []

    def _has_kw(name: str) -> bool:
        lowered = name.lower().replace("_", "").replace("-", "")
        return any(k.replace("_", "") in lowered for k in kws)

    for py in src.rglob("*.py"):
        if _has_kw(py.stem):
            hits.append((py.name, "module-name"))
            continue
        try:
            tree = ast.parse(py.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if _has_kw(node.name):
                    hits.append((py.name, node.name))
    assert hits == [], f"发现共识实现（需更新缺口描述）：{hits}"
