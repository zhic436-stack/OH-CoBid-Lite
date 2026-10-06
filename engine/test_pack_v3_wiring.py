"""layered-context@3 接线验收（P0-P4 + G1-G4 golden vectors）。

范围：**只验证版本语义层**（pack identity / memo semantics / fingerprint 边界 / golden vector 防护）。
本文件不做任何行为优化、不调阈值、不调用模型、不碰 worker_runtime。

黄金向量全部是**钉住值**：一旦对不上就说明有人动了 key 公式或 pack 身份 —— 这正是要拦的静默错误。
"""

import importlib
import json
import os
import shutil

import pytest

import context_pack as cp
import run_store
import vdc_resumable


LEGACY = cp.legacy()
V2 = cp.make(cp.LAYERED_ID, cp.LAYERED_V2)
V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)

MSGS = [{"role": "system", "content": "S"}, {"role": "user", "content": "hello"}]

# ---- 黄金向量（2026-09-25 实测钉住）----
G_LEGACY_STEP = "586377a178b6e118e5bcf959c4930a6f"   # ("step","a","m","f",MSGS) 无 pack
G_V2_KEY = "6e4a5d8b027c42fa5ba402475a77a849"
# ★ @3 的两个值在裁定 A（renderer 进入 memo 语义）落地时**按规则变更过一次**：
#   renderer 身份现在进 body ⇒ @3 的指纹与 key 必然变。@3 尚无任何真实运行，无重付风险。
#   @2 / legacy 的值**一字不改**（历史协议）。
G_V3_KEY = "e93ad6129c646701fb946992f3d616e6"
G_V3_SF = "21fbd5ca84bd018dc673b3b90cb0a8d6f05cd57a8cec985d3b872a3175d7ff28"
G_V2_SF = "97853907b37a990eed6b28c0f9958a1cb678576ba1b8b41409181b41905cc49c"
G_V3_RENDERER = "epoch-segment-v1"

ROOT = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture(autouse=True)
def _canonical_registry():
    """REGISTRY 是进程级全局；重载本模块保证每个用例看到**规范注册表**，与执行顺序无关。"""
    importlib.reload(cp)
    yield


def _sf(decl, **kw):
    if cp.renderer_required(decl):
        kw.setdefault("renderer", cp.renderer(decl))
    return cp.prompt_semantics_fingerprint(decl, **kw)


def _k(decl, msgs=MSGS, sf=None):
    return run_store.RunStore.call_key("step", "a", "m", "f", msgs,
                                       context_pack=decl, semantics_fingerprint=sf)


# ---------------- P0 注册完整性 ----------------

def test_p0_three_packs_coexist_and_are_unique():
    comps = cp.registry_components()
    assert comps == ["layered-context@2", "layered-context@3", "legacy-full-history@1"], comps
    keys = list(cp.REGISTRY)
    assert len(keys) == len(set(keys)), "pack (id, version) 必须唯一"
    for decl in (LEGACY, V2, V3):
        impl = cp.resolve(decl)
        for field in ("id", "version", "memo_scheme", "semantics_scheme", "status", "description"):
            assert field in impl, (cp.component(decl), field)
        assert cp.status(decl) in (cp.STATUS_REFERENCE, cp.STATUS_FAILED_BASELINE,
                                   cp.STATUS_CANDIDATE)


def test_p0_status_and_no_auto_promotion():
    assert cp.status(LEGACY) == cp.STATUS_REFERENCE
    assert cp.status(V2) == cp.STATUS_FAILED_BASELINE, "@2 永久失败基线，不得被改写"
    assert cp.status(V3) == cp.STATUS_CANDIDATE
    # 默认入口只有一个，且仍然是 legacy —— 新增 @3 不改变任何默认解释
    assert cp.legacy() == LEGACY
    assert cp.is_default_eligible(LEGACY) is True
    assert cp.is_default_eligible(V2) is False
    assert cp.is_default_eligible(V3) is False, "候选 pack 未过 canary 硬门前不得可为默认"


def test_p0_v2_registration_is_unchanged_by_v3():
    """@2 的 memo 语义是历史协议的一部分，接线 @3 不许顺手动它。"""
    assert cp.memo_scheme(V2) == cp.MEMO_SCHEME_SEMANTIC
    assert cp.semantics_scheme(V2) == cp.SEMANTICS_SCHEME_1
    assert cp.resolve(V2)["version"] == 2


# ---------------- P1 memo 隔离 ----------------

