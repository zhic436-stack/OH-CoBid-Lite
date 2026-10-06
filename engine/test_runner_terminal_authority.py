"""Phase 3A / D3 —— runner 终态 authority 接线证明。

要求："不是 helper 已定义，而是 runner 实际使用"。
因此用 **AST** 机械证明生产控制流里的调用链，并证明第二套终态判断已失去 authority。
"""

import ast
import io
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import orchestrator as orch          # noqa: E402


def _run_method_ast():
    tree = ast.parse(io.open(os.path.join(HERE, "orchestrator.py"),
                             encoding="utf-8").read())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
               and n.name == "Orchestrator")
    return next(n for n in cls.body if isinstance(n, ast.FunctionDef)
                and n.name == "run")


def _called_names(fn):
    out = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name):
                out.append(f.id)
            elif isinstance(f, ast.Attribute):
                out.append(f.attr)
    return out


def _loaded_names(fn):
    return [n.id for n in ast.walk(fn) if isinstance(n, ast.Name)]


def test_runner_calls_canonical_terminal_authority():
    """★ 生产调用链：Orchestrator.run() → is_terminal_run_status()。"""
    calls = _called_names(_run_method_ast())
    assert "is_terminal_run_status" in calls, "runner 未实际调用 canonical terminal authority"


def test_runner_no_longer_uses_second_terminal_table():
    """第二套终态判断（TERMINAL_OUTCOMES）在 run() 里必须不再具有 authority。"""
    fn = _run_method_ast()
    assert "TERMINAL_OUTCOMES" not in _loaded_names(fn), \
        "run() 仍在读取 TERMINAL_OUTCOMES —— 第二套终态判断未被消除"


def test_runner_still_delegates_status_to_derive_run_status():
    fn = _run_method_ast()
    assert "_status" in _called_names(fn)
    # ★ 用 AST 调用名判定，不用字符串（否则会被注释里的同名标识符误伤）
    assert "derive_run_status" not in _called_names(fn), \
        "run() 不应直接调用 derive_run_status（应经 _status 单一入口）"


def test_status_method_is_the_single_canonical_entry():
    tree = ast.parse(io.open(os.path.join(HERE, "orchestrator.py"),
                             encoding="utf-8").read())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
               and n.name == "Orchestrator")
    st = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
              and n.name == "_status")
    assert "derive_run_status" in _called_names(st)


def test_no_action_branch_is_nonterminal_aware():
    """picked is None 分支必须含 is_terminal_run_status 守卫，且带 no_action_available 标记。"""
    src = io.open(os.path.join(HERE, "orchestrator.py"), encoding="utf-8").read()
    seg = src.split("if picked is None:")[1][:700]
    assert "is_terminal_run_status" in seg, "无可用 action 时未检查终态性"
    assert "no_action_available" in seg, "缺非终态显式标记"


def test_canonical_status_semantics_unchanged():
    """D3 不得改动 D2 已验证的 semantics。"""
    assert orch.is_terminal_run_status(orch.SUCCESS) is True
    assert orch.is_terminal_run_status(orch.BLOCKED) is True
    assert orch.is_terminal_run_status(orch.INVALID) is True
    assert orch.is_terminal_run_status(orch.RECOVERY_REQUIRED) is True
    assert orch.is_terminal_run_status(orch.WAITING) is False
    assert orch.is_terminal_run_status(orch.RUNNING) is False
