"""RECURSIVE_MATERIALIZATION_ALLOWED：run_root 不得落入 source tree（canonical path）。"""

import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_runner as pr


def _paths():
    tmp = tempfile.mkdtemp(prefix="pr_guard_t_")
    src = os.path.join(tmp, "src")
    os.makedirs(os.path.join(src, "sub"), exist_ok=True)
    return src, os.path.join(src, "runs"), os.path.join(tmp, "runs")


def test_run_root_inside_source_is_refused():
    src, inside, _ = _paths()
    with pytest.raises(pr.RecursiveMaterializationRefused):
        pr.assert_materialization_not_recursive(src, inside)


def test_run_root_equal_to_source_is_refused():
    src, _, _ = _paths()
    with pytest.raises(pr.RecursiveMaterializationRefused):
        pr.assert_materialization_not_recursive(src, src)


def test_run_root_outside_source_is_allowed():
    src, _, outside = _paths()
    assert pr.assert_materialization_not_recursive(src, outside) is True


def test_public_run_project_refuses_before_copying():
    src, inside, _ = _paths()
    with pytest.raises(pr.RecursiveMaterializationRefused):
        pr.run_project(objective="o", source_project_path=src, run_root=inside, run_id="x",
                       env_builder=lambda **kw: {"orchestrator": None})


def test_sibling_prefix_is_not_falsely_refused():
    """`src` 与 `src-other` 前缀相同但不是子目录 ⇒ 必须允许（避免字符串前缀误判）。"""
    tmp = tempfile.mkdtemp(prefix="pr_guard_p_")
    src = os.path.join(tmp, "src")
    sibling = os.path.join(tmp, "src-other")
    os.makedirs(src, exist_ok=True)
    os.makedirs(sibling, exist_ok=True)
    assert pr.assert_materialization_not_recursive(src, sibling) is True
