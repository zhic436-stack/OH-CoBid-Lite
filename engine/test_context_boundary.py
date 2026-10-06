"""context_boundary（`context_boundary_schema = 1`）的验收 —— 1-2 Context Attribution。

覆盖用户 2026-09-28 裁定 C / D / E：

  C 边界 provenance 必须**在装配时产生**，逐消息记 component 字节范围 + 摘要；
    未覆盖内容显式成为 unattributed，**不消失**；provenance 自身不得进入 messages。
  D 只报 **internal structural attribution**，每个分量带 basis；
    **禁止** provider token 归属表述。
  E `boundary_reconstruction_match` 必须是"逐字节重建原 messages"，不是"差不多覆盖"。

★ 最强的 0-byte 硬门不是合成 golden，而是**正式 canary 的真实记录**：
  加 provenance 之后，那两条 run 的 prompt 必须仍能逐字节复现（replay PASS）。
"""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audit_run_evidence as audit      # noqa: E402
import context_boundary as cb           # noqa: E402
import context_manager as cm            # noqa: E402
import context_metrics as cmx           # noqa: E402
import context_pack as cp               # noqa: E402

LEGACY = cp.legacy()
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)

PAIRS = [
    {"index": 0, "kind": "read_file", "path": "sandbox/port_util.py", "ok": True,
     "assistant": '{"action": "read_file", "path": "sandbox/port_util.py"}',
     "user": '观察结果：{"ok": true, "kind": "read_file", "content": "DEFAULT_PORT = 8080\\n"}'},
    {"index": 1, "kind": "write_file", "path": "sandbox/port_util.py", "ok": True,
     "assistant": '{"action": "write_file", "path": "sandbox/port_util.py", "content": "X"}',
     "user": '观察结果：{"ok": true, "kind": "write_file"}'},
    {"index": 2, "kind": "run_command", "command": "python -m pytest sandbox/test_port_util.py -q",
     "ok": True, "exit_code": 0,
     "assistant": '{"action": "run_command", "command": "python -m pytest sandbox/test_port_util.py -q"}',
     "user": '观察结果：{"ok": true, "kind": "run_command", "exit_code": 0}'},
]
TASK = {"task_id": "T-CB", "objective": "修好 get_port", "deliverables": ["sandbox/port_util.py"],
        "dependencies": [], "required_capabilities": ["coding"], "required_tools": [],
        "evidence": ["python -m pytest sandbox/test_port_util.py -q"],
        "affected_resources": ["sandbox/port_util.py"]}


def _build(pack, step=3, pairs=None, max_steps=12):
    return cm.build_messages(pack=pack, system_text=cm.SYS_TEXT if hasattr(cm, "SYS_TEXT")
                             else "SYS", task_text="TASK BRIEF", pairs=pairs or PAIRS,
                             step=step, max_steps=max_steps, policy=None)


# ---------------- C：装配时产生 + 逐字节覆盖 ----------------


@pytest.mark.parametrize("pack,name", [(LEGACY, "legacy@1"), (V3, "layered-context@3")])
def test_boundary_is_produced_at_assembly_and_reconstructs_byte_exact(pack, name):
    messages, meta = _build(pack)
    bd = meta["context_boundary"]
    assert bd["schema"] == cb.CONTEXT_BOUNDARY_SCHEMA
    assert bd["basis"] == cb.BASIS_BYTES
    v = cb.verify_boundary(messages, bd)
    assert v["boundary_reconstruction_match"] is True, (name, v)
    assert v["ranges_non_overlapping"] and v["ranges_within_message"]
    assert v["component_digest_matches_slice"] and v["message_digest_matches"]
    assert v["coverage_complete"] is True
    assert v["unattributed_bytes"] == 0, "我们的装配器每条消息恰属一层，不该有未归属字节"
    assert v["provenance_absent_from_messages"] is True


def test_every_component_carries_a_basis_and_no_provider_claim():
    messages, meta = _build(V3)
    bd = meta["context_boundary"]
    for m in bd["messages"]:
        for c in m["components"]:
            assert c["basis"] == cb.BASIS_BYTES
    att = cb.attribute(messages, bd, estimate_tokens=cm.estimate_tokens)
    assert att["basis"] == cb.BASIS_BYTES
    assert any(r.get("token_basis") == cb.BASIS_TOKENS for r in att["components"])
    blob = repr(att)
    assert "provider_tokens_in_" not in blob
    assert "authoritative total" in att["note"]


def test_uncovered_bytes_become_explicit_unattributed_and_do_not_disappear():
    """构造一个只覆盖部分字节的 layout：剩余字节必须显式成为 unattributed。"""
    messages = [{"role": "user", "content": "ABCDEFGHIJ"}]
    layout = [{"i": 0, "layer": "state_snapshot", "byte_start": 0, "byte_end": 4}]
    bd = cb.build_boundary(messages, layout)
    kinds = [c["kind"] for c in bd["messages"][0]["components"]]
    assert kinds == ["state_snapshot", cb.UNATTRIBUTED]
    v = cb.verify_boundary(messages, bd)
    assert v["unattributed_bytes"] == 6
    assert v["boundary_reconstruction_match"] is True, v


