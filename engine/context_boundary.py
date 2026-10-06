"""context_boundary —— Context Boundary Provenance（`context_boundary_schema = 1`）。

## 它解决什么

2026-09-28 正式 canary 暴露：`@3` 臂的 stable / state / tail 分解是 **`unknown`**。
根因不是"没有边界"——装配器 `context_manager` 每条消息本来就声明了 `layer`——
而是**边界没有以可核对的形式随调用落盘**，指标层只能按 pack 名去查一张硬编码表，
`@3` 不在表里，于是如实报 `unknown`（作者当时的注释是"未登记的 pack 一律返回 None —— **不猜**"）。

本模块把边界变成**装配时产生的只读 provenance**，逐消息记录内容里的 component 切片。

## 与 provider tokenizer 的分工（严禁混淆）

本模块产出的是 **internal structural attribution**：
  - 字节范围与摘要：`basis = recorded_message_utf8_bytes`（**可逐字节核**）；
  - token 估计：`basis = project_token_estimator`（**只是解释工具**）。

它**不**证明 provider 怎么把 role / 边界 / wrapper / content 序列化成 token 流。
因此**不许**出现 "provider_tokens_in_state_segment = X" 这类表述。
provider 返回的 `prompt_tokens` 始终是整次调用的 authoritative total；
内部 component 估计**不要求**与它精确相加（那正是 Serialization Equivalence 仍为 unknown 的原因）。

## provenance 自身绝不进入 messages

本模块只读 `messages`，从不修改、从不注入标记；`verify_boundary` 会机械确认这一点。
"""

import hashlib

CONTEXT_BOUNDARY_SCHEMA = 1

BASIS_BYTES = "recorded_message_utf8_bytes"
BASIS_TOKENS = "project_token_estimator"

UNATTRIBUTED = "unattributed/wrapper"
PROVENANCE_MARKER = "__context_boundary__"


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def build_boundary(messages, layout):
    """在**装配时**产出只读 provenance。

    `layout` 是装配器自己声明的 `[{"i", "layer", "role"}, ...]`——
    **层的归属来自装配器，不是从文本反推**。

    单个 message 可被多个 component 覆盖（layout 条目可选带
    `byte_start` / `byte_end`）；未覆盖的字节一律显式记为 `unattributed/wrapper`，
    **绝不消失**。
    """
    out_msgs = []
    for i, msg in enumerate(messages):
        content = msg.get("content")
        content = "" if content is None else str(content)
        b = content.encode("utf-8")
        entries = [e for e in (layout or []) if e.get("i") == i]
        comps = []
        covered = bytearray(len(b))
        for e in entries:
            s = e.get("byte_start", 0)
            t = e.get("byte_end", len(b))
            kind = e.get("layer")
            comps.append({"kind": kind, "role": msg.get("role"),
                          "byte_start": s, "byte_end": t,
                          "digest": _sha(b[s:t]), "basis": BASIS_BYTES})
            for k in range(max(0, s), min(len(b), t)):
                covered[k] = 1
        # 未被任何 component 覆盖的连续区间 ⇒ 显式 unattributed
        k = 0
        while k < len(b):
            if covered[k]:
                k += 1
                continue
            s = k
            while k < len(b) and not covered[k]:
                k += 1
            comps.append({"kind": UNATTRIBUTED, "role": msg.get("role"),
                          "byte_start": s, "byte_end": k,
                          "digest": _sha(b[s:k]), "basis": BASIS_BYTES})
        comps.sort(key=lambda c: (c["byte_start"], c["byte_end"]))
        out_msgs.append({
            "i": i, "role": msg.get("role"), "utf8_bytes": len(b),
            "message_digest": _sha(b),
            "components": comps,
            "component_kinds": sorted({c["kind"] for c in comps}),
        })
    return {
        "schema": CONTEXT_BOUNDARY_SCHEMA,
        "basis": BASIS_BYTES,
        "messages": out_msgs,
        "message_count": len(out_msgs),
        "total_utf8_bytes": sum(m["utf8_bytes"] for m in out_msgs),
        "marker": PROVENANCE_MARKER,
        "note": "装配时产生；只读元数据；只证我们对自己生成的 message 边界没有丢字节，"
                "不证 provider 的 serialization/tokenization。",
    }


