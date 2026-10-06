"""test_context_pack.py —— 0-2 Context Pack 版本语义验收测试

预登记判据（用户 2026-09-24 裁定 Q1-Q4 + 补充规则）：
  1. pack 进入 workflow_fingerprint；不传 pack 时与 0-2 之前逐字节一致
  2. pack 决定 memo key 方案（legacy ⇒ scheme 1），旧 key 仍然算得出来
  3. 老 run 固定使用自己记录的 pack
  4. 找不到 pack 实现 ⇒ PACK_VERSION_UNAVAILABLE，**禁止 fallback**；且不被 allow_fingerprint_change 放行
  5. 同 messages、不同 pack **绝不命中**
  6. 同 pack + 同 messages，P0 原有 replay 行为不变（黄金向量）
  7. 0-2 不改变 prompt 内容（legacy 是恒等；本模块没有消息变换 API）
  8. 旧 checkpoint / ledger 可向后兼容读取（缺字段 = historical legacy）
  9. 不做自动 migration（没有回写旧 checkpoint 的路径）
 10. 现有 P0 恢复 / checksum / atomic / 台账测试继续通过（由全量回归保证）

补充规则（用户明令）：**missing ≠ current default；missing = historical legacy**，只读解释、不回写。
"""

import json
import os
import tempfile

import context_pack as cp
import run_store


LEGACY = cp.legacy()

# ---- 0-2 之前实测得到的黄金向量：legacy 下必须一字不改 ----
GOLDEN = [
    (("bootstrap", "gpt-5.5", "gpt-5.5", "openai-gpt",
      [{"role": "system", "content": "S"}, {"role": "user", "content": "hello"}]),
     "9da1da924faa1d395207162a7c9872a0"),
    (("critics_done", "deepseek-chat", "deepseek-chat", "deepseek",
      [{"role": "user", "content": "x"}]),
     "f9f48fe2d5c6177d1f87563f12be1317"),
    (("step", "a", "m", "f", []), "b5dab28ef3751eaab155f56df77e09a8"),
]


def _fake_v2():
    """临时注册一个 scheme 2 的 pack（只用于测试，不代表 0-2 定义了它的内容）。"""
    key = ("layered-context", 2)
    cp.REGISTRY[key] = {"id": "layered-context", "version": 2,
                        "memo_scheme": cp.MEMO_SCHEME_SEMANTIC,
                        "semantics_scheme": cp.SEMANTICS_SCHEME_1,
                        "description": "测试用：只在测试里注册"}
    return {"id": "layered-context", "version": 2}


def _drop_v2(decl):
    cp.REGISTRY.pop((decl["id"], decl["version"]), None)


def _new_run(tmp, pack=None, run_id="R1", wf="fp"):
    s = run_store.RunStore(tmp, run_id=run_id, wf_fingerprint=wf, context_pack=pack)
    s.start(meta={})
    return s


# ---------- 1. 指纹 ----------

def test_01_workflow_fingerprint_unchanged_without_pack():
    """不传 pack 时，喂给 sha256 的字节流必须与 0-2 之前完全一致。"""
    import hashlib
    paths = [os.path.join(os.path.dirname(os.path.abspath(run_store.__file__)), "run_store.py")]
    def legacy_formula(module_paths, schema_version):
        h = hashlib.sha256()
        h.update(("schema=" + str(schema_version) + ";").encode("utf-8"))
        for p in sorted(os.path.abspath(x) for x in module_paths):
            h.update(os.path.basename(p).encode("utf-8"))
            with open(p, "rb") as f:
                h.update(hashlib.sha256(f.read()).digest())
        return h.hexdigest()
    assert run_store.workflow_fingerprint(paths) == legacy_formula(paths, run_store.SCHEMA_VERSION)
    assert run_store.workflow_fingerprint(paths, context_pack=None) == legacy_formula(
        paths, run_store.SCHEMA_VERSION)


def test_01b_pack_enters_workflow_fingerprint():
    paths = [os.path.join(os.path.dirname(os.path.abspath(run_store.__file__)), "run_store.py")]
    a = run_store.workflow_fingerprint(paths)
    b = run_store.workflow_fingerprint(paths, context_pack=LEGACY)
    assert a != b, "pack 版本必须进入 resume 指纹"


def test_01c_context_pack_module_is_fingerprinted():
    """否则改 pack 实现不会让指纹失效 —— 静默漏洞。"""
    import vdc_resumable
    assert "context_pack.py" in vdc_resumable.MODULES