def test_p1_same_input_different_pack_different_key():
    k_legacy = _k(LEGACY)
    k2 = _k(V2, sf=_sf(V2, model="m", family="f"))
    k3 = _k(V3, sf=_sf(V3, model="m", family="f"))
    assert len({k_legacy, k2, k3}) == 3, "同输入 + 不同 pack 必须得到不同 call_key"
    assert cp.memo_scheme(V3) == cp.MEMO_SCHEME_SEMANTIC
    assert cp.memo_scheme(LEGACY) == cp.MEMO_SCHEME_LEGACY, "legacy 必须继续是 scheme 1"


def test_p1_semantics_fingerprints_are_pack_scoped():
    sf2 = _sf(V2, model="m", family="f")
    sf3 = _sf(V3, model="m", family="f")
    assert sf2 and sf3 and sf2 != sf3
    assert cp.prompt_semantics_fingerprint(LEGACY, model="m", family="f") is None
    # 其它维度变化也必须改变指纹（否则「语义相同」这个判断是假的）
    assert _sf(V3, model="m2", family="f") != sf3
    assert _sf(V3, model="m", family="f", role_prompt_version="r2") != sf3


def test_p1b_renderer_identity_is_part_of_memo_semantics():
    """裁定 A：同 pack + 不同 renderer ⇒ 不同 key（比「不同 pack 共用 key」更隐蔽的那一类）。"""
    assert cp.renderer(V3) == G_V3_RENDERER
    assert cp.renderer_required(V3) is True
    assert cp.renderer_required(V2) is False, "@2 是历史协议，不得补 renderer"
    sf_a = _sf(V3, model="m", family="f")
    sf_b = cp.prompt_semantics_fingerprint(V3, model="m", family="f", renderer="epoch-segment-v2")
    assert sf_a != sf_b
    assert _k(V3, sf=sf_a) != _k(V3, sf=sf_b)
    # 缺 renderer 必须失败，不许退化成「没有 renderer 字段」的旧 body
    with pytest.raises(cp.RendererIdentityRequired):
        cp.prompt_semantics_fingerprint(V3, model="m", family="f")


def test_p1_scheme2_without_semantics_fingerprint_is_refused():
    """共用 key 而 prompt 不同 = 静默复用错误结果，比多付钱严重得多。"""
    with pytest.raises(run_store.RunStoreError):
        run_store.RunStore.call_key("step", "a", "m", "f", MSGS, context_pack=V3)


# ---------------- P2 / G1 legacy backward compatibility ----------------

def test_g1_legacy_golden_vectors_unchanged():
    GOLDEN = [
        (("bootstrap", "gpt-5.5", "gpt-5.5", "openai-gpt",
          [{"role": "system", "content": "S"}, {"role": "user", "content": "hello"}]),
         "9da1da924faa1d395207162a7c9872a0"),
        (("critics_done", "deepseek-chat", "deepseek-chat", "deepseek",
          [{"role": "user", "content": "x"}]),
         "f9f48fe2d5c6177d1f87563f12be1317"),
        (("step", "a", "m", "f", []), "b5dab28ef3751eaab155f56df77e09a8"),
    ]
    for args, expect in GOLDEN:
        assert run_store.RunStore.call_key(*args) == expect
        assert run_store.RunStore.call_key(*args, context_pack=LEGACY) == expect
    assert G_LEGACY_STEP == run_store.RunStore.call_key("step", "a", "m", "f", MSGS)


# ---------------- G2 / G3 pack 自己的稳定性与隔离 ----------------

def test_g2_v2_key_is_stable_and_pinned():
    sf = _sf(V2, model="m", family="f")
    assert sf == G_V2_SF
    assert _k(V2, sf=sf) == G_V2_KEY
    assert _k(V2, sf=sf) == _k(V2, sf=sf), "重复计算必须一致"


def test_g3_v3_is_isolated_from_both_others():
    sf3 = _sf(V3, model="m", family="f")
    assert sf3 == G_V3_SF
    k3 = _k(V3, sf=sf3)
    assert k3 == G_V3_KEY
    sf2 = _sf(V2, model="m", family="f")
    assert k3 != G_V2_KEY != G_LEGACY_STEP
    assert k3 != _k(LEGACY)
    # 反面对照：如果 @3 被错误地按 legacy 公式算，就会撞上 legacy key —— 必须不是
    assert run_store.RunStore.call_key("step", "a", "m", "f", MSGS) != k3


# ---------------- G4 缺省 pack 的解释不变 ----------------