def verify_boundary(messages, boundary):
    """机检六件事。任一不成立 ⇒ 对应字段 False（**不修数据、不猜**）。"""
    res = {"schema_ok": boundary.get("schema") == CONTEXT_BOUNDARY_SCHEMA,
           "message_count_match": boundary.get("message_count") == len(messages),
           "ranges_non_overlapping": True, "ranges_within_message": True,
           "component_digest_matches_slice": True, "message_digest_matches": True,
           "coverage_complete": True, "unattributed_bytes": 0,
           "provenance_absent_from_messages": True,
           "bytes_identical_to_messages": True}
    bmsgs = boundary.get("messages") or []
    if len(bmsgs) != len(messages):
        res["message_count_match"] = False
        return res

    for i, (msg, bm) in enumerate(zip(messages, bmsgs)):
        content = msg.get("content")
        content = "" if content is None else str(content)
        b = content.encode("utf-8")
        if bm.get("role") != msg.get("role") or bm.get("i") != i:
            res["bytes_identical_to_messages"] = False
        if _sha(b) != bm.get("message_digest"):
            res["message_digest_matches"] = False
        if bm.get("utf8_bytes") != len(b):
            res["bytes_identical_to_messages"] = False
        if PROVENANCE_MARKER in content:
            res["provenance_absent_from_messages"] = False

        pos = 0
        cover = bytearray(len(b))
        for c in bm.get("components") or []:
            s, t = c.get("byte_start"), c.get("byte_end")
            if not (isinstance(s, int) and isinstance(t, int) and 0 <= s <= t <= len(b)):
                res["ranges_within_message"] = False
                continue
            if s < pos:
                res["ranges_non_overlapping"] = False
            pos = max(pos, t)
            if _sha(b[s:t]) != c.get("digest"):
                res["component_digest_matches_slice"] = False
            if c.get("basis") != BASIS_BYTES:
                res["component_digest_matches_slice"] = False
            if c.get("kind") == UNATTRIBUTED:
                res["unattributed_bytes"] += (t - s)
            for k in range(s, t):
                cover[k] = 1
        if any(x == 0 for x in cover) and len(b) > 0:
            res["coverage_complete"] = False

        # 逐字节重建：把 component 切片按序拼回去必须等于原 content
        rebuilt = b"".join(b[c["byte_start"]:c["byte_end"]]
                           for c in (bm.get("components") or [])
                           if isinstance(c.get("byte_start"), int)
                           and isinstance(c.get("byte_end"), int))
        if rebuilt != b:
            res["bytes_identical_to_messages"] = False

    res["boundary_reconstruction_match"] = all(
        res[k] for k in ("schema_ok", "message_count_match", "ranges_non_overlapping",
                         "ranges_within_message", "component_digest_matches_slice",
                         "message_digest_matches", "coverage_complete",
                         "provenance_absent_from_messages", "bytes_identical_to_messages"))
    return res


def attribute(messages, boundary, estimate_tokens=None):
    """按 component kind 汇总。**只报 internal attribution**，不冒充 provider token。"""
    rows = {}
    for msg, bm in zip(messages, boundary.get("messages") or []):
        content = msg.get("content")
        content = "" if content is None else str(content)
        b = content.encode("utf-8")
        for c in bm.get("components") or []:
            k = c["kind"]
            r = rows.setdefault(k, {"kind": k, "messages": 0, "utf8_bytes": 0,
                                    "estimated_tokens": 0, "basis": BASIS_BYTES})
            r["messages"] += 1
            r["utf8_bytes"] += (c["byte_end"] - c["byte_start"])
            if estimate_tokens is not None:
                r["estimated_tokens"] += int(estimate_tokens(b[c["byte_start"]:c["byte_end"]]
                                                             .decode("utf-8", "replace")))
    total = sum(r["utf8_bytes"] for r in rows.values()) or 1
    for r in rows.values():
        r["utf8_share"] = round(r["utf8_bytes"] / float(total), 4)
        if estimate_tokens is not None:
            r["token_basis"] = BASIS_TOKENS
    return {
        "schema": CONTEXT_BOUNDARY_SCHEMA,
        "basis": BASIS_BYTES,
        "components": sorted(rows.values(), key=lambda r: -r["utf8_bytes"]),
        "total_utf8_bytes": total,
        "note": "internal structural attribution only："
                "不证 provider serialization/tokenization；"
                "provider prompt_tokens 仍是整次调用的 authoritative total，"
                "各 component 估计不要求与之精确相加。",
    }