# ---------- 2 / 6. memo key：方案由 pack 决定 + 黄金向量 ----------

def test_02_golden_vectors_unchanged():
    for args, expect in GOLDEN:
        step, agent, model, family, msgs = args
        assert run_store.RunStore.call_key(*args) == expect, "不传 pack 的旧调用形式必须不变"
        assert run_store.RunStore.call_key(*args, context_pack=LEGACY) == expect, \
            "legacy pack 必须走 scheme 1，与 0-2 之前逐字节相同"


def test_02b_legacy_is_always_scheme_1():
    assert cp.memo_scheme(LEGACY) == cp.MEMO_SCHEME_LEGACY == 1
    v2 = _fake_v2()
    try:
        assert cp.memo_scheme(v2) == 2
        msgs = [{"role": "user", "content": "X"}]
        k1 = run_store.RunStore.call_key("s", "a", "m", "f", msgs, context_pack=LEGACY)
        sf = cp.prompt_semantics_fingerprint(v2, model="m", family="f")
        k2 = run_store.RunStore.call_key("s", "a", "m", "f", msgs, context_pack=v2,
                                         semantics_fingerprint=sf)
        assert k1 != k2
    finally:
        _drop_v2(v2)


def test_02c_scheme2_without_semantics_fingerprint_is_refused():
    v2 = _fake_v2()
    try:
        try:
            run_store.RunStore.call_key("s", "a", "m", "f", [], context_pack=v2)
            assert False, "scheme 2 缺少语义指纹时必须拒绝"
        except run_store.RunStoreError:
            pass
    finally:
        _drop_v2(v2)


# ---------- 5. 不同 pack 绝不命中 ----------

def test_05_different_pack_never_hits_memo():
    with tempfile.TemporaryDirectory() as t:
        s = _new_run(t, pack=None)
        msgs = [{"role": "user", "content": "X"}]
        k1 = run_store.RunStore.call_key("s", "a", "m", "f", msgs, context_pack=LEGACY)
        s.record_call(k1, "s", "a", "m", "f", "REPLY-1", usage={"prompt_tokens": 1})
        assert s.lookup_call(k1)["content"] == "REPLY-1"

        v2 = _fake_v2()
        try:
            sf = cp.prompt_semantics_fingerprint(v2, model="m", family="f")
            k2 = run_store.RunStore.call_key("s", "a", "m", "f", msgs, context_pack=v2,
                                             semantics_fingerprint=sf)
            assert s.lookup_call(k2) is None, "换 pack 之后绝不允许命中旧 memo"
        finally:
            _drop_v2(v2)


# ---------- 3 / 5 / 8 / 9. 老 run 兼容 ----------

def test_03_old_run_without_pack_field_reads_as_historical_legacy():
    with tempfile.TemporaryDirectory() as t:
        s = _new_run(t, pack=None)
        p = os.path.join(t, "R1", "manifest.json")
        doc = json.load(open(p, encoding="utf-8"))
        doc.pop("context_pack", None)          # 模拟 0-2 之前的 manifest
        doc["checksum"] = run_store._digest({k: v for k, v in doc.items() if k != "checksum"})
        json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False)

        s2 = run_store.RunStore.open(t, "R1", wf_fingerprint="fp")
        assert s2.context_pack == LEGACY
        assert s2.context_pack_inferred is True
        assert cp.memo_scheme(s2.context_pack) == 1


def test_08_missing_is_not_current_default():
    """补一条：即使注册了更新的 pack，缺字段仍必须解释为 historical legacy。"""
    v2 = _fake_v2()
    try:
        decl, inferred = cp.normalize_decl({})
        assert inferred is True
        assert decl == LEGACY, "missing 必须等于 historical legacy，不能等于当前默认 pack"
        decl2, inferred2 = cp.normalize_decl({"context_pack": v2})
        assert inferred2 is False and decl2 == v2
    finally:
        _drop_v2(v2)


def test_09_reading_old_records_never_writes_back():
    with tempfile.TemporaryDirectory() as t:
        s = _new_run(t, pack=None)
        p = os.path.join(t, "R1", "manifest.json")
        doc = json.load(open(p, encoding="utf-8"))
        doc.pop("context_pack", None)
        doc["checksum"] = run_store._digest({k: v for k, v in doc.items() if k != "checksum"})
        json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        before = open(p, encoding="utf-8").read()

        run_store.RunStore.open(t, "R1", wf_fingerprint="fp")
        assert open(p, encoding="utf-8").read() == before, "读取层不得回写旧 checkpoint"


