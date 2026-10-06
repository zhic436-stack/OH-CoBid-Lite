"""R16 根因回归：合法 JSON + 残留尾巴（Extra data）⇒ 无损 envelope 修复。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner_dispatch as pd
import vdc_lite

R16_RAW = ('{"tasks":[{"task_id":"T1","objective":"x","deliverables":["d"],'
           '"dependencies":[],"required_capabilities":["coding"],"required_tools":[],'
           '"evidence":["e"],"affected_resources":["r"],"plan_refs":["p"]}]}'
           ',"constraint_coverage":{}}')


def test_r16_trailing_data_now_yields_the_real_tasks():
    tasks, cov = pd.parse_tasks(R16_RAW)
    assert len(tasks) == 1 and tasks[0]["task_id"] == "T1"


def test_no_tasks_are_invented_when_output_is_truly_empty():
    assert pd.parse_tasks('{"tasks":[]}') == ([], {})


def test_output_without_any_json_still_fails_closed():
    assert pd.parse_tasks("我认为应该先阅读 project_runner.py 再决定") == ([], {})


def test_top_level_array_is_still_accepted_losslessly():
    tasks, cov = pd.parse_tasks('[{"task_id":"T1"}]')
    assert tasks == [{"task_id": "T1"}] and cov == {}


def test_well_formed_envelope_unchanged():
    assert vdc_lite.parse_json('{"action":"list_dir","path":"."}') == {
        "action": "list_dir", "path": "."}
