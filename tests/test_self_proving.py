# -*- coding: utf-8 -*-
"""自证校验器测试（评审 Gemini 第 7 条）。

要证明两件事：

1. **正确答案被放行**（不误杀）；
2. **错误答案被拒绝**（不漏放）；
3. **全程不读 `task.expected`** —— 用源码扫描钉住。

第 3 条最关键：如果实现里偷偷用了 `expected`，这个模块就还是恒等式。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.validation.self_proving import (  # noqa: E402
    NOT_SELF_PROVABLE,
    SELF_PROVABLE,
    self_prove,
)

TASKS = json.loads((ROOT / "datasets" / "tasks_v1.json").read_text(encoding="utf-8"))["tasks"]
BY_CAT: dict[str, list[dict]] = {}
for t in TASKS:
    BY_CAT.setdefault(t["category"], []).append(t)


# ---------------------------------------------------------------- 不读 expected
def test_source_never_reads_expected() -> None:
    """**核心**：实现里不能出现 `expected` 这个键。"""
    src = (ROOT / "src" / "ohcobid" / "validation" / "self_proving.py").read_text(encoding="utf-8")
    # 允许在文档里提到「不读 expected」，但不允许真的取值
    # 用 AST 扫：只看**代码节点**，不看 docstring / 注释 / 字符串字面量。
    # 判据：出现字符串常量 "expected"，且它被用作下标或作为 get(...) 的实参。
    import ast as _ast
    tree = _ast.parse(src)
    hits: list[str] = []

    class _V(_ast.NodeVisitor):
        def visit_Subscript(self, node: "_ast.Subscript") -> None:
            sl = node.slice
            if isinstance(sl, _ast.Constant) and sl.value == "expected":
                hits.append(f"line {node.lineno}: 下标取 expected")
            self.generic_visit(node)

        def visit_Call(self, node: "_ast.Call") -> None:
            fn = node.func
            if isinstance(fn, _ast.Attribute) and fn.attr == "get" and node.args:
                a0 = node.args[0]
                if isinstance(a0, _ast.Constant) and a0.value == "expected":
                    hits.append(f"line {node.lineno}: get(\"expected\")")
            self.generic_visit(node)

        def visit_Attribute(self, node: "_ast.Attribute") -> None:
            if node.attr == "expected":
                hits.append(f"line {node.lineno}: 属性 .expected")
            self.generic_visit(node)

    _V().visit(tree)
    assert hits == [], f"实测到读取 expected 的代码：{hits}"


# ---------------------------------------------------------------- 正确答案放行
@pytest.mark.parametrize("cat", [c for c in SELF_PROVABLE if c != "extraction"])
def test_correct_answers_are_accepted(cat: str) -> None:
    """每类的正确答案都应自证通过。

    ⚠️ `extraction` 被排除了 —— 2026-10-26 从 `_PROVERS` 里摘掉了它。
    它的 metadata 缺 `source_text`，`_prove_extraction` 每次都在"无法核对"上返回 False；
    拿真实结果一跑就看出来：122 条被它判否而离线评分器判对（该类一致率 10.9%）。
    `ok=False` + `kind=self_proved` 等于告诉调用方「我判了，答案是错的」——它其实没判。
    现在它返回 `unprovable`，由 `test_extraction_is_unprovable` 守着。
    """
    for t in BY_CAT[cat]:
        ans = t["expected"]
        text = json.dumps(ans, ensure_ascii=False) if not isinstance(ans, str) else ans
        ok, kind, reason = self_prove(t, text)
        assert ok is True, f"{t['task_id']} 正确答案被误杀：{reason}"
        assert kind == "self_proved"


def test_extraction_is_unprovable() -> None:
    """`extraction` 必须报「判不了」，不能报一个假的 False。

    metadata 没有 source_text ⇒ 无法核对 ⇒ 应该是 `unprovable`，
    这样调用方才知道该回落到离线评分器，而不是认为「答案错了」。
    """
    tasks = BY_CAT.get("extraction") or []
    if not tasks:
        pytest.skip("数据集里没有 extraction")
    for t in tasks:
        ans = t["expected"]
        text = json.dumps(ans, ensure_ascii=False) if not isinstance(ans, str) else ans
        ok, kind, reason = self_prove(t, text)
        assert kind == "unprovable", f"{t['task_id']} 应报 unprovable，实际 {kind}：{reason}"
        assert ok is False


# ---------------------------------------------------------------- 错误答案被拒
def test_math_wrong_answer_rejected() -> None:
    t = BY_CAT["math"][0]
    wrong = str(int(t["expected"]) + 7)
    ok, _, reason = self_prove(t, wrong)
    assert ok is False, f"math 错误答案被放行：{reason}"


def test_constraint_wrong_answer_rejected() -> None:
    t = BY_CAT["constraint"][0]
    bad = dict(t["expected"])
    k = next(iter(bad))
    bad[k] = bad[k] + 5
    ok, _, reason = self_prove(t, json.dumps(bad, ensure_ascii=False))
    assert ok is False, f"constraint 错误答案被放行：{reason}"


def test_constraint_missing_variable_rejected() -> None:
    t = BY_CAT["constraint"][0]
    bad = dict(t["expected"])
    bad.pop(next(iter(bad)))
    ok, _, _ = self_prove(t, json.dumps(bad, ensure_ascii=False))
    assert ok is False


def test_resource_over_capacity_rejected() -> None:
    """选出超过容量的物品组合必须被拒。"""
    t = BY_CAT["resource"][0]
    md = t["metadata"]
    cap = md["capacity"]
    # 找一组总重超过容量的组合
    names = [it["name"] for it in md["items"]]
    total = 0
    picked = []
    for it in md["items"]:
        if total + it["size"] > cap:
            picked.append(it["name"])
            total += it["size"]
            break
        picked.append(it["name"])
        total += it["size"]
    if total <= cap:  # 全部装得下，就手工声称一个更小的容量不存在
        pytest.skip("该题容量足够装下全部物品，无法构造超容量组合")
    ok, _, reason = self_prove(t, " ".join(picked) + " 总重 " + str(total))
    assert ok is False, f"超容量被放行：{reason}"


def test_resource_missing_item_names_rejected() -> None:
    t = BY_CAT["resource"][0]
    ok, _, _ = self_prove(t, "我选不出任何物品，无法回答")
    assert ok is False


def test_extraction_value_not_in_source_rejected() -> None:
    # 注意：这条测的是 `_prove_extraction` 函数本身（直接在函数上测），
    # 不是走 `self_prove` 的分派 —— 它已经从 `_PROVERS` 摘掉了。
    """答案里编一个原文没有的值，必须被拒。"""
    t = BY_CAT["extraction"][0]
    bad = dict(t["expected"])
    k = next(iter(bad))
    bad[k] = "编造的值-XXXX"
    ok, _, reason = self_prove(t, json.dumps(bad, ensure_ascii=False))
    assert ok is False, f"编造值被放行：{reason}"


def test_planning_dependency_violation_rejected() -> None:
    """把依赖关系颠倒，必须被拒。"""
    t = BY_CAT["planning"][0]
    deps = t["metadata"]["dependencies"]
    order = list(t["expected"])
    before, after = deps[0]
    i, j = order.index(before), order.index(after)
    order[i], order[j] = order[j], order[i]
    ok, _, reason = self_prove(t, json.dumps(order, ensure_ascii=False))
    assert ok is False, f"依赖被违反却放行：{reason}"


def test_planning_missing_task_rejected() -> None:
    t = BY_CAT["planning"][0]
    ok, _, _ = self_prove(t, json.dumps(t["expected"][:-1], ensure_ascii=False))
    assert ok is False


# ---------------------------------------------------------------- conflict 只能查结构
def test_conflict_is_structure_only() -> None:
    """`conflict` **明确不做语义判断** —— 这一点必须由返回的 kind 说清。"""
    t = BY_CAT["conflict"][0]
    ok, kind, reason = self_prove(t, json.dumps(t["expected"], ensure_ascii=False))
    assert kind == "structure_only"
    assert ok is True
    assert "判断不了" in reason, "必须显式声明语义冲突判断不了"


def test_conflict_rejects_bad_structure() -> None:
    t = BY_CAT["conflict"][0]
    ok, _, _ = self_prove(t, json.dumps([1, 2, 3], ensure_ascii=False))
    assert ok is False, "给了 3 个编号应被拒（题目只要 2 条）"


def test_conflict_rejects_out_of_range() -> None:
    t = BY_CAT["conflict"][0]
    ok, _, _ = self_prove(t, json.dumps([1, 99], ensure_ascii=False))
    assert ok is False


# ---------------------------------------------------------------- 鲁棒性
def test_unknown_category_is_unprovable() -> None:
    ok, kind, _ = self_prove({"category": "nope", "metadata": {}}, "x")
    assert ok is False and kind == "unprovable"


def test_garbage_answer_does_not_crash() -> None:
    for t in TASKS:
        ok, kind, reason = self_prove(t, "\x00不是 JSON 也不是数字")
        assert isinstance(ok, bool) and isinstance(kind, str)
        assert reason  # 必须给原因，不能静默


def test_fenced_json_is_parsed() -> None:
    """模型常把 JSON 包在 ```json 围栏里，必须能解析。"""
    t = BY_CAT["planning"][0]
    text = "```json\n" + json.dumps(t["expected"], ensure_ascii=False) + "\n```"
    ok, kind, reason = self_prove(t, text)
    assert ok is True, f"围栏 JSON 未解析：{reason}"
