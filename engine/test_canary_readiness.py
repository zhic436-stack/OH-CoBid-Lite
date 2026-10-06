"""canary readiness 三项的守护测试（含反向对照）+ 解释门。"""

import json
import os

import canary_readiness as cr
import context_pack as cp
import event_log
import run_store
import verify_canary_readiness as vcr


def _v3_run(root):
    return vcr._fake_v3_run(root)


def _freeze(**kw):
    base = {"workspace_initial_digest": "ws", "seed": 1, "model": "deepseek-chat",
            "temperature": 0.0, "policy_digest": "pd",
            "tool_availability": ["list_dir", "read_file", "write_file", "run_command"]}
    base.update(kw)
    return base


# ---------------- R1 ----------------

def test_r1_passes_and_is_audit_complete_on_a_genuine_v3_run(tmp_path):
    run_dir = _v3_run(str(tmp_path))
    r = cr.check_pack_identity(run_dir)
    assert r["verdict"] == "PASS", r["hard_failures"]
    assert r["applicable"] is True
    assert r["unverifiable_fields"] == [], r["findings"]
    assert r["audit_complete"] is True
    assert r["records"] == 1
    # 注册表能"现在"重推 ≠ "当时"口径：manifest 只有 pack 声明，硬证据在台账里
    assert any("重推" in f for f in r["findings"])


def test_r1_ledger_really_records_the_renderer_and_the_semantics_fingerprint(tmp_path):
    """R1 名副其实的前提：台账里**真的有**这两个字段，且值就是对的那两个。"""
    run_dir = _v3_run(str(tmp_path))
    rec = json.load(open(os.path.join(run_dir, "calls",
                                      os.listdir(os.path.join(run_dir, "calls"))[0]),
                         encoding="utf-8"))
    sf, renderer_id = run_store.RunStore.call_identity(cr.V3, "deepseek-chat", "deepseek")
    assert rec["renderer_id"] == cp.RENDERER_V3 == renderer_id
    assert rec["semantics_fingerprint"] == sf
    assert rec["memo_scheme"] == 2
    assert rec["key"] == run_store.RunStore.call_key(
        "step", "worker", "deepseek-chat", "deepseek", [{"role": "user", "content": "x"}],
        context_pack=cr.V3, semantics_fingerprint=sf)


def test_r1_catches_ledger_renderer_tampered_even_with_valid_checksum(tmp_path):
    """checksum 自洽 ≠ 内容正确：改值后重算 checksum，检查器仍必须 FAIL。"""
    run_dir = _v3_run(str(tmp_path))
    p = os.path.join(run_dir, "calls", os.listdir(os.path.join(run_dir, "calls"))[0])
    doc = json.load(open(p, encoding="utf-8"))
    doc["renderer_id"] = "some-other-renderer"
    doc["checksum"] = run_store._digest({k: v for k, v in doc.items() if k != "checksum"})
    json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    r = cr.check_pack_identity(run_dir)
    assert r["verdict"] == "FAIL"
    assert any(c["field"] == "renderer_id" for c in r["hard_failures"])


def test_r1_missing_field_is_unverifiable_and_never_counts_as_pass(tmp_path):
    """旧格式台账（字段写入之前产生的记录）：核不了就是核不了，不许当 PASS。"""
    run_dir = _v3_run(str(tmp_path))
    p = os.path.join(run_dir, "calls", os.listdir(os.path.join(run_dir, "calls"))[0])
    doc = json.load(open(p, encoding="utf-8"))
    doc.pop("renderer_id")
    doc.pop("semantics_fingerprint")
    doc["checksum"] = run_store._digest({k: v for k, v in doc.items() if k != "checksum"})
    json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    r = cr.check_pack_identity(run_dir)
    assert r["unverifiable_fields"] == ["renderer_id", "semantics_fingerprint"]
    assert r["audit_complete"] is False
    assert any("核不了" in f for f in r["findings"])


def test_r1_is_not_applicable_on_a_scheme1_pack(tmp_path):
    """legacy 走 scheme 1（key 不含语义指纹）⇒ R1 的 sf/renderer 两栏对它**不适用**。"""
    root = str(tmp_path)
    store = run_store.RunStore(root, run_id="CANARY-LEGACY", wf_fingerprint="fp-canary",
                               context_pack=cr.LEGACY)
    store.start(meta={"arm": "legacy"})
    key = run_store.RunStore.call_key("step", "worker", "deepseek-chat", "deepseek",
                                      [{"role": "user", "content": "x"}], context_pack=cr.LEGACY)
    store.record_call(key, "step", "worker", "deepseek-chat", "deepseek", "{}")
    run_dir = os.path.join(root, "CANARY-LEGACY")
    rec = store.calls()[0]
    assert rec["renderer_id"] is None and rec["semantics_fingerprint"] is None
    assert "renderer_id" in rec and "semantics_fingerprint" in rec, "必须显式记录为 None，不是省略"
    r = cr.check_pack_identity(run_dir, expected_pack=cr.LEGACY, expected_renderer=None)
    assert r["verdict"] == "PASS", r["hard_failures"]
    assert r["applicable"] is False and r["audit_complete"] is False


