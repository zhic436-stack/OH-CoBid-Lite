"""B 修复（规范 replay 数据源）+ I9 Measurement Fidelity 的守卫测试（2026-09-25）。

锁的性质：
  - event schema v2 的日志里，pair_pushed 记的是**当时进入 _push 的原文**；
  - request 走同一条 serialization path（serialize_assistant）必须复现该原文；
  - 由 v2 日志可以**逐字节复现**当时记录的 prompt 哈希（A-G1 的离线版，零 API）；
  - v1 日志**必须被拒绝**精确 replay，历史抢救必须标 inferred。
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import context_manager as cm     # noqa: E402
import context_metrics as cmx     # noqa: E402
import event_log                  # noqa: E402
import worker_runtime as wr       # noqa: E402
import workspace as ws_mod        # noqa: E402

SEED = "DEFAULT_PORT = 8080\n\n\ndef get_port(config):\n    return int(config.get('port') or DEFAULT_PORT)\n"
FIXED = ("DEFAULT_PORT = 8080\n\n\ndef get_port(config):\n    p = config.get('port')\n"
         "    return DEFAULT_PORT if p is None else int(p)\n")
TASK = {"task_id": "T1", "objective": "修好 get_port", "deliverables": ["d"], "evidence": [],
        "affected_resources": ["port_util.py"], "dependencies": [],
        "required_capabilities": ["coding"], "required_tools": ["tools"]}


def _env(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    (root / "port_util.py").write_text(SEED, encoding="utf-8")
    ws = ws_mod.Workspace(str(root), task_id="T1", declared_resources=["port_util.py"],
                          owner="fake", require_lock=False)
    log = event_log.EventLog(str(tmp_path / "log"), stream_id="T1")
    agent = {"agent_id": "fake", "model": "m", "family": "f"}
    return ws, log, agent


def _script(actions):
    it = iter(actions)

    def chat(agent, messages, temperature=0.2):
        try:
            a = next(it)
        except StopIteration:
            a = {"action": "submit", "deliverables": ["d"], "changed_resources": ["port_util.py"],
                 "evidence_claims": [], "unresolved_issues": []}
        txt = a if isinstance(a, str) else json.dumps(a, ensure_ascii=False)
        return txt, {"prompt_tokens": 3, "completion_tokens": 3}
    return chat


def _run(tmp_path, actions, max_steps=4):
    ws, log, agent = _env(tmp_path)
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent, _script(actions),
                          log_fn=lambda *a: None, max_steps=max_steps)
    rt.run()
    return rt, log, str(tmp_path / "log")


def test_event_schema_is_v2():
    assert event_log.SCHEMA_VERSION == 2


def test_recovery_verdict_is_registered_before_the_search():
    """A 的判定顺序必须**先登记**：无解 / 多解 / 唯一解三类，且唯一解也不许冒充精确 replay。"""
    none_v = cmx.classify_recovery([])
    assert none_v["verdict"] == cmx.RECOVERY_NONE and none_v["solutions"] == 0
    assert none_v["evidence_class"] == "historical_recovery"

    one_v = cmx.classify_recovery([{"any": "candidate"}])
    assert one_v["verdict"] == cmx.RECOVERY_UNIQUE and one_v["solutions"] == 1
    assert one_v["evidence_class"] == "historical_recovery"
    assert "不得冒充" in one_v["note"]

    many_v = cmx.classify_recovery([{"a": 1}, {"b": 2}, {"c": 3}])
    assert many_v["verdict"] == cmx.RECOVERY_AMBIGUOUS and many_v["solutions"] == 3
    assert "不能挑一个当历史真相" in many_v["note"]


def test_recovery_expansion_is_forbidden_and_failure_has_a_downgrade():
    """A 失败时**不得**现场扩大候选空间；v1 dry-run 一脉要有明确的降级名。"""
    assert cmx.FORBIDDEN_RECOVERY_EXPANSIONS
    assert any("sha256" in x for x in cmx.FORBIDDEN_RECOVERY_EXPANSIONS)
    assert any("猜 content" in x for x in cmx.FORBIDDEN_RECOVERY_EXPANSIONS)
    assert "fiction" in cmx.RECOVERY_FORBIDDEN_NOTE
    assert cmx.RECOVERY_FAILURE_DOWNGRADE == "historical approximate analysis only"


def test_v2_log_replays_exactly_and_reproduces_recorded_prompt(tmp_path):
    """★ B 的验收：取回原文 + 复现当时记录的 prompt 哈希。"""
    rt, log, log_dir = _run(tmp_path, [
        {"action": "read_file", "path": "port_util.py"},
        {"action": "write_file", "path": "port_util.py", "content": FIXED},
        {"action": "submit", "deliverables": ["d"], "changed_resources": ["port_util.py"],
         "evidence_claims": [], "unresolved_issues": []},
    ])
    pairs, warn = cm.read_recorded_pairs(log_dir)
    assert not warn
    assert len(pairs) == len(rt.pairs) == 2
    for got, want in zip(pairs, rt.pairs):
        assert got["assistant"] == want["assistant"]
        assert got["user"] == want["user"]
        assert got["serialized_matches"] is True
    # ★ 关键：**以记录的原文为准**，而不是"从 request 重新序列化"。
    #
    # 原因（本测试实测发现，值得记住）：事件日志写入用 run_store.atomic_write_json，
    # 它是 sort_keys=True（run_store.py:98）⇒ request 字典**落盘往返后键序被规范化**，
    # 于是"request → 文本"的重序列化**不能**保证复现原文。
    # 所以：serialized_matches 只在**写入时（进程内）**判定才是有效不变式；
    # 落盘之后能保证的是**语义相等**（dict 相等），不是字节相等。
    for p in pairs:
        assert p["serialized_matches"] is True                 # 写入时判定：路径一致
        assert json.loads(p["assistant"]) == p["request"]      # 往返后：语义相等
        # ★ 三层证据不得互相替代：装配层的 assistant 必须来自记录的 raw 原文
        assert p["evidence_class"] == "recorded_raw"
        assert p["assistant_raw"] == p["assistant"]
        assert p["user_raw"] == p["user"]
        assert p["request_role"] == "semantic_evidence_only"
    # 把那个陷阱显式钉住：这条 write_file 的 request 重新序列化后**不等于**原文
    wf = [p for p in pairs if p["kind"] == "write_file"][0]
    assert wr.serialize_assistant(wf["request"]) != wf["assistant"]
    assert json.dumps(wf["request"], ensure_ascii=False) != wf["assistant"]

    recorded = [e["payload"]["prompt_prefix_hashes"] for e in log.derive(["model_call"])]
    task_text = wr.build_brief(TASK, rt.ws.declared, "", 4)
    assert len(recorded) == len(pairs) + 1
    for k in range(len(pairs) + 1):
        _m, meta = cm.build_messages(pack=cm.cp.legacy(), system_text=wr.SYS_WORKER,
                                     task_text=task_text, pairs=pairs[:k], step=k + 1,
                                     max_steps=4, policy=rt.policy)
        assert meta["prefix_hashes"] == recorded[k], "call %d 未能逐字节复现" % (k + 1)


def test_bad_json_pair_is_recorded_verbatim(tmp_path):
    """BAD_JSON 以前只留 raw[:400]，现在记的是**当时进入上下文的那段文本**。"""
    rt, log, log_dir = _run(tmp_path, ["这不是 JSON", "还是不 JSON"], max_steps=2)
    pairs, _ = cm.read_recorded_pairs(log_dir)
    bad = [p for p in pairs if p["kind"] == "BAD_JSON"]
    assert bad, "BAD_JSON 对必须被记录成可重放事件"
    assert bad[0]["assistant"] == "这不是 JSON"
    assert bad[0]["request"] is None
    assert bad[0]["serialized_matches"] is True


def test_submit_rejected_pair_is_recorded(tmp_path):
    """submit_rejected 以前没有可重放事件，现在必须与普通对同等可重放。"""
    ws, log, agent = _env(tmp_path)
    rt = wr.WorkerRuntime(TASK, "", ws, log, agent, _script([]), log_fn=lambda *a: None)
    action = {"action": "submit", "changed_resources": []}
    rt._push(assistant=wr.serialize_assistant(action), request=action,
             user="你的提交被程序打回，原因：[]。", kind="submit_rejected", ok=False)
    evs = log.derive(["pair_pushed"])
    assert len(evs) == 1
    p = evs[0]["payload"]
    assert p["kind"] == "submit_rejected"
    # 事件载荷用 *_raw 命名（字节级事实源）；request 只作结构化语义证据
    assert p["assistant_raw"] == wr.serialize_assistant(action)
    assert "assistant" not in p
    assert p["request"] == action and p["request_role"] == "semantic_evidence_only"
    assert p["serialized_matches"] is True
    pairs, _ = cm.read_recorded_pairs(str(tmp_path / "log"))
    assert len(pairs) == 1 and pairs[0]["kind"] == "submit_rejected"
    assert pairs[0]["user"].startswith("你的提交被程序打回")


def test_v1_log_refuses_exact_replay():
    """I9：v1 日志必须拒绝精确 replay（宁可不出数，也不出错数）。"""
    if not os.path.isdir("demo-runs/a1-log"):
        pytest.skip("没有旧日志样本")
    assert cm.event_schema_versions("demo-runs/a1-log") == [1]
    with pytest.raises(cm.ReplayFidelityError):
        cm.replay_pairs("demo-runs/a1-log")
    with pytest.raises(cm.ReplayFidelityError):
        cm.read_recorded_pairs("demo-runs/a1-log")


def test_historical_recovery_is_explicitly_inferred():
    if not os.path.isdir("demo-runs/a1-log"):
        pytest.skip("没有旧日志样本")
    pairs, warn = cm.historical_recovery_pairs("demo-runs/a1-log")
    assert pairs and not warn
    for p in pairs:
        assert p["reconstruction"] == "inferred"
        assert p["confidence"] == "assistant_text_lossy"
        assert p["request"] is None
