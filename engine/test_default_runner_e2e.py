"""default-runner 零网络 E2E smoke（用户 2026-09-27 裁定 B）。

**为什么必须做**：正式 canary 不该同时成为 `run_arm()` default runner 的第一次端到端执行。
否则一旦失败，我们又会面对"是 L3 出问题，还是实验装置第一次接通就出问题"的混淆。

**怎么做到"只替换真正的 provider/网络边界"**

走的是**完整正式路径**，一处都不替换：

    run_arm()  →  runner is None 分支（default runner resolution）
               →  wr.main(argv)   →  argparse / 凭据解析 / 资源锁 / workspace
               →  WorkerRuntime   →  action 协议 → 真读写 → evidence 真重跑
               →  event_log + calls/ 台账（call_hook）
               →  policy_digest(end) → terminal finalization

只把 `gateway.request.urlopen` 换成确定性的 fake provider；
并且额外装一个 **socket tripwire**（`socket.socket.connect` 直接抛），
让"这一轮真的没有发生任何真实网络连接"成为可机检的事实，而不是一句声明。

★ 不调用真实 API；不发任何 token；不碰 D:\\OH-CoBid-Lite。
"""

import json
import os
import socket
import sys
import urllib.error

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audit_run_evidence as audit   # noqa: E402
import canary_orchestration as co    # noqa: E402
import canary_readiness as cr        # noqa: E402
import context_boundary as cb        # noqa: E402
import context_manager as cm         # noqa: E402
import context_metrics as cmx        # noqa: E402
import context_pack as cp            # noqa: E402
import event_log                     # noqa: E402
import gateway                       # noqa: E402
import run_store                     # noqa: E402
import worker_runtime as wr          # noqa: E402

LEGACY = cp.legacy()
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)

TASK = {"task_id": "T-E2E", "objective": "在受控 workspace 里写一个文件并跑通验收命令",
        "deliverables": ["port_util.py"], "dependencies": [],
        "required_capabilities": ["coding"], "required_tools": [],
        "evidence": ["python -c pass"], "affected_resources": ["port_util.py"]}

# 确定性动作脚本：list_dir → write_file → run_command(证据) → submit
SCRIPT = [
    json.dumps({"action": "list_dir", "path": "."}),
    json.dumps({"action": "write_file", "path": "port_util.py",
                "content": "DEFAULT_PORT = 8080\n"}),
    json.dumps({"action": "run_command", "command": "python -c pass"}),
    json.dumps({"action": "submit", "deliverables": ["port_util.py"],
                "changed_resources": ["port_util.py"], "evidence_claims": [],
                "unresolved_issues": []}),
]


class FakeProvider:
    """确定性的 OpenAI 兼容 provider。只活在 urlopen 这一层。"""

    def __init__(self, script=None, fail_at=None, status=500):
        self.script = list(script if script is not None else SCRIPT)
        self.fail_at = fail_at          # 第 N 次调用（1-based）开始失败
        self.status = status
        self.requests = []              # 捕获真实发出的请求（url + body 键）

    def urlopen(self, req, timeout=None):
        self.requests.append({"url": req.full_url,
                              "keys": sorted(json.loads(req.data.decode("utf-8")).keys()),
                              "body_model": json.loads(req.data.decode("utf-8")).get("model")})
        if self.fail_at is not None and len(self.requests) >= self.fail_at:
            raise urllib.error.HTTPError(req.full_url, self.status, "upstream boom", {},
                                         None)
        content = self.script[min(len(self.requests) - 1, len(self.script) - 1)]

        class _R:
            def read(self_inner):
                return json.dumps({
                    "choices": [{"message": {"content": content}}],
                    "usage": {"prompt_tokens": 11, "completion_tokens": 3,
                              "prompt_cache_hit_tokens": 4,
                              "prompt_cache_miss_tokens": 7},
                }).encode("utf-8")

            def __enter__(self_inner):
                return self_inner

            def __exit__(self_inner, *a):
                return False

        return _R()


def _install(monkeypatch, provider):
    monkeypatch.setattr(gateway.request, "urlopen", provider.urlopen)

    def _no_socket(*a, **kw):                                   # pragma: no cover
        raise AssertionError("SMOKE 期间发生了真实网络连接 —— 这不该发生")

    monkeypatch.setattr(socket.socket, "connect", _no_socket)
    monkeypatch.setattr(socket.socket, "connect_ex", _no_socket)


def _policy(tmp_path):
    p = tmp_path / "context_policy.json"
    p.write_text('{"max_segment_tokens": 320}\n', encoding="utf-8")
    return str(p)