# ---------- 4. pack 门比指纹门更硬 ----------

def test_04_missing_pack_implementation_is_unavailable():
    with tempfile.TemporaryDirectory() as t:
        s = _new_run(t, pack=None)
        p = os.path.join(t, "R1", "manifest.json")
        doc = json.load(open(p, encoding="utf-8"))
        doc["context_pack"] = {"id": "layered-context", "version": 2}   # 未注册
        doc["checksum"] = run_store._digest({k: v for k, v in doc.items() if k != "checksum"})
        json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False)

        try:
            run_store.RunStore.open(t, "R1", wf_fingerprint="fp",
                                    allow_fingerprint_change=True)
            assert False, "找不到 pack 实现必须拒绝"
        except cp.PackVersionUnavailable as e:
            assert "layered-context@2" in str(e)
            assert "拒绝 fallback" in str(e)


def test_04b_pack_gate_is_not_bypassed_by_allow_fingerprint_change():
    """代码差异可以由用户显式承担风险放行；pack 语义缺失不能放行。"""
    with tempfile.TemporaryDirectory() as t:
        _new_run(t, pack=None)
        p = os.path.join(t, "R1", "manifest.json")
        doc = json.load(open(p, encoding="utf-8"))
        doc["context_pack"] = {"id": "ghost-pack", "version": 9}
        doc["checksum"] = run_store._digest({k: v for k, v in doc.items() if k != "checksum"})
        json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        try:
            run_store.RunStore.open(t, "R1", wf_fingerprint="totally-different",
                                    allow_fingerprint_change=True)
            assert False
        except cp.PackVersionUnavailable:
            pass


def test_04c_bad_declaration_shape_is_corrupt():
    for bad in ({"context_pack": "nope"}, {"context_pack": {"id": "", "version": 1}},
                {"context_pack": {"id": "x", "version": 0}},
                {"context_pack": {"id": "x", "version": "1"}}):
        try:
            cp.normalize_decl(bad)
            assert False, "形状不对必须抛 PackDeclarationCorrupt：" + repr(bad)
        except cp.PackDeclarationCorrupt:
            pass


# ---------- 7. 0-2 不许偷偷变成 Context Manager ----------

def test_07_no_message_transformation_api():
    for forbidden in ("apply_pack", "apply", "transform_messages", "build_messages",
                      "LAYERS", "seven_layers"):
        assert not hasattr(cp, forbidden), "0-2 不得提供任何消息变换 API：" + forbidden


def test_07b_legacy_pack_has_no_semantics_fingerprint():
    assert cp.prompt_semantics_fingerprint(LEGACY, model="m", family="f") is None


# ---------- 10. 旧 run 在新代码下默认被指纹门拒绝（预期行为，不是 bug）----------

def test_10_old_run_is_refused_by_fingerprint_gate_by_default():
    with tempfile.TemporaryDirectory() as t:
        _new_run(t, pack=None, wf="old-fingerprint")
        try:
            run_store.RunStore.open(t, "R1", wf_fingerprint="new-fingerprint")
            assert False, "指纹不一致必须抛错"
        except run_store.WorkflowFingerprintMismatch:
            pass
        s = run_store.RunStore.open(t, "R1", wf_fingerprint="new-fingerprint",
                                    allow_fingerprint_change=True)
        assert s.context_pack == LEGACY, "显式放行后仍必须用 run 自己的 pack"


def test_10b_calls_and_steps_carry_pack_and_memo_scheme():
    with tempfile.TemporaryDirectory() as t:
        s = _new_run(t, pack=None)
        s.commit_step("s1", {}, {"k": 1})
        msgs = [{"role": "user", "content": "X"}]
        k = run_store.RunStore.call_key("s1", "a", "m", "f", msgs, context_pack=LEGACY)
        s.record_call(k, "s1", "a", "m", "f", "out", usage={"prompt_tokens": 3})
        step = s.valid_steps()[0]
        call = s.calls()[0]
        assert step["context_pack"] == LEGACY
        assert call["context_pack"] == LEGACY
        assert call["memo_scheme"] == 1
        assert json.load(open(os.path.join(t, "R1", "manifest.json"),
                              encoding="utf-8"))["context_pack"] == LEGACY
