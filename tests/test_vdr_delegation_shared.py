# -*- coding: utf-8 -*-
"""跑 900 次实验的那个 baseline，用的是**同一套** VDR 代码。

## 这个测试防的是什么

`docs/OPEN-ITEMS.md` 第 2 条曾经写着：

> **三套 VDR 图与代码的对应关系**：README 描述 `protocol/vdr.py`，
> 跑实验的是 `baselines/cobid_objection.py`
> …**`cobid_objection.py` 缺同等的不变量测试**

**这个担心的前提是错的。** `CoBidObjectionMethod.run` 在
`baselines/cobid_objection.py:96` 直接调用 `vdr.run_vdr(...)` ——
**它不自己实现状态机**，所以 `tests/test_vdr_audit.py` 覆盖的那 10 条不变量
（只 VALIDATED 能阻断、ARCHIVED 不算已解决、归档不可重开、非法迁移抛错、
history 只追加、异议不可被静默忽略…）**同样约束着跑实验的那条路径**。

**但「同一个函数」这件事口头说说没用** —— 有人可能哪天复制一份状态机进去。
所以这里用 **AST 静态检查**把它钉住：

1. `cobid_objection.py` 里必须真的出现对 `vdr.run_vdr` 的调用；
2. 它**不得**自己构造 `Objection`（那是实现状态机的信号）。

这样「不变量测试覆盖跑实验的代码」这句话就永远成立，不靠记性。
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "src" / "ohcobid" / "baselines" / "cobid_objection.py"


@pytest.fixture(scope="module")
def tree() -> ast.Module:
    if not TARGET.is_file():
        pytest.skip("cobid_objection.py 不存在")
    return ast.parse(TARGET.read_text(encoding="utf-8"))


def _attribute_calls(tree: ast.Module) -> list[str]:
    """收集形如 `x.y(...)` 的调用，返回 "x.y" 字符串。"""
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            base = node.func.value
            if isinstance(base, ast.Name):
                out.append(base.id + "." + node.func.attr)
    return out


def test_baseline_delegates_to_shared_vdr(tree: ast.Module) -> None:
    """跑实验的 baseline 必须真的调 `vdr.run_vdr`，而不是自己实现一套。"""
    calls = _attribute_calls(tree)
    assert "vdr.run_vdr" in calls, (
        "`cobid_objection.py` 没有调用 `vdr.run_vdr` —— "
        "如果它改成自己实现，`tests/test_vdr_audit.py` 的 10 条不变量就不再覆盖它了"
    )


def test_baseline_does_not_build_its_own_objection(tree: ast.Module) -> None:
    """它不得自己构造 `Objection` —— 那说明状态机被复制了一份。"""
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = None
            if isinstance(func, ast.Attribute):
                name = func.attr
            elif isinstance(func, ast.Name):
                name = func.id
            if name == "Objection":
                hits.append(f"line {getattr(node, 'lineno', '?')}")
    assert not hits, (
        "`cobid_objection.py` 自己构造了 Objection（" + ", ".join(hits) + "）—— "
        "状态机应当只有一份（`protocol/vdr.py`），否则不变量测试覆盖不到"
    )


def test_shared_vdr_really_exposes_the_invariants() -> None:
    """`vdr` 里那套不变量确实存在（防止有人把状态机挪走后本测试变成空转）。"""
    from ohcobid.protocol import vdr

    assert hasattr(vdr, "run_vdr"), "vdr.run_vdr 不存在"
    assert hasattr(vdr, "Objection"), "vdr.Objection 不存在"
    assert hasattr(vdr, "VDRRecord"), "vdr.VDRRecord 不存在"
    # 关键不变量：只有 VALIDATED 能阻断
    assert hasattr(vdr, "is_blocking"), "vdr.is_blocking 不存在"
