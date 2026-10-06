"""context_pack.py —— Context Pack 版本语义层（0-2）

**这是一个很薄的版本协议层，不是 Context Manager。**

它只负责四件事：
  1. PackIdentity：`(id, version)` 的规范化与校验；
  2. registry：`resolve(id, version)` —— 拿不到实现就抛 `PACK_VERSION_UNAVAILABLE`；
  3. memo scheme 映射：`legacy-full-history@1 → memo_scheme 1`（历史协议，永久保持）；
  4. availability check + 两个 fingerprint 的分工接口。

它**明确不做**：不切 messages、不摘要历史、不做任何分层布局、不实现 pack 的"应用"。
0-2 的任务是"建立版本协议，使未来变化可以发生而不破坏过去"，不是决定未来 pack 的内容。

【两条必须记住的规则】

A. **missing ≠ current default；missing = historical legacy。**
   现存 run 创建时根本没有 `context_pack` 字段。读取时它们必须被解释为
   **固定的 `legacy-full-history@1 / memo_scheme 1`**，而**不是**"当前默认 pack"——
   否则将来默认 pack 变成 `layered-context@2` 时，老 run 会被偷偷解释成新语义。
   而且**只在读取层解释，绝不回写旧 checkpoint**。

B. **所有影响"这次旧调用还能不能安全复用"的算法，本身也属于历史协议。**
   所以每个 pack 都同时声明 `memo_scheme` 与 `semantics_scheme`，
   schema 允许以后表达"语义指纹算法本身也升级了"。
"""

import hashlib
import json

LEGACY_ID = "legacy-full-history"
LEGACY_VERSION = 1

# 历史协议：`memo_scheme=1` 的公式就是 P0 原有公式，永远不变。
MEMO_SCHEME_LEGACY = 1
MEMO_SCHEME_SEMANTIC = 2

SEMANTICS_SCHEME_1 = 1

# ---- 1-1 / L3 的 pack 身份（版本号就是语义身份，改语义必须 bump 版本）----
LAYERED_ID = "layered-context"
LAYERED_V2 = 2      # v1 Context Manager，**failed-baseline，永久保留**
LAYERED_V3 = 3      # L3 epoch-segment，candidate

# renderer 身份（裁定 A）。@2 是历史协议：它当年没有 renderer 概念，
# 因此 **不得**给它补 renderer —— 否则 @2 的既有台账 key 会全部变（旧 run resume 重新付钱）。
RENDERER_V3 = "epoch-segment-v1"

# 生命周期状态。**候选 pack 永不得被当作默认**：默认只有一个入口 legacy()。
STATUS_REFERENCE = "reference"          # 历史参照
STATUS_FAILED_BASELINE = "failed-baseline"
STATUS_CANDIDATE = "candidate"


class ContextPackError(Exception):
    """Context Pack 层的错误基类。"""


class PackVersionUnavailable(ContextPackError):
    """run 声明的 pack 在当前代码里找不到实现。

    ★ 绝不 fallback 到当前默认 pack —— 这是 criterion 4「不能自动套最新版」的执行保证。
    ★ 这条门比代码指纹门更硬：代码差异可以由用户显式承担风险放行，pack 语义缺失不能放行。
    """
    fatal = True


class PackDeclarationCorrupt(ContextPackError):
    """`context_pack` 字段形状不对。"""
    fatal = True


class RendererIdentityRequired(ContextPackError):
    """该 pack 要求声明 renderer 身份，但调用方没给。

    ★ 裁定 A（2026-09-25）：renderer 身份必须进入 memo 语义。
      若同一 pack 的两个 renderer 共用 call_key，换 renderer 会**静默复用旧结果** ——
      比「不同 pack 共用 key」更隐蔽，因为外部看 pack/model/messages 都一样。
      字段名固定为 `context_renderer_id`（**不用 renderer_hash**：hash 是实现细节，
      语义版本必须是人写的稳定标识）。
    """
    fatal = True