def _arm(tmp_path, name, pack, label, renderer, policy, steps=4):
    task_file = tmp_path / ("task_%s.json" % name)
    task_file.write_text(json.dumps(TASK, ensure_ascii=False), encoding="utf-8")
    seed = tmp_path / ("seed_%s" % name)
    seed.mkdir(parents=True, exist_ok=True)
    log_dir = tmp_path / ("log-%s" % name)
    return co.run_arm(freeze_id="FREEZE-E2E", ws_root=str(tmp_path / ("ws-%s" % name)),
                      log_dir=str(log_dir), journal_root=str(log_dir / "journal"),
                      task_file=str(task_file), pack=pack, pack_label=label,
                      entry={"model": "deepseek-chat", "provider": "deepseek",
                             "family": "deepseek", "base_url": "https://api.deepseek.com/v1"},
                      policy_path=policy, renderer=renderer, steps=steps,
                      # ★ 这些臂**无 seed 输入**；旧实现传一个空目录、被 seed() 静默吞掉
                      #   （D1 根因），新契约 workspace-materialization@1 对此 fail-closed，
                      #   故这里显式表达"无 seed"——workspace 仍为空 ⇒ golden vector 不变。
                      seed_dir=None)               # ★ 不传 runner ⇒ 走 default runner


def _seq_kinds(log_dir, kind):
    evs, _ = event_log.EventLog(str(log_dir)).events()
    return [e["seq"] for e in evs if e["kind"] == kind]


def test_default_runner_zero_network_e2e_smoke(tmp_path, monkeypatch):
    policy = _policy(tmp_path)

    # ★ 每个臂一个独立的 fake provider：共用会让动作脚本游标串台
    #   （实测踩过：B 臂永远取到脚本最后一条，只会 submit，被合同打回）
    prov_a = FakeProvider()
    _install(monkeypatch, prov_a)
    a = _arm(tmp_path, "a", LEGACY, "legacy", None, policy)

    prov_b = FakeProvider()
    _install(monkeypatch, prov_b)
    b = _arm(tmp_path, "b", V3, "layered-context@3", cp.RENDERER_V3, policy)

    # ---- 0. 真的走了 default runner，且真的没有真实网络 ----
    for prov, r in ((prov_a, a), (prov_b, b)):
        assert prov.requests, "default runner 竟然没有发起任何请求 ⇒ 路径没走通"
        assert all(x["url"].endswith("/chat/completions") for x in prov.requests)
        assert all(x["keys"] == co.expected_wire_keys(x.get("body_model")) for x in prov.requests), \
            "线上请求体与 freeze bundle 的 wire_keys 不一致"
        assert r["run_error"] is None, r["run_error"]

    for arm, bundle, r in (("a", a["bundle"], a), ("b", b["bundle"], b)):
        log_dir = r["log_dir"]
        freeze_seq = _seq_kinds(log_dir, co.FREEZE_KIND)
        start_seq = [e["seq"] for e in event_log.EventLog(log_dir).events()[0]
                     if e["kind"] == "policy_digest"
                     and (e["payload"] or {}).get("phase") == "start"]
        end_seq = [e["seq"] for e in event_log.EventLog(log_dir).events()[0]
                   if e["kind"] == "policy_digest"
                   and (e["payload"] or {}).get("phase") == "end"]
        calls_seq = _seq_kinds(log_dir, "model_call")
        fin_seq = _seq_kinds(log_dir, co.FINALIZE_KIND)

        # ---- 1. freeze 在 worker 执行前已落盘 ----
        assert len(freeze_seq) == 1 and freeze_seq[0] == 1, freeze_seq
        # ---- 2. policy(start) 在 worker 前 ----
        assert len(start_seq) == 1 and start_seq[0] < min(calls_seq), (start_seq, calls_seq)
        # ---- 3. model_call / calls 台账正常产生 ----
        assert calls_seq, "没有 model_call 事件"
        jd = os.path.join(log_dir, "journal", "worker-" + TASK["task_id"])
        calls = run_store.RunStore.open(os.path.join(log_dir, "journal"),
                                        "worker-" + TASK["task_id"]).calls()
        assert len(calls) == len(calls_seq), (len(calls), len(calls_seq))
        # ---- 4. policy(end) 在 worker 后，且早于 terminal ----
        assert len(end_seq) == 1 and end_seq[0] > max(calls_seq), (end_seq, calls_seq)
        assert fin_seq and fin_seq[0] > end_seq[0]
        # ---- 5. terminal manifest ----
        man = r["finalization"]["manifest"]
        assert man["status"] != "RUNNING" and man["status"] == r["terminal"], man["status"]
        assert man["status"] == "SUBMITTED", r["terminal"]
        # ---- 6. step_count 的 event-derived 语义 ----
        assert man["finish_extra"]["step_count"] == len(calls_seq)
        assert man["finish_extra"]["step_count_source"] == "event_log:model_call"
        assert man["finish_extra"]["steps_semantics"].startswith("not_applicable")
        # ---- 7. R1/R2/R3 能直接对这次 default-path run 做机械审计 ----
        r1 = cr.check_pack_identity(jd, expected_pack=bundle_pack(bundle),
                                    expected_renderer=bundle["renderer"])
        assert r1["verdict"] == "PASS", r1
        if bundle["renderer"] is None:
            assert r1["applicable"] is False and r1["audit_complete"] is False
        else:
            assert r1["audit_complete"] is True, r1
        assert r["policy"]["verdict"] == co.VERDICT_PASS, r["policy"]
        # ---- 8. event chain 完整 ----
        assert r["event_chain"]["ok"] is True, r["event_chain"]
        # ---- 9. schema-v2 replay 能从该 run 重建 ----
        rep = audit.audit(log_dir, pack=bundle_pack(bundle), task=TASK,
                          scheme_text="", max_steps=4, policy=None)
        assert rep["replay_fidelity"] == "PASS", rep
        assert rep["evidence_class"] == ["recorded_raw"]

    # ---- R2：两臂共享 freeze identity，只允许 pack/renderer 不同 ----
    r2 = co.verify_pair(a["bundle"], b["bundle"])
    assert r2["verdict"] == co.VERDICT_PASS, r2
    assert a["bundle"]["workspace_initial_digest"] == b["bundle"]["workspace_initial_digest"]


