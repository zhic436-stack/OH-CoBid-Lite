"""运行期事实只传播到 @3：run_root 必须在 source 之外（与守卫行为一致）。"""

import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner_dispatch as pd
import project_runner as pr
import worker_runtime as wr

KEY = "run_root **必须在 source_project_path 之外**"


def test_fact_is_worker_visible_in_v3_only():
    assert KEY in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
    assert KEY not in wr.SYS_WORKER_V1
    assert KEY not in wr.SYS_WORKER_V2


def test_contract_matches_real_guard_behaviour():
    assert "RECURSIVE_MATERIALIZATION_REFUSED" in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
    tmp = tempfile.mkdtemp(prefix="ext_")
    src = os.path.join(tmp, "src")
    os.makedirs(src, exist_ok=True)
    with pytest.raises(pr.RecursiveMaterializationRefused):
        pr.assert_materialization_not_recursive(src, os.path.join(src, "r"))
    assert pr.assert_materialization_not_recursive(src, os.path.join(tmp, "r")) is True


def test_fact_not_pushed_into_planner_prompt():
    assert KEY not in pd.sys_decompose(pd.PLANNER_PROTOCOL_V2)
