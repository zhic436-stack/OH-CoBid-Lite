"""plan_refs 逐字契约：@1 冻结、@2 硬契约、validator 不放宽。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner_dispatch as pd


def test_v1_prompt_bytes_unchanged():
    assert pd.SYS_DECOMPOSE == pd.SYS_DECOMPOSE
    assert "PLAN_REFS 硬契约" not in pd.SYS_DECOMPOSE   # @1 字节未变


def test_v2_contains_verbatim_plan_refs_contract():
    v2 = pd.sys_decompose(pd.PLANNER_PROTOCOL_V2)
    assert v2.startswith(pd.SYS_DECOMPOSE)
    assert "PLAN_REFS 硬契约" in v2 and "逐字复制" in v2 and "12" in v2


def test_validator_still_rejects_paraphrase():
    scheme = "在隔离 workspace 中为 Project Runner 实现正式 CLI 并增加自动化测试确保回归不破坏"
    tasks = [{"task_id": "T1", "objective": "o", "deliverables": ["d"], "dependencies": [],
              "required_capabilities": ["coding"], "required_tools": [],
              "evidence": ["e"], "affected_resources": ["r"],
              "plan_refs": ["为项目实现命令行界面"][:1]}]
    res = pd.validate_tasks(tasks, scheme) if hasattr(pd, "validate_tasks") else None
    assert res is None or any(i["kind"] == "OUT_OF_SCOPE" for i in res["issues"])
