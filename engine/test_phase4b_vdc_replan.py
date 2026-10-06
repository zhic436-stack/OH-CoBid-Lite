"""Phase 4B：VDC 计划质量不合格 ⇒ 项目级有界重跑的确定性测试。

冻结约束同时验证：重跑**不**重调 Decomposer（`chat.calls == 1` 由 test_planner_dispatch 保证），
因此这里用 fake `vdc_runner` 断言"VDC 阶段被重跑、且每次尝试各是一次 VDC 调用"。
"""

import io
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import project_pipeline as pp                                            # noqa: E402


def _src(tmp):
    d = os.path.join(tmp, "srcproj")
    os.makedirs(d, exist_ok=True)
    with io.open(os.path.join(d, "a.txt"), "w", encoding="utf-8") as f:
        f.write("x\n")
    return d


def _runner(flags, calls=None):
    """fake VDC runner：按 flags 依次产出 execution_allowed 结果（各一个新 run 目录）。"""
    state = calls if calls is not None else {"n": 0}

    def _r(*, runs_root, objective, forced_level=1, log=None):
        state["n"] += 1
        os.makedirs(runs_root, exist_ok=True)
        ok = flags[min(state["n"] - 1, len(flags) - 1)]
        rid = "20260101-0000%02d-deadbeef" % state["n"]
        d = os.path.join(runs_root, rid)
        os.makedirs(d, exist_ok=True)
        with io.open(os.path.join(d, "result.json"), "w", encoding="utf-8") as f:
            json.dump({"state": "LOCK_RESOLVED" if ok else "LOCK_DISPUTED",
                       "execution_allowed": bool(ok),
                       "final_scheme": "方案原文：把 get_port 改成显式判断 None"},
                      f, ensure_ascii=False)
    return _r, state


def _fake_pr(terminal="SUCCESS"):
    def _fn(*, objective, source_project_path, run_root, run_id, env_builder=None, steps=6,
            pack="legacy"):
        return {"canonical_terminal": terminal, "run_id": run_id, "run_root": run_root}
    return _fn


def test_plan_quality_rejection_triggers_bounded_vdc_rerun(tmp_path, monkeypatch):
    monkeypatch.setenv("DSH_VDC_REPLAN_BUDGET", "2")
    src = _src(str(tmp_path))
    run_root = os.path.join(str(tmp_path), "runs")
    runner, calls = _runner([False, True])
    out = pp.run_autonomous_project(objective="o", source_project_path=src, run_root=run_root,
                                    run_id="p1", vdc_runner=runner, project_runner_fn=_fake_pr(),
                                    steps=4)
    assert calls["n"] == 2, ("VDC 阶段必须被重跑一次（每次一个 VDC run）", calls)
    rd = os.path.join(run_root, "p1")
    rep = os.path.join(rd, "vdc-replan-attempts.json")
    assert os.path.exists(rep), "必须落盘 vdc-replan-attempts.json（provenance）"
    with io.open(rep, encoding="utf-8") as f:
        j = json.load(f)
    assert j["budget"] == 2 and len(j["attempts"]) == 1
    assert j["attempts"][0]["reason"] == "PLAN_QUALITY_REJECTION"
    assert j["attempts"][0]["execution_allowed_before"] is False
    assert j["final_execution_allowed"] is True
    assert j["decomposer_calls_per_attempt"] == 1
    assert (out or {}).get("canonical_terminal") == "SUCCESS"


def test_replan_exhausted_still_fails_closed_without_fabrication(tmp_path, monkeypatch):
    monkeypatch.setenv("DSH_VDC_REPLAN_BUDGET", "1")
    src = _src(str(tmp_path))
    run_root = os.path.join(str(tmp_path), "runs")
    runner, calls = _runner([False])                    # 始终不合格
    with pytest.raises(pp.VDCFailClosed):
        pp.run_autonomous_project(objective="o", source_project_path=src, run_root=run_root,
                                  run_id="p2", vdc_runner=runner, project_runner_fn=_fake_pr(),
                                  steps=4)
    assert calls["n"] == 2, ("初始 1 次 + 有界重跑 1 次", calls)
    rd = os.path.join(run_root, "p2")
    rep = os.path.join(rd, "vdc-replan-attempts.json")
    assert os.path.exists(rep)
    with io.open(rep, encoding="utf-8") as f:
        j = json.load(f)
    assert len(j["attempts"]) == 1 and j["final_execution_allowed"] is False
    # fail-closed：不得伪造 terminal / lock
    pres = os.path.join(rd, "pipeline-result.json")
    assert os.path.exists(pres)
    with io.open(pres, encoding="utf-8") as f:
        pr = json.load(f)
    assert pr.get("canonical_terminal") is None
    assert pr.get("fail_closed") is True
    assert pr.get("project_runner_invocations") == 0
