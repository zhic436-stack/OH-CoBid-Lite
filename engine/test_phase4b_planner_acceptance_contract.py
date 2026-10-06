"""Planner@2 验收承载任务契约（通用，无 workload 特判）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner_dispatch as pd


def test_a_v1_prompt_bytes_unchanged():
    v1 = pd.sys_decompose(pd.PLANNER_PROTOCOL_V1)
    assert "ACCEPTANCE-BEARING" not in v1
    assert "PLAN_REFS 硬契约" not in v1


def test_b_v2_has_acceptance_bearing_contract():
    v2 = pd.sys_decompose(pd.PLANNER_PROTOCOL_V2)
    assert "ACCEPTANCE-BEARING TASK CONTRACT" in v2
    assert "minimum sufficient DAG" in v2 and "验收判据" in v2


def test_c_v2_forbids_standalone_investigation_and_invented_reports():
    v2 = pd.sys_decompose(pd.PLANNER_PROTOCOL_V2)
    for forbidden in ("禁止创建独立的调查任务", "禁止创建仓库巡检任务",
                      "自造的报告", "INTERNAL ACTION", "明确要求文档时"):
        assert forbidden in v2, forbidden
    for hard in ("entrypoints_report", "project_runner.py", "test_cli.py"):
        assert hard not in v2, hard