def bundle_pack(bundle):
    return bundle["pack"]


def test_default_runner_failure_control_leaves_terminal_not_running(tmp_path, monkeypatch):
    """default-path failure control：执行失败也必须留下**明确终态**，不能是 RUNNING。

    两种失败形态都要覆盖：
      ① worker 层的模型失败 —— 生产路径自己把它变成显式终态 `MODEL_ERROR`（不抛出来）；
      ② runner 层抛异常   —— 接线层必须捕获、仍写 policy(end) 与终态（见下一个测试）。
    审计事件（freeze / policy start）在任何一种下都必须保留。
    """
    provider = FakeProvider(fail_at=2)          # 第 2 次 provider 调用起 5XX
    _install(monkeypatch, provider)
    policy = _policy(tmp_path)

    r = _arm(tmp_path, "fail", LEGACY, "legacy", None, policy)
    log_dir = r["log_dir"]

    # 执行确实失败了
    assert r["ok"] is False
    assert r["worker_rc"] != 0
    assert provider.requests, "至少发生过一次被捕获的 provider 调用"

    kinds = [e["kind"] for e in event_log.EventLog(log_dir).events()[0]]
    # 审计事件必须保留
    assert kinds[0] == co.FREEZE_KIND
    assert "policy_digest" in kinds
    # 收尾必须发生
    assert kinds[-1] == co.FINALIZE_KIND, kinds
    assert r["policy"]["verdict"] == co.VERDICT_PASS, r["policy"]
    # journal 必须是明确终态，不是一个"看起来还在跑"的 RUNNING
    man = r["finalization"]["manifest"]
    assert man["status"] != "RUNNING", man["status"]
    assert man["status"] == "MODEL_ERROR", man["status"]
    assert man["status"] == r["terminal"]
    # 事件链本身仍然完整（失败不等于链断）
    assert r["event_chain"]["ok"] is True, r["event_chain"]


def test_runner_exception_is_captured_and_still_finalized(tmp_path, monkeypatch):
    """runner 层抛异常（装置崩）也必须收尾 —— 这是接线层的 failure semantics。"""
    FakeProvider()                               # 不装 provider：本测试不经过网络边界
    policy = _policy(tmp_path)
    boom = RuntimeError("runner 崩了")

    def exploding_runner(**kw):
        raise boom

    from test_canary_orchestration import TASK as CO_TASK   # noqa: PLC0415
    task_file = tmp_path / "task_x.json"
    task_file.write_text(json.dumps(CO_TASK, ensure_ascii=False), encoding="utf-8")
    log_dir = tmp_path / "log-x"
    r = co.run_arm(freeze_id="FREEZE-EXC", ws_root=str(tmp_path / "ws-x"),
                   log_dir=str(log_dir), journal_root=str(log_dir / "journal"),
                   task_file=str(task_file), pack=LEGACY, pack_label="legacy",
                   entry={"model": "m", "provider": "p", "family": "f"},
                   policy_path=policy, renderer=None, steps=2, runner=exploding_runner)

    assert r["ok"] is False
    assert "runner 崩了" in (r["run_error"] or ""), r["run_error"]
    kinds = [e["kind"] for e in event_log.EventLog(str(log_dir)).events()[0]]
    assert kinds[0] == co.FREEZE_KIND and kinds[-1] == co.FINALIZE_KIND, kinds
    assert r["terminal"] == "ERRORED", r["terminal"]
    assert r["policy"]["verdict"] == co.VERDICT_PASS, r["policy"]
    assert r["event_chain"]["ok"] is True


