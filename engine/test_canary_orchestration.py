"""canary_orchestration 的离线验收（0 次真实模型调用）。

覆盖用户 2026-09-27 裁定的三件事：

  A. freeze bundle 必须报告**实际发送**的生成配置。seed 从未被发送 ⇒ 必须记 not_sent。
     这条由「线上字节」测试机检：它捕获 gateway 真正发出的请求体，并要求
     freeze bundle 声明的 wire_keys 与之逐字相等。改 gateway 而不改本层 ⇒ 测试红。
  B. R2/R3 必须在**生产路径**上产生证据（不只是 checker 自测）。
  C. production-path 负向证明：篡改 freeze / 绕过 policy start-end ⇒ 必须 FAIL / CANARY_INVALID。

执行相接缝用「真 WorkerRuntime + 假模型」，因此走的是同一条装置路径，只是不花钱。
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import canary_orchestration as co    # noqa: E402
import canary_readiness as cr        # noqa: E402
import context_pack as cp            # noqa: E402
import event_log                     # noqa: E402
import gateway                       # noqa: E402
import resource_locks                # noqa: E402
import run_store                     # noqa: E402
import worker_runtime as wr          # noqa: E402
import workspace as ws_mod           # noqa: E402

LEGACY = cp.legacy()
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)
ENTRY = {"model_id": "stub", "agent_id": "stub", "model": "stub-model",
         "family": "stub-family", "provider": "stub-provider",
         "base_url": "https://example.invalid/v1", "api_key": "not-a-real-key"}
TASK = {"task_id": "T-CO", "objective": "o", "deliverables": ["d"], "dependencies": [],
        "required_capabilities": ["coding"], "required_tools": [],
        "evidence": ["python -c pass"], "affected_resources": ["port_util.py"]}


# ---------------- A. 生成配置：只报告实际发送的 ----------------


class _Resp:
    def __init__(self, body):
        self._b = body

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_wire_keys_match_the_bytes_gateway_actually_sends(monkeypatch):
    """★ 机检：freeze bundle 声明的 wire_keys 必须等于 gateway 真正发出的请求体键集。

    这样「freeze 记了 seed 但线上没发」不可能悄悄发生：gateway 一旦新增字段，这条就红。
    """
    captured = {}

    def fake_urlopen(req, timeout=None):
        captured["keys"] = sorted(json.loads(req.data.decode("utf-8")).keys())
        return _Resp(json.dumps({"choices": [{"message": {"content": "x"}}],
                                 "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
                                ).encode("utf-8"))

    monkeypatch.setattr(gateway.request, "urlopen", fake_urlopen)
    res = gateway.call(dict(ENTRY), [{"role": "user", "content": "u"}],
                       temperature=0.2, max_tokens=7, retries=0)
    assert res["ok"], res
    assert captured["keys"] == co.expected_wire_keys(ENTRY.get("model")), (
        "gateway 的线上请求体与 freeze bundle 的 wire_keys 不一致 —— "
        "改了 gateway 就必须同步更新 canary_orchestration.WIRE_KEYS")


def test_seed_declared_but_never_sent_is_recorded_not_sent():
    gen = co.generation_config(ENTRY, 0.2, 3000, declared={"seed": 0})
    assert gen["params"]["seed"]["status"] == co.NOT_SENT
    assert gen["params"]["seed"]["value"] == 0, "声明值要留痕，但状态必须是否定的"
    assert gen["declared_but_not_sent"] == ["seed"]
    assert gen["sent"] == {"model": "stub-model", "temperature": 0.2, "max_tokens": 3000}
    # 不许出现第五种状态，也不许把未发送写成 sent
    assert {v["status"] for v in gen["params"].values()} <= {co.SENT, co.NOT_SENT,
                                                            co.UNSUPPORTED, co.INEFFECTIVE}


def test_cache_usage_normalization_is_fixed_and_lives_in_its_own_test_file():
    """CACHE_USAGE_NORMALIZATION_AUDIT 已于 2026-09-27 修复（见 test_gateway_cache_usage.py）。

    这里只钉住"本层不再依赖旧的 0 兜底语义"：缺失必须是 None。
    """
    env = gateway.normalize({"choices": [{"message": {"content": "c"}}],
                             "usage": {"prompt_tokens": 10, "completion_tokens": 2}},
                            dict(ENTRY), 5)
    assert env["usage"]["cached"] is None, "缺失必须是 unknown，不再是 0"
    env2 = gateway.normalize({"choices": [{"message": {"content": "c"}}],
                              "usage": {"prompt_tokens": 10, "completion_tokens": 2,
                                        "prompt_cache_hit_tokens": 8,
                                        "prompt_cache_miss_tokens": 2}},
                             dict(ENTRY), 5)
    assert env2["usage"]["cached"] == 8, "DeepSeek 根字段必须被映射"


# ---------------- B. freeze bundle 与 R2 ----------------


def _seed_ws(tmp_path, name="ws"):
    ws = tmp_path / name
    seed = tmp_path / "seed"
    (seed / "sandbox").mkdir(parents=True, exist_ok=True)
    (seed / "sandbox" / "port_util.py").write_text("BUG\n", encoding="utf-8")
    os.makedirs(str(ws), exist_ok=True)
    ws_mod.Workspace(str(ws), require_lock=False).seed(str(seed), into=None)
    return str(ws)


def _policy(tmp_path):
    p = tmp_path / "context_policy.json"
    p.write_text('{"max_segment_tokens": 320}\n', encoding="utf-8")
    return str(p)


def _bundle(tmp_path, pack, renderer, ws=None, policy=None):
    return co.freeze_bundle(freeze_id="FREEZE-1", ws_root=ws or _seed_ws(tmp_path),
                            entry=ENTRY, temperature=0.2, max_tokens=3000,
                            policy_path=policy or _policy(tmp_path), arm_pack=pack,
                            arm_renderer=renderer, task_id="T-CO", steps_budget=12)


def test_freeze_bundle_covers_required_fields_and_pair_passes(tmp_path):
    b = _bundle(tmp_path, LEGACY, None, ws=_seed_ws(tmp_path, "a"))
    for f in cr.REQUIRED_FREEZE_FIELDS:
        assert b.get(f) not in (None, ""), "缺必需冻结字段 " + f
    for f in ("freeze_id", "task_id", "steps_budget", "tool_contract_digest", "generation"):
        assert b.get(f) not in (None, ""), "缺 " + f
    assert b["seed"] == "FREEZE-1" and "NOT a provider sampling seed" in b["seed_meaning"]
    assert b["generation"]["params"]["seed"]["status"] == co.NOT_SENT


def test_two_arms_share_freeze_identity_and_differ_only_in_pack_and_renderer(tmp_path):
    ws_a, ws_b = _seed_ws(tmp_path, "a"), _seed_ws(tmp_path, "b")
    pol = _policy(tmp_path)
    a = _bundle(tmp_path, LEGACY, None, ws=ws_a, policy=pol)
    b = _bundle(tmp_path, V3, cp.RENDERER_V3, ws=ws_b, policy=pol)
    # 两臂在不同目录，但 workspace 内容摘要必须相同（摘要只吃相对路径 + 内容）
    assert a["workspace_initial_digest"] == b["workspace_initial_digest"]
    res = co.verify_pair(a, b)
    assert res["verdict"] == co.VERDICT_PASS, res
    assert res["unexpected_field_differences"] == [], res
    assert res["identity_violations"] == []


def test_noise_files_do_not_change_workspace_digest(tmp_path):
    """装置自己的噪音（pytest 的 __pycache__）不得改变「初始」摘要，否则 R2 永远不可达。"""
    ws = _seed_ws(tmp_path)
    d1, n1 = co.workspace_initial_digest(ws)
    noise = os.path.join(ws, "sandbox", "__pycache__")
    os.makedirs(noise, exist_ok=True)
    open(os.path.join(noise, "port_util.cpython-313.pyc"), "wb").write(b"\x00\x01")
    # 注意 worker 的噪音规则是 base.startswith(".tmp-")（**以点开头**）
    open(os.path.join(ws, "sandbox", ".tmp-1"), "w", encoding="utf-8").write("t")
    d2, n2 = co.workspace_initial_digest(ws)
    assert d1 == d2 and n1 == n2


def test_verify_pair_fails_when_policy_digest_differs(tmp_path):
    """负向：篡改 freeze（policy 摘要不同）⇒ 必须 FAIL。"""
    pol_a = _policy(tmp_path)
    pol_b = tmp_path / "other_policy.json"
    pol_b.write_text('{"max_segment_tokens": 999}\n', encoding="utf-8")
    a = _bundle(tmp_path, LEGACY, None, ws=_seed_ws(tmp_path, "a"), policy=pol_a)
    b = _bundle(tmp_path, V3, cp.RENDERER_V3, ws=_seed_ws(tmp_path, "b"), policy=str(pol_b))
    res = co.verify_pair(a, b)
    assert res["verdict"] == co.VERDICT_FAIL
    assert any(d["field"] == "policy_digest" for d in res["freeze"]["violations"])


def test_verify_pair_fails_when_workspace_initial_digest_differs(tmp_path):
    """负向：两臂初始工作区不同 ⇒ 必须 FAIL（这是 R2 的核心含义）。"""
    pol = _policy(tmp_path)
    ws_b = _seed_ws(tmp_path, "b")
    with open(os.path.join(ws_b, "sandbox", "extra.py"), "w", encoding="utf-8") as f:
        f.write("extra\n")
    a = _bundle(tmp_path, LEGACY, None, ws=_seed_ws(tmp_path, "a"), policy=pol)
    b = _bundle(tmp_path, V3, cp.RENDERER_V3, ws=ws_b, policy=pol)
    res = co.verify_pair(a, b)
    assert res["verdict"] == co.VERDICT_FAIL
    assert any(d["field"] == "workspace_initial_digest" for d in res["freeze"]["violations"])


def test_freeze_refuses_to_run_without_policy_file(tmp_path):
    """fail closed：算不出 policy digest 就不许生成 freeze bundle，更不许开跑。"""
    with pytest.raises(co.OrchestrationError):
        co.freeze_bundle(freeze_id="F", ws_root=_seed_ws(tmp_path), entry=ENTRY,
                         temperature=0.2, max_tokens=3000,
                         policy_path=str(tmp_path / "missing.json"), arm_pack=LEGACY,
                         arm_renderer=None, task_id="T", steps_budget=4)
    with pytest.raises(co.OrchestrationError):
        co.freeze_bundle(freeze_id="", ws_root=_seed_ws(tmp_path), entry=ENTRY,
                         temperature=0.2, max_tokens=3000, policy_path=_policy(tmp_path),
                         arm_pack=LEGACY, arm_renderer=None, task_id="T", steps_budget=4)


# ---------------- C. 生产路径：freeze → policy(start) → 执行 → policy(end) → terminal ----------------


def _offline_runner(*, ws_root, log_dir, task, pack, pack_label, entry, steps, out_path):
    """真 WorkerRuntime + 假模型的执行相（与 test_ledger_integration 同一条装置路径）。"""
    db = os.path.join(log_dir, "locks.db")
    locks = resource_locks.ResourceLocks(db, root=ws_root)
    locks.acquire("W", task["affected_resources"])
    ws = ws_mod.Workspace(ws_root, task_id=task["task_id"],
                          declared_resources=task["affected_resources"],
                          locks=locks, owner="W", require_lock=True)
    log = event_log.EventLog(log_dir, stream_id=task["task_id"])
    agent = {"agent_id": "W", "model": entry["model"], "family": entry["family"]}
    journal = wr.open_journal(os.path.join(log_dir, "journal"), task["task_id"], pack)
    script = iter(['{"action": "list_dir", "path": "."}',
                   json.dumps({"action": "submit", "deliverables": ["d"],
                               "changed_resources": [], "evidence_claims": [],
                               "unresolved_issues": []})])

    def chat_fn(_agent, _messages, temperature=0.2):
        try:
            return next(script), {"prompt_tokens": 3, "completion_tokens": 1}
        except StopIteration:
            return "不是 JSON", {"prompt_tokens": 1, "completion_tokens": 1}

    rt = wr.WorkerRuntime(task, "", ws, log, agent, chat_fn, max_steps=steps,
                          log_fn=lambda *a: None, pack=pack,
                          call_hook=wr.make_call_hook(journal, pack))
    out = rt.run()
    run_store.atomic_write_json(out_path, out)
    return 0 if out["ok"] else 1


def _arm(tmp_path, name, pack, pack_label, renderer, policy, runner=_offline_runner):
    task_file = tmp_path / ("task_%s.json" % name)
    task_file.write_text(json.dumps(TASK, ensure_ascii=False), encoding="utf-8")
    seed = tmp_path / "seed"
    (seed / "sandbox").mkdir(parents=True, exist_ok=True)
    (seed / "sandbox" / "port_util.py").write_text("BUG\n", encoding="utf-8")
    log_dir = tmp_path / ("log-%s" % name)
    return co.run_arm(freeze_id="FREEZE-X", ws_root=str(tmp_path / ("ws-%s" % name)),
                      log_dir=str(log_dir), journal_root=str(log_dir / "journal"),
                      task_file=str(task_file), pack=pack, pack_label=pack_label,
                      entry=ENTRY, policy_path=policy, renderer=renderer,
                      steps=2, seed_dir=str(seed), runner=runner), log_dir


def _kinds_in_order(log_dir):
    evs, _ = event_log.EventLog(str(log_dir)).events()
    return [e["kind"] for e in evs]


def test_production_path_writes_freeze_and_policy_into_the_event_chain(tmp_path):
    """R2/R3 的 production_wired：真实 runner 必须产生检查所需证据，且顺序可审计。"""
    policy = _policy(tmp_path)
    res, log_dir = _arm(tmp_path, "a", LEGACY, "legacy", None, policy)
    order = _kinds_in_order(log_dir)
    # 顺序：freeze recorded → policy_digest(start) → 执行 → policy_digest(end) → terminal
    assert order[0] == co.FREEZE_KIND, order
    assert order[1] == "policy_digest", order
    assert order[-1] == co.FINALIZE_KIND, order
    ends = [i for i, k in enumerate(order) if k == "policy_digest"]
    assert len(ends) == 2 and ends[1] < len(order) - 1, order
    # 三维 policy：frozen == start == end
    assert res["policy"]["verdict"] == co.VERDICT_PASS, res["policy"]
    assert res["policy"]["frozen"] == res["policy"]["start"] == res["policy"]["end"]
    # freeze bundle 真的进了事件链
    frozen = co.read_freeze(log_dir)
    assert frozen and frozen["freeze_id"] == "FREEZE-X"
    assert frozen["pack"] == LEGACY
    # 事件链完整
    assert res["event_chain"]["ok"] is True
    # journal 有明确终态，且 step_count 来自事件链
    man = res["finalization"]["manifest"]
    assert man["status"] != "RUNNING", man["status"]
    assert man["finish_extra"]["step_count"] == res["finalization"]["step_count"]["model_call_events"]
    assert man["finish_extra"]["steps_semantics"].startswith("not_applicable")
    assert man["finish_extra"]["step_count_source"] == "event_log:model_call"


def test_production_path_r1_still_holds_on_the_wired_run(tmp_path):
    """接线不得破坏 R1：@3 臂仍须 audit_complete=True。"""
    policy = _policy(tmp_path)
    res, log_dir = _arm(tmp_path, "b", V3, "layered-context@3", cp.RENDERER_V3, policy)
    jd = os.path.join(str(log_dir), "journal", "worker-T-CO")
    r1 = cr.check_pack_identity(jd, expected_pack=V3, expected_renderer=cp.RENDERER_V3)
    assert r1["verdict"] == "PASS" and r1["audit_complete"] is True, r1


def test_two_arms_pass_r2_through_the_production_path(tmp_path):
    policy = _policy(tmp_path)
    a, _ = _arm(tmp_path, "a", LEGACY, "legacy", None, policy)
    b, _ = _arm(tmp_path, "b", V3, "layered-context@3", cp.RENDERER_V3, policy)
    assert a["bundle"]["workspace_initial_digest"] == b["bundle"]["workspace_initial_digest"]
    res = co.verify_pair(a["bundle"], b["bundle"])
    assert res["verdict"] == co.VERDICT_PASS, res


def test_NEGATIVE_policy_changed_midway_is_CANARY_INVALID(tmp_path):
    """★ production-path 负向证明：运行期间 policy 变了 ⇒ 该次 canary INVALID，不重跑掩盖。"""
    policy = _policy(tmp_path)

    def tampering_runner(**kw):
        rc = _offline_runner(**kw)
        with open(policy, "w", encoding="utf-8") as f:
            f.write('{"max_segment_tokens": 1}\n')          # 中途改 policy
        return rc

    res, _ = _arm(tmp_path, "a", LEGACY, "legacy", None, policy, runner=tampering_runner)
    assert res["policy"]["verdict"] == co.CANARY_INVALID, res["policy"]
    assert res["policy"]["frozen"] != res["policy"]["end"]


def test_NEGATIVE_missing_start_digest_is_CANARY_INVALID(tmp_path):
    """负向：绕过 policy(start) 记录 ⇒ 也必须 INVALID（不能靠只有 end 就算过）。"""
    policy = _policy(tmp_path)

    def bypass_runner(**kw):
        rc = _offline_runner(**kw)
        # 把 start 事件从链上"拿掉"的方式不是删文件，而是让检查看不到它：
        # 直接改 start 事件的 digest，模拟"从未正确写入过 start"。
        log_dir = kw["log_dir"]
        d = os.path.join(log_dir, "events")
        for name in sorted(os.listdir(d)):
            if name.endswith("-policy_digest.json"):
                p = os.path.join(d, name)
                body = run_store.read_checked_json(p)
                if body["payload"].get("phase") == "start":
                    body["payload"]["policy_digest"] = None
                    body.pop("checksum", None)
                    run_store.atomic_write_json(p, run_store._with_checksum(body))
        return rc

    res, _ = _arm(tmp_path, "a", LEGACY, "legacy", None, policy, runner=bypass_runner)
    assert res["policy"]["verdict"] == co.CANARY_INVALID, res["policy"]