def test_g4_missing_pack_means_legacy_not_current_default():
    decl, inferred = cp.normalize_decl({})
    assert cp.component(decl) == "legacy-full-history@1" and inferred is True
    decl2, inferred2 = cp.normalize_decl({"context_pack": None})
    assert cp.component(decl2) == "legacy-full-history@1" and inferred2 is True
    decl3, inferred3 = cp.normalize_decl({"context_pack": {"id": "layered-context", "version": 3}})
    assert cp.component(decl3) == "layered-context@3" and inferred3 is False


# ---------------- P3 unknown pack fail closed ----------------

def test_p3_unknown_versions_fail_closed():
    for decl in (cp.make(cp.LAYERED_ID, 999), cp.make(cp.LAYERED_ID, 1),
                 cp.make(cp.LAYERED_ID, 4), cp.make("ghost-pack", 9)):
        with pytest.raises(cp.PackVersionUnavailable):
            cp.resolve(decl)
        assert cp.available(decl) is False
    try:
        cp.resolve(cp.make(cp.LAYERED_ID, 999))
    except cp.PackVersionUnavailable as e:
        msg = str(e)
        assert "layered-context@999" in msg
        assert "layered-context@3" in msg and "拒绝 fallback" in msg


def test_p3_unknown_pack_is_not_bypassed_by_allow_fingerprint_change(tmp_path):
    s = run_store.RunStore(str(tmp_path), run_id="R1", wf_fingerprint="fp")
    s.start(meta={})
    p = os.path.join(str(tmp_path), "R1", "manifest.json")
    doc = json.load(open(p, encoding="utf-8"))
    doc["context_pack"] = {"id": cp.LAYERED_ID, "version": 999}
    doc["checksum"] = run_store._digest({k: v for k, v in doc.items() if k != "checksum"})
    json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    with pytest.raises(cp.PackVersionUnavailable):
        run_store.RunStore.open(str(tmp_path), "R1", wf_fingerprint="totally-different",
                                allow_fingerprint_change=True)


# ---------------- P4 fingerprint 分离（0-2 的核心） ----------------

def test_p4_v3_implementation_is_in_the_workflow_fingerprint():
    assert "epoch_state.py" in vdc_resumable.MODULES, "改 @3 实现必须能让指纹失效"
    assert "context_manager.py" in vdc_resumable.MODULES
    full = [os.path.join(ROOT, m) for m in vdc_resumable.MODULES]
    without = [p for p in full if os.path.basename(p) != "epoch_state.py"]
    assert run_store.workflow_fingerprint(full, context_pack=LEGACY) != \
        run_store.workflow_fingerprint(without, context_pack=LEGACY), \
        "epoch_state.py 必须真的参与指纹计算，而不只是出现在列表里"


def test_p4_implementation_edit_changes_fingerprint(tmp_path):
    """在副本上改一行 => 指纹变化（不动真实源码）。"""
    src = os.path.join(ROOT, "epoch_state.py")
    a = os.path.join(str(tmp_path), "epoch_state.py")
    b = os.path.join(str(tmp_path), "epoch_state_b.py")
    shutil.copyfile(src, a)
    shutil.copyfile(src, b)
    with open(b, "a", encoding="utf-8") as f:
        f.write("\n# fingerprint probe\n")
    fa = run_store.workflow_fingerprint([a], context_pack=LEGACY)
    fb = run_store.workflow_fingerprint([b], context_pack=LEGACY)
    assert fa != fb, "改实现文件内容必须换指纹"


def test_p4_pack_version_enters_fingerprint():
    assert vdc_resumable.wf_fingerprint() != vdc_resumable.wf_fingerprint(V3)
    assert vdc_resumable.wf_fingerprint() == vdc_resumable.wf_fingerprint(LEGACY)
    assert vdc_resumable.wf_fingerprint(V2) != vdc_resumable.wf_fingerprint(V3)


def test_p4_legacy_memo_key_contains_no_code_hash():
    """结构证据：scheme 1 的 key body **只有**五元组，因此改注释/改实现都打不穿历史 memo。"""
    body = {"step": "step", "agent": "a", "model": "m", "family": "f", "messages": MSGS}
    assert run_store._digest(body)[:32] == G_LEGACY_STEP
    assert run_store.RunStore.memo_scheme_of(LEGACY) == 1
    # 而 scheme 2 的 body 显式多了 pack 身份 + 语义指纹（两者都在上面被钉住）
    assert run_store.RunStore.memo_scheme_of(V3) == 2