def test_provenance_never_enters_messages():
    m1, meta1 = _build(V3)
    m2, _ = cm.build_messages(pack=V3, system_text="SYS", task_text="TASK BRIEF",
                              pairs=PAIRS, step=3, max_steps=12, policy=None)
    assert m1 == m2, "provenance 不得改变 messages"
    for m in m1:
        assert cb.PROVENANCE_MARKER not in (m.get("content") or "")
    # meta 里有 boundary，但它不是 messages 的一部分
    assert "context_boundary" in meta1
    assert all("context_boundary" not in m for m in m1)


# ---------------- E：负向对照（检查器必须真的会拦） ----------------


def test_NEGATIVE_tampered_component_digest_is_caught():
    messages, meta = _build(V3)
    bd = meta["context_boundary"]
    bd["messages"][0]["components"][0]["digest"] = "0" * 64
    v = cb.verify_boundary(messages, bd)
    assert v["component_digest_matches_slice"] is False
    assert v["boundary_reconstruction_match"] is False


def test_NEGATIVE_dropped_component_breaks_coverage_and_reconstruction():
    messages, meta = _build(V3)
    bd = meta["context_boundary"]
    bd["messages"][1]["components"] = []
    v = cb.verify_boundary(messages, bd)
    assert v["coverage_complete"] is False
    assert v["boundary_reconstruction_match"] is False


def test_NEGATIVE_overlapping_ranges_are_caught():
    messages = [{"role": "user", "content": "ABCDEFGH"}]
    layout = [{"i": 0, "layer": "a", "byte_start": 0, "byte_end": 5},
              {"i": 0, "layer": "b", "byte_start": 3, "byte_end": 8}]
    bd = cb.build_boundary(messages, layout)
    v = cb.verify_boundary(messages, bd)
    assert v["ranges_non_overlapping"] is False
    assert v["boundary_reconstruction_match"] is False


def test_NEGATIVE_out_of_range_component_is_caught():
    messages = [{"role": "user", "content": "ABC"}]
    bd = cb.build_boundary(messages, [{"i": 0, "layer": "a"}])
    bd["messages"][0]["components"][0]["byte_end"] = 999
    v = cb.verify_boundary(messages, bd)
    assert v["ranges_within_message"] is False


# ---------------- ★ 最强 0-byte 硬门：正式 canary 的真实记录 ----------------


@pytest.mark.parametrize("arm,pack_name", [("log-A", "legacy"), ("log-B", "layered-context@3")])
def test_formal_canary_prompts_still_replay_byte_exact(arm, pack_name):
    """加 provenance 之后，正式 canary 记录下来的 prompt 必须**仍能逐字节复现**。

    这是真正的 golden vector：它来自**加 instrument 之前**的真实运行记录，
    所以不可能自我印证。任何 1 字节的 prompt 变化都会让这条测试红。
    """
    import json
    log_dir = os.path.join(HERE, "demo-runs", "formal-canary-20260928", arm)
    if not os.path.isdir(log_dir):
        pytest.skip("正式 canary 记录不在本机")
    task = json.load(open(os.path.join(HERE, "demo-runs", "p1c_task.json"), encoding="utf-8"))
    pack = cm.cp.legacy() if pack_name == "legacy" else V3
    rep = audit.audit(log_dir, pack=pack, task=task, scheme_text="", max_steps=12, policy=None)
    assert rep["replay_fidelity"] == "PASS", rep
    assert rep["evidence_class"] == ["recorded_raw"]
    assert all(r["prefix_hashes_match"] and r["canonical_digest_match"] for r in rep["rows"]), rep


# ---------------- 归因可观测：@3 不再是 unknown ----------------


def test_measure_reports_v3_boundary_from_provenance_not_unknown():
    messages, meta = _build(V3)
    rec = cmx.measure(messages, meta)
    assert rec["boundary_source"].startswith("assembler_declared_provenance@")
    assert rec["declared_stable_prefix_messages"] == 2, rec
    assert isinstance(rec["declared_stable_prefix_tokens"], int)
    kinds = {c["kind"] for c in rec["attribution"]["components"]}
    # @3 的 state / tail 分量现在**可归因**（此前是 unknown）
    assert {"immutable_prefix", "task_context_pack"} <= kinds
    assert kinds & {"state_snapshot", "state_delta"}, kinds
    assert "observation_tail" in kinds


def test_measure_reports_legacy_provenance_too():
    messages, meta = _build(LEGACY)
    rec = cmx.measure(messages, meta)
    assert rec["boundary_source"].startswith("assembler_declared_provenance@")
    assert rec["declared_stable_prefix_messages"] == 2
    assert rec["attribution"]["components"]


def test_old_logs_without_provenance_still_fall_back_to_the_registry_table():
    """无 provenance 的旧日志必须走 fallback，且**不得**被标成 provenance 来源。"""
    messages, meta = _build(V3)
    meta.pop("context_boundary")
    rec = cmx.measure(messages, meta)
    assert rec["boundary_source"].startswith("pack_registry_table")
    assert rec["declared_stable_prefix_messages"] == 2