def test_r1_catches_pack_label_mismatch(tmp_path):
    """最危险的一类：manifest 写 @3、实际装配 @2（用户点名的风险）。"""
    run_dir = _v3_run(str(tmp_path))
    mp = os.path.join(run_dir, "manifest.json")
    doc = json.load(open(mp, encoding="utf-8"))
    doc["context_pack"] = {"id": cp.LAYERED_ID, "version": cp.LAYERED_V2}
    doc["checksum"] = run_store._digest({k: v for k, v in doc.items() if k != "checksum"})
    json.dump(doc, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    r = cr.check_pack_identity(run_dir)
    assert r["verdict"] == "FAIL"
    assert any(c["field"] == "pack_id" for c in r["hard_failures"])


def test_r1_checks_memo_scheme_and_key_shape(tmp_path):
    run_dir = _v3_run(str(tmp_path))
    r = cr.check_pack_identity(run_dir)
    fields = {(c["where"], c["field"]) for c in r["hard_failures"]}
    assert not fields
    # 四个字段都真的被查了（pack_id / memo_scheme / renderer_id(registry) / key 形状）
    seen = {c["field"] for c in r["hard_failures"]}
    assert seen == set()


# ---------------- R2 ----------------

def test_r2_passes_when_only_pack_and_renderer_differ():
    a = _freeze(pack="legacy-full-history@1", renderer=None)
    b = _freeze(pack="layered-context@3", renderer=cp.RENDERER_V3)
    assert cr.check_freeze(a, b)["verdict"] == "PASS"


def test_r2_allows_different_action_sequences():
    """用户口径：**不要求动作序列相同**（行为变化正是实验对象），只冻结任务环境。"""
    a = _freeze(actions=["list_dir", "write_file", "submit"])
    b = _freeze(actions=["list_dir", "read_file", "write_file", "run_command", "submit"])
    assert cr.check_freeze(a, b)["verdict"] == "PASS"


def test_r2_catches_environment_drift():
    a = _freeze()
    for field, val in (("seed", 2), ("temperature", 0.7), ("policy_digest", "other"),
                       ("model", "gpt-5.5"), ("workspace_initial_digest", "ws2"),
                       ("tool_availability", ["list_dir"])):
        b = _freeze(**{field: val})
        r = cr.check_freeze(a, b)
        assert r["verdict"] == "FAIL", field
        assert any(v["field"] == field for v in r["violations"])


def test_r2_requires_all_freeze_fields():
    a = _freeze()
    b = _freeze()
    b.pop("temperature")
    r = cr.check_freeze(a, b)
    assert r["verdict"] == "FAIL" and any("temperature" in m for m in r["missing"])


# ---------------- R3 ----------------

def test_r3_policy_digest_round_trip(tmp_path):
    log_dir = str(tmp_path / "log")
    pol = tmp_path / "context_policy.json"
    pol.write_text('{"state_segment": {"segment_token_budget": 320}}', encoding="utf-8")
    cr.record_policy_digest(log_dir, "start", str(pol))
    cr.record_policy_digest(log_dir, "end", str(pol))
    assert cr.check_policy_digests(log_dir)["verdict"] == "PASS"


def test_r3_catches_midway_policy_change(tmp_path):
    log_dir = str(tmp_path / "log")
    pol = tmp_path / "a.json"
    pol.write_text('{"x": 1}', encoding="utf-8")
    pol2 = tmp_path / "b.json"
    pol2.write_text('{"x": 2}', encoding="utf-8")
    cr.record_policy_digest(log_dir, "start", str(pol))
    cr.record_policy_digest(log_dir, "end", str(pol2))
    assert cr.check_policy_digests(log_dir)["verdict"] == "FAIL"


def test_event_log_second_instance_does_not_overwrite_first_event(tmp_path):
    """★ 修 event_log.head 无 checksum 的静默缺陷：新实例必须接着 seq 追加，不得覆盖 0001。

    R3 要求 start/end 由**不同进程/实例**写进同一份事件日志；若 head 读不回来，
    第二个实例会从 seq=1 重开并覆盖第一个事件 —— 审计链当场断，且完全静默。
    """
    log_dir = str(tmp_path / "log")
    el1 = event_log.EventLog(log_dir)
    el1.append("first", {"n": 1})
    el2 = event_log.EventLog(log_dir)          # 新实例
    el2.append("second", {"n": 2})
    files = sorted(f for f in os.listdir(os.path.join(log_dir, "events")) if f.endswith(".json"))
    assert files == ["0001-first.json", "0002-second.json"], files
    evs, corrupt = event_log.EventLog(log_dir).events()
    assert [e["kind"] for e in evs] == ["first", "second"] and corrupt == []


# ---------------- 解释门 ----------------

def test_interpret_splits_overhead_and_behavior_and_keeps_unknown():
    rep = cr.interpret(stable_tokens=100, tail_tokens=20, observation_tokens=5, calls=None)
    assert set(rep["context_overhead"]) == {"stable_context_cost", "dynamic_tail_cost",
                                            "observation_cost"}
    assert set(rep["behavior"]) == {"calls", "recon", "progress", "evidence"}
    assert rep["behavior"]["calls"] == "unknown"
    assert "行为漂移" in rep["rule"]
