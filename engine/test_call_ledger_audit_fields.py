"""model_call 台账的**审计字段**（renderer_id / semantics_fingerprint）—— 2026-09-25 用户裁定落地。

裁定原文要点：*同意增加 renderer_id 和 semantics_fingerprint 到 model_call 台账。这不是优化，是审计闭环。*
约束：**只允许新增字段** —— 不改 key 算法、不改 memo body、不改 legacy 的 key 结构。

本文件钉住三件事：
  ① 黄金向量一字不改（加法没有碰到 key 公式与 pack 身份）；
  ② 新台账记录**真的**带着这两个字段，且值与「进那把 key 的那两个」一致；
  ③ 记不全（缺 sf / 缺 renderer / scheme 1 却带 sf）会被**拒绝写入**，
     旧格式记录则被标为**核不了**（unverifiable），绝不静默通过。
"""

import importlib
import json
import os
import tempfile

import pytest

import canary_readiness as cr
import context_pack as cp
import run_store


LEGACY = cp.legacy()
V2 = cp.make(cp.LAYERED_ID, cp.LAYERED_V2)
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)

MSGS = [{"role": "system", "content": "S"}, {"role": "user", "content": "hello"}]

# ---- 黄金向量（与 test_pack_v3_wiring.py / test_context_pack.py 同源，必须一字不改）----
G_LEGACY_BOOTSTRAP = "9da1da924faa1d395207162a7c9872a0"
G_LEGACY_CRITICS = "f9f48fe2d5c6177d1f87563f12be1317"
G_LEGACY_STEP = "b5dab28ef3751eaab155f56df77e09a8"
G_LEGACY_MSGS = "586377a178b6e118e5bcf959c4930a6f"
G_V2_KEY = "6e4a5d8b027c42fa5ba402475a77a849"
G_V2_SF = "97853907b37a990eed6b28c0f9958a1cb678576ba1b8b41409181b41905cc49c"
G_V3_KEY = "e93ad6129c646701fb946992f3d616e6"
G_V3_SF = "21fbd5ca84bd018dc673b3b90cb0a8d6f05cd57a8cec985d3b872a3175d7ff28"


@pytest.fixture(autouse=True)
def _canonical_registry():
    """REGISTRY 是进程级全局；重载保证每个用例看到规范注册表，与执行顺序无关。"""
    importlib.reload(cp)
    yield


def _store(root, decl, run_id="R1"):
    s = run_store.RunStore(root, run_id=run_id, wf_fingerprint="fp", context_pack=decl)
    s.start()
    return s


# ---------------- ① 加法没有碰到 key 公式 ----------------

def test_golden_key_vectors_are_unchanged_by_the_new_field():
    assert run_store.RunStore.call_key(
        "bootstrap", "gpt-5.5", "gpt-5.5", "openai-gpt",
        [{"role": "system", "content": "S"}, {"role": "user", "content": "hello"}]
    ) == G_LEGACY_BOOTSTRAP
    assert run_store.RunStore.call_key(
        "critics_done", "deepseek-chat", "deepseek-chat", "deepseek",
        [{"role": "user", "content": "x"}]) == G_LEGACY_CRITICS
    assert run_store.RunStore.call_key("step", "a", "m", "f", []) == G_LEGACY_STEP
    assert run_store.RunStore.call_key("step", "a", "m", "f", MSGS) == G_LEGACY_MSGS
    assert run_store.RunStore.call_key("step", "a", "m", "f", MSGS,
                                       context_pack=LEGACY) == G_LEGACY_MSGS


def test_schema_version_is_still_1():
    """改 SCHEMA_VERSION 会让所有旧 manifest 加载失败 —— 加法不得碰它。"""
    assert run_store.SCHEMA_VERSION == 1


def test_v2_and_v3_pinned_vectors_are_unchanged():
    assert run_store.RunStore.call_identity(V2, "m", "f") == (G_V2_SF, None)
    sf, renderer_id = run_store.RunStore.call_identity(V3, "m", "f")
    assert sf == G_V3_SF and renderer_id == cp.RENDERER_V3
    assert run_store.RunStore.call_key("step", "a", "m", "f", MSGS, context_pack=V2,
                                       semantics_fingerprint=G_V2_SF) == G_V2_KEY
    assert run_store.RunStore.call_key("step", "a", "m", "f", MSGS, context_pack=V3,
                                       semantics_fingerprint=sf) == G_V3_KEY


# ---------------- ② 记录里真的有字段，且值与 key 用的那两个一致 ----------------

def test_legacy_record_writes_the_fields_as_explicit_none():
    """legacy 没有 renderer / 没有语义指纹 ⇒ 写 None，**不是省略**（缺席 ≠ 不适用）。"""
    with tempfile.TemporaryDirectory() as t:
        s = _store(t, LEGACY)
        k = run_store.RunStore.call_key("step", "a", "m", "f", MSGS, context_pack=LEGACY)
        rec = s.record_call(k, "step", "a", "m", "f", "out", usage={"prompt_tokens": 1})
        assert "renderer_id" in rec and rec["renderer_id"] is None
        assert "semantics_fingerprint" in rec and rec["semantics_fingerprint"] is None
        assert rec["memo_scheme"] == cp.MEMO_SCHEME_LEGACY == 1
        assert rec["context_pack"] == LEGACY
        assert s.lookup_call(k)["renderer_id"] is None