# 注册表：(id, version) -> 元信息。**三套并存**，互不覆盖。
REGISTRY = {
    (LEGACY_ID, LEGACY_VERSION): {
        "id": LEGACY_ID,
        "version": LEGACY_VERSION,
        "memo_scheme": MEMO_SCHEME_LEGACY,
        "semantics_scheme": None,   # scheme 1 不用语义指纹
        "status": STATUS_REFERENCE,
        "default_eligible": True,
        "renderer": None,
        "renderer_required": False,
        "description": "历史布局：messages 原样、不切不摘要（0-2 之前的系统行为）",
    },
    # 1-1 引入。实现见 context_manager.py；**必须在 MODULES 里**，否则改实现不会让指纹失效。
    (LAYERED_ID, LAYERED_V2): {
        "id": LAYERED_ID,
        "version": LAYERED_V2,
        "memo_scheme": MEMO_SCHEME_SEMANTIC,
        "semantics_scheme": SEMANTICS_SCHEME_1,
        "status": STATUS_FAILED_BASELINE,
        "default_eligible": False,
        # 历史协议：@2 的 key 公式已被真实运行使用过，补 renderer 会让它们全部失配
        "renderer": None,
        "renderer_required": False,
        "description": "分层上下文 @2（v1）：①②③ 稳定前缀 + ④ 程序状态 + ⑤ 观察尾部 + ⑥ 工件引用 + ⑦ 黑名单；"
                       "端到端 A/B FAIL ⇒ 永久失败基线，只用于历史 replay 与对照",
    },
    # L3 / epoch-segment。实现体 = context_manager.py + epoch_state.py（两者都必须在 MODULES 里）。
    (LAYERED_ID, LAYERED_V3): {
        "id": LAYERED_ID,
        "version": LAYERED_V3,
        "memo_scheme": MEMO_SCHEME_SEMANTIC,
        "semantics_scheme": SEMANTICS_SCHEME_1,
        "status": STATUS_CANDIDATE,
        "default_eligible": False,
        # 裁定 A：@3 必须声明 renderer；注册值必须与实现自报值一致（否则就是「标签与实现不符」）
        "renderer": RENDERER_V3,
        "renderer_required": True,
        "description": "L3 epoch-segment：稳定前缀 ①②③ ｜ State Segment（段首冻结 Snapshot + 段内 append-only deltas）"
                       "｜ Recent Observation Tail（recency-first）；"
                       "未过 canary 硬门前**不得设为默认**，也不得参与任何默认路径",
    },
}


def legacy():
    """当前默认 pack = legacy（0-2 不改变任何 prompt 内容）。"""
    return {"id": LEGACY_ID, "version": LEGACY_VERSION}


def make(pack_id, version):
    return {"id": str(pack_id), "version": int(version)}


def component(decl):
    """给 workflow fingerprint 用的稳定字符串。"""
    d = _as_decl(decl)
    return d["id"] + "@" + str(d["version"])


def _as_decl(decl):
    if decl is None:
        return legacy()
    if isinstance(decl, dict):
        return make(decl.get("id"), decl.get("version"))
    if isinstance(decl, str) and "@" in decl:
        i, v = decl.rsplit("@", 1)
        return make(i, v)
    raise PackDeclarationCorrupt("无法解释的 pack 声明：" + repr(decl)[:80])


def normalize_decl(doc):
    """从任意落盘对象里解释 pack 声明。

    返回 `(decl, inferred)`：
      - 缺字段 / None  ⇒ `(legacy@1, inferred=True)`  ← **historical legacy，不是当前默认**
      - 显式字段      ⇒ `(decl, inferred=False)`
      - 形状不对      ⇒ `PackDeclarationCorrupt`
    """
    if not isinstance(doc, dict):
        return legacy(), True
    if "context_pack" not in doc or doc.get("context_pack") is None:
        return legacy(), True
    raw = doc["context_pack"]
    if isinstance(raw, str):
        try:
            return _as_decl(raw), False
        except PackDeclarationCorrupt:
            raise
    if not isinstance(raw, dict):
        raise PackDeclarationCorrupt("context_pack 必须是 {id, version}，实际=" + repr(raw)[:80])
    pid = raw.get("id")
    ver = raw.get("version")
    if not isinstance(pid, str) or not pid:
        raise PackDeclarationCorrupt("context_pack.id 必须是非空字符串，实际=" + repr(pid)[:60])
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        raise PackDeclarationCorrupt("context_pack.version 必须是 >=1 的整数，实际=" + repr(ver)[:60])
    return {"id": pid, "version": ver}, False