def test_default_runner_writes_boundary_provenance_and_golden_vectors_hold(tmp_path, monkeypatch):
    """F：default runner 真实产生 live boundary provenance，且**不动** memo/semantics 黄金向量。

    检查：provenance 随 model_call 落盘 / replay 后仍能逐字节核对 boundary /
    @3 得到 state 与 tail 归因 / legacy 也有 provenance / 纯 metadata 不得伪装成语义变化。
    """
    policy = _policy(tmp_path)
    prov_a = FakeProvider()
    _install(monkeypatch, prov_a)
    a = _arm(tmp_path, "pa", LEGACY, "legacy", None, policy)
    prov_b = FakeProvider()
    _install(monkeypatch, prov_b)
    b = _arm(tmp_path, "pb", V3, "layered-context@3", cp.RENDERER_V3, policy)

    declared = [{"rel": d, "is_dir": False} for d in TASK["affected_resources"]]
    task_text = wr.build_brief(TASK, declared, "", 4)

    for r, pack, label in ((a, LEGACY, "legacy"), (b, V3, "v3")):
        evs = [e for e in event_log.EventLog(r["log_dir"]).events()[0]
               if e["kind"] == "model_call"]
        assert evs, label
        pairs, _ = cm.read_recorded_pairs(r["log_dir"])
        for k, e in enumerate(evs):
            bd = (e["payload"] or {}).get("context_boundary")
            assert bd and bd["schema"] == cb.CONTEXT_BOUNDARY_SCHEMA, (label, k)
            msgs, meta = cm.build_messages(pack=pack, system_text=wr.SYS_WORKER,
                                           task_text=task_text, pairs=pairs[:k],
                                           step=k + 1, max_steps=4, policy=None)
            # ① 记录的 provenance 与 replay 出来的 messages 必须逐字节相符
            v = cb.verify_boundary(msgs, bd)
            assert v["boundary_reconstruction_match"] is True, (label, k, v)
            assert v["unattributed_bytes"] == 0, (label, k, v)
            # ② 落的哈希与记录一致 ⇒ instrumentation 没有改动 prompt
            assert meta["prefix_hashes"] == e["payload"]["prompt_prefix_hashes"], (label, k)
            # ③ 边界可观测（@3 不再是 unknown）
            rec = cmx.measure(msgs, meta)
            assert rec["boundary_source"].startswith("assembler_declared_provenance@"), (label, k)
            assert rec["declared_stable_prefix_messages"] == 2, (label, k, rec)

    # ④ @3 拿到 state/tail 归因
    evs_b = [e for e in event_log.EventLog(b["log_dir"]).events()[0]
             if e["kind"] == "model_call"]
    bd_b = evs_b[-1]["payload"]["context_boundary"]
    kinds_b = set()
    for m in bd_b["messages"]:
        kinds_b |= set(m["component_kinds"])
    assert {"immutable_prefix", "task_context_pack"} <= kinds_b, kinds_b
    assert kinds_b & {"state_snapshot", "state_delta"}, kinds_b

    # ⑤ 纯 observation metadata 不得伪装成语义变化：memo key / sf 逐字节不变
    msgs = [{"role": "system", "content": "S"}, {"role": "user", "content": "u"}]
    assert run_store.RunStore.call_key("s1", "a1", "deepseek-chat", "deepseek", msgs,
                                       context_pack=LEGACY) == "c6b5e18f0798e35cecbe60761478ecd5"
    sf, rid = run_store.RunStore.call_identity(V3, "deepseek-chat", "deepseek")
    assert sf == "b70142cd3ef61c97715dce70abe0ce83023819aca17b06807e346fd0ae580587"
    assert rid == cp.RENDERER_V3
    assert run_store.RunStore.call_key("s1", "a1", "deepseek-chat", "deepseek", msgs,
                                       context_pack=V3,
                                       semantics_fingerprint=sf) == "a27fab7a157e97490e4ba25ff7cb17a1"
    # 真实 run 里的 sf 也必须等于该值（没有被 metadata 影响）
    jd_b = os.path.join(b["log_dir"], "journal", "worker-" + TASK["task_id"])
    assert run_store.RunStore.open(os.path.join(b["log_dir"], "journal"),
                                   "worker-" + TASK["task_id"]).calls()[0]["semantics_fingerprint"] == sf