def test_v3_record_carries_the_same_pair_that_went_into_the_key():
    with tempfile.TemporaryDirectory() as t:
        s = _store(t, V3)
        sf, renderer_id = run_store.RunStore.call_identity(V3, "m", "f")
        k = run_store.RunStore.call_key("step", "a", "m", "f", MSGS, context_pack=V3,
                                        semantics_fingerprint=sf)
        rec = s.record_call(k, "step", "a", "m", "f", "out",
                            semantics_fingerprint=sf, renderer_id=renderer_id)
        assert rec["renderer_id"] == cp.RENDERER_V3 == renderer_id
        assert rec["semantics_fingerprint"] == sf
        assert rec["memo_scheme"] == 2
        assert rec["key"] == k == G_V3_KEY
        assert "renderer_id" in s.lookup_call(k)


def test_call_identity_makes_key_and_ledger_impossible_to_mismatch():
    """算 key 与写台账取同一对值 —— 这是 canary harness 唯一被许可的取法。"""
    sf, renderer_id = run_store.RunStore.call_identity(V3, "deepseek-chat", "deepseek")
    assert sf == cp.prompt_semantics_fingerprint(V3, model="deepseek-chat", family="deepseek",
                                                 renderer=cp.RENDERER_V3)
    assert renderer_id == cp.renderer(V3)
    # legacy：scheme 1 不用语义指纹 ⇒ (None, None)，而不是「随便算一个」
    assert run_store.RunStore.call_identity(LEGACY, "deepseek-chat", "deepseek") == (None, None)


# ---------------- ③ 记不全就拒绝写 ----------------

def test_v3_record_refuses_a_missing_semantics_fingerprint():
    with tempfile.TemporaryDirectory() as t:
        s = _store(t, V3)
        with pytest.raises(run_store.RunStoreError) as e:
            s.record_call("deadbeef" * 4, "step", "a", "m", "f", "out", renderer_id="epoch-segment-v1")
        assert "semantics_fingerprint" in str(e.value)
        assert s.calls() == [], "拒绝必须发生在落盘之前"


def test_v3_record_refuses_a_missing_renderer_id():
    with tempfile.TemporaryDirectory() as t:
        s = _store(t, V3)
        sf, _ = run_store.RunStore.call_identity(V3, "m", "f")
        with pytest.raises(run_store.RunStoreError) as e:
            s.record_call("deadbeef" * 4, "step", "a", "m", "f", "out",
                          semantics_fingerprint=sf)
        assert "renderer_id" in str(e.value)
        assert s.calls() == []


def test_scheme1_record_refuses_a_semantics_fingerprint_that_never_entered_the_key():
    """记一个没参与 key 的指纹，比不记更糟：它看起来像「key 已绑定语义」。"""
    with tempfile.TemporaryDirectory() as t:
        s = _store(t, LEGACY)
        with pytest.raises(run_store.RunStoreError) as e:
            s.record_call("deadbeef" * 4, "step", "a", "m", "f", "out",
                          semantics_fingerprint=G_V2_SF)
        assert "scheme 1" in str(e.value)
        assert s.calls() == []


# ---------------- 旧台账兼容：读得回来、且「缺字段」可识别 ----------------

def _write_old_format(root, run_id, key):
    d = os.path.join(root, run_id, "calls")
    os.makedirs(d, exist_ok=True)
    doc = run_store._with_checksum({
        "schema_version": 1, "run_id": run_id, "key": key, "step_id": "s",
        "agent_id": "a", "model": "m", "family": "f",
        "context_pack": dict(LEGACY), "memo_scheme": 1,
        "request_id": None, "usage": {}, "content": "old", "created_at": 1})
    with open(os.path.join(d, key + ".json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2, sort_keys=True)
    return doc


def test_old_format_records_still_read_and_are_distinguishable_from_none():
    with tempfile.TemporaryDirectory() as t:
        s = _store(t, LEGACY)
        key = "0" * 32
        _write_old_format(t, s.run_id, key)
        rec = s.lookup_call(key)
        assert rec["content"] == "old"
        assert "renderer_id" not in rec and "semantics_fingerprint" not in rec, \
            "旧记录缺席这两个字段 —— 缺席 = 写这段代码之前产生的，可被 R1 标为 unverifiable"
        assert len(s.calls()) == 1


def test_new_records_are_checksum_protected_including_the_new_fields():
    with tempfile.TemporaryDirectory() as t:
        s = _store(t, V3)
        sf, renderer_id = run_store.RunStore.call_identity(V3, "m", "f")
        k = run_store.RunStore.call_key("step", "a", "m", "f", MSGS, context_pack=V3,
                                        semantics_fingerprint=sf)
        s.record_call(k, "step", "a", "m", "f", "out",
                      semantics_fingerprint=sf, renderer_id=renderer_id)
        p = os.path.join(t, s.run_id, "calls", k + ".json")
        assert run_store.read_checked_json(p)["renderer_id"] == cp.RENDERER_V3
        doc = json.load(open(p, encoding="utf-8"))
        doc["renderer_id"] = "tampered"          # 只改值、不重算 checksum
        json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        with pytest.raises(run_store.CorruptCheckpoint):
            run_store.read_checked_json(p)
        assert s.lookup_call(k) is None, "坏 checksum 的记录不得被当成命中"
