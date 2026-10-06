"""Phase 4B — autonomous project pipeline composition tests（只验证新增边界，3 例）。"""

import io
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_pipeline as pp          # noqa: E402


def _stub_vdc(allowed=True, write=True, scheme="LOCKED-SCHEME-PAYLOAD-XYZ"):
    def _run(*, runs_root, objective, forced_level=1, log=None):
        rid = os.path.join(runs_root, "vdc-run-001")
        os.makedirs(rid, exist_ok=True)
        if log:
            log("[stub-vdc] objective=%s" % objective[:40])
        if write:
            with io.open(os.path.join(rid, "result.json"), "w", encoding="utf-8") as f:
                json.dump({"state": "LOCK_RESOLVED" if allowed else "LOCK_DISPUTED",
                           "execution_allowed": bool(allowed),
                           "final_scheme": scheme, "ledger": [],
                           "real_provider_calls": 3}, f, ensure_ascii=False)
    return _run


def _src(tmp_path):
    s = tmp_path / "source"
    s.mkdir()
    (s / "input.txt").write_text("x\n", encoding="utf-8")
    return str(s)


def test_caseA_allowed_invokes_project_runner_exactly_once(tmp_path):
    calls = []

    def _pr(**kw):
        calls.append(kw)
        env = kw["env_builder"](workspace=str(tmp_path / "ws"),
                                run_dir=str(tmp_path / "rd"), artifacts_dir=str(tmp_path / "art"))
        return {"canonical_terminal": "SUCCESS", "orchestrator_seen": "orchestrator" in env}

    out = pp.run_autonomous_project(
        objective="给 Project Runner 加 CLI", source_project_path=_src(tmp_path),
        run_root=str(tmp_path / "runs"), run_id="r2-a",
        vdc_runner=_stub_vdc(allowed=True), project_runner_fn=_pr)
    assert len(calls) == 1, "ProjectRunner 必须恰好被调用一次"
    assert out["vdc_execution_allowed"] is True
    assert out["synthetic_lock_used"] is False
    assert out["vdc_result_digest"] and out["planner_received_vdc_output"] is True
    assert out["canonical_terminal"] == "SUCCESS"
    # VDC 真实产物被传出，且 planner 拿到的是 VDC 的 scheme
    assert out["vdc_lock_state"] == "LOCK_RESOLVED"


def test_caseB_not_allowed_fails_closed_zero_invocations(tmp_path):
    calls = []

    def _pr(**kw):                                        # pragma: no cover
        calls.append(kw)
        return {"canonical_terminal": "SUCCESS"}

    with pytest.raises(pp.VDCFailClosed):
        pp.run_autonomous_project(
            objective="x", source_project_path=_src(tmp_path),
            run_root=str(tmp_path / "runs"), run_id="r2-b",
            vdc_runner=_stub_vdc(allowed=False), project_runner_fn=_pr)
    assert calls == [], "execution_allowed=false 时 ProjectRunner 调用数必须为 0"


def test_caseC_missing_result_fails_closed_zero_invocations(tmp_path):
    calls = []

    def _pr(**kw):                                        # pragma: no cover
        calls.append(kw)
        return {"canonical_terminal": "SUCCESS"}

    with pytest.raises(pp.VDCFailClosed):
        pp.run_autonomous_project(
            objective="x", source_project_path=_src(tmp_path),
            run_root=str(tmp_path / "runs"), run_id="r2-c",
            vdc_runner=_stub_vdc(write=False), project_runner_fn=_pr)
    assert calls == [], "VDC 结果缺失时 ProjectRunner 调用数必须为 0"


# ---------------- R2 接缝回归：Planner chat adapter 必须能用 canonical API 构造 ----------------

def test_planner_chat_adapter_constructs_with_canonical_make_chat(tmp_path):
    """R2 真实失败：project_pipeline 用 make_chat(silent=True) ⇒ TypeError。
    本测试**真正走 production 闭包**构造 adapter，再调用一次（不经网络——
    make_chat 返回的 callable 在缺少可用 entry 时会 fail-closed 而不是抛 TypeError）。"""
    captured = {}

    def _pr(**kw):
        env = kw["env_builder"](workspace=str(tmp_path / "ws"), run_dir=str(tmp_path / "rd"),
                                artifacts_dir=str(tmp_path / "art"))
        orch = env["orchestrator"]
        chat = orch.planner_chat_fn
        assert callable(chat), "planner_chat_fn 必须可调用"
        try:                                    # 只验证构造/签名，不要求真实 provider
            chat({"provider": "p", "model": "m", "base_url": "", "api_key": ""},
                 [{"role": "user", "content": "x"}])
        except TypeError as e:                  # 签名错误必须在这里暴露
            raise AssertionError("planner adapter 签名错误: %s" % e)
        except Exception as e:                  # 其它异常（如缺凭据）可接受，证明签名正确
            captured["non_signature_error"] = type(e).__name__
        return {"canonical_terminal": "SUCCESS"}

    out = pp.run_autonomous_project(
        objective="x", source_project_path=_src(tmp_path),
        run_root=str(tmp_path / "runs"), run_id="seam",
        vdc_runner=_stub_vdc(allowed=True), project_runner_fn=_pr)
    assert out["canonical_terminal"] == "SUCCESS"