def parse_decl(text):
    """把 "id@version" 字符串解析成 pack 声明（CLI 入口用）。

    形状不对抛 PackDeclarationCorrupt；解析成功不代表实现存在 —— 是否可用仍由 resolve 判。
    """
    return _as_decl(text)


def is_legacy(decl):
    d = _as_decl(decl)
    return d["id"] == LEGACY_ID and d["version"] == LEGACY_VERSION


def resolve(decl):
    """拿不到精确实现 ⇒ PackVersionUnavailable（**没有 fallback 分支**）。"""
    d = _as_decl(decl)
    impl = REGISTRY.get((d["id"], d["version"]))
    if impl is None:
        known = ", ".join(sorted(k[0] + "@" + str(k[1]) for k in REGISTRY))
        raise PackVersionUnavailable(
            "找不到 pack 实现：" + component(d) + "；当前已注册：" + known
            + "。拒绝 fallback 到默认 pack —— 这会让旧 run 被套上新语义。")
    return dict(impl)


def status(decl):
    """pack 的生命周期状态（reference / failed-baseline / candidate）。"""
    return resolve(decl).get("status")


def renderer(decl):
    """该 pack 注册的 renderer 身份（没有则 None）。"""
    return resolve(decl).get("renderer")


def renderer_required(decl):
    return bool(resolve(decl).get("renderer_required"))


def is_default_eligible(decl):
    """只有登记为 default_eligible 的 pack 才允许成为默认；候选 pack 一律 False。"""
    return bool(resolve(decl).get("default_eligible"))


def registry_components():
    """已注册的全部 component 字符串（升序）。P0 的注册完整性判据用它。"""
    return sorted(component(make(k[0], k[1])) for k in REGISTRY)


def available(decl):
    try:
        resolve(decl)
        return True
    except ContextPackError:
        return False


def memo_scheme(decl):
    """key 方案**由 pack 决定，不由代码版本决定**。

    legacy ⇒ 永远 scheme 1（P0 原有公式），这样旧台账继续命中、不会重复收费。
    """
    return resolve(decl)["memo_scheme"]


def semantics_scheme(decl):
    return resolve(decl)["semantics_scheme"]


# ---------------- 两个 fingerprint 的分工 ----------------

def prompt_semantics_fingerprint(decl, role_prompt_version=None, protocol_version=None,
                                 model=None, family=None, renderer=None):
    """回答：**这次模型输入在语义上是否与曾经付费的那一次相同，可以安全 memo replay？**

    组成 = pack id/version + role prompt 版本 + evidence/review 协议版本 + model + family。
    **不含整个仓库 hash** —— 否则改日志、注释、持久化实现都会打穿 memo。

    scheme 1 的 pack 不用它（返回 None），避免被误用。
    """
    impl = resolve(decl)
    if impl["memo_scheme"] != MEMO_SCHEME_SEMANTIC:
        return None
    if impl.get("renderer_required") and not renderer:
        raise RendererIdentityRequired(
            "pack=" + component(decl) + " 要求声明 renderer（裁定 A），但调用方没给；"
            "当前已注册的 renderer=" + repr(impl.get("renderer"))
            + "。缺 renderer 会让不同 renderer 共用同一把 key = 静默复用旧结果。")
    body = {
        "pack": component(decl),
        "semantics_scheme": impl["semantics_scheme"],
        "role_prompt_version": role_prompt_version,
        "protocol_version": protocol_version,
        "model": model,
        "family": family,
    }
    # ★ 兼容纪律：只有**显式给了 renderer** 才把这个字段写进 body。
    #   @2 的历史台账 key 里没有这个字段，补上会让它们全部失配（不是省钱问题，是正确性问题）。
    if renderer is not None:
        body["context_renderer_id"] = renderer
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def canonical_messages(messages):
    """只做**机械**规范化（键序、分隔符固定），不涉及任何"该保留哪几层"的语义。

    pack 到底包含哪几层、每一层怎么 canonicalize —— **留给 1-1 Context Manager**，0-2 不定。
    """
    return json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def describe(decl):
    d = _as_decl(decl)
    impl = REGISTRY.get((d["id"], d["version"]))
    out = {"component": component(d), "registered": impl is not None}
    if impl:
        out.update({"memo_scheme": impl["memo_scheme"],
                    "semantics_scheme": impl["semantics_scheme"],
                    "description": impl["description"]})
    return out
