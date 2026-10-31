"""L3 / epoch-segment：State Segment 的确定性实现（纯函数层）。

内部不变式（用户 2026-09-25 裁定，见 1-1-v3-l3-epoch-segment-design.md 第 13 节）：
  I-A 只有 Snapshot 有权压缩历史状态：段内 delta 只准追加最小差分，禁止折叠；
  I-B Snapshot 是 state，不是 compressed log：只存"当前是什么样"，
      不存"这期间都发生过什么"；完整审计历史留在 Event Log；
  I9  派生测量不得拥有高于其输入证据的可信度 —— 本层的对应物是 V3（snapshot 对账）。

本模块不读时钟、不用随机、不读环境变量、不碰文件系统。
落盘与事件写入由调用方负责：snapshot 的 canonical digest 必须写进 snapshot_used 事件。
"""

import hashlib
import json

try:
    from context_manager import estimate_tokens as _estimate_tokens
except Exception:  # pragma: no cover - 只在导入环境异常时兜底
    _estimate_tokens = None

UNKNOWN = "unknown"

# 动作 -> 状态 delta 的 op。**只列会改变状态的动作**：
#   list_dir 不改变状态（侦察结果属于 observation tail，不属于 state segment）=> 不产生 delta。
STATE_OPS = {
    "read_file": "read",
    "write_file": "write",
    "run_command": "cmd",
    "submit_rejected": "reject",
}

# Snapshot 必含集五项（缺一即判不合法）。
REQUIRED_FACTS = ("written", "commands", "last_failure", "evidence", "unresolved")
REQUIRED_TYPES = {
    "written": dict,
    "commands": int,
    "last_failure": (dict, type(None)),
    "evidence": str,
    "unresolved": list,
}

RESET_TRIGGERS = ("T1", "T2", "T3", "T4", "T5")
# threshold_unknown 的意义是"根本没有可比的线"，绝不是"查过了没问题"（沿用 0-1B 的 unknown 语义）。
TRIGGER_STATES = ("fired", "below", "threshold_unknown", "disabled")

# loader 允许从 policy 文件带进 effective policy 的 `state_segment` 键（**单一事实源**）。
# ★ 这张表就是"production 配置路径能否表达 reset"的定义；1-5 之前它不存在。
STATE_SEGMENT_BOOL_KEYS = ("enabled", "reset_on_reject", "reset_on_failure",
                           "reset_on_artifact_churn")
STATE_SEGMENT_INT_KEYS = ("segment_token_budget", "max_deltas", "min_steps_remaining")

# Snapshot 字段长度上限：任何超长/多行字符串都说明有自由文本混进来了。
MAX_FIELD_CHARS = 240

# 进展事件（口径沿用 0-1B：write_file / run_command 成功才算生产，侦察不算）。
PROGRESS_KINDS = ("write_file", "run_command")


# ---------------- 规范化与摘要 ----------------

def canonical_digest(obj):
    """规范 digest：键序规范化后再哈希。

    ★ 为什么必须这样：事件写入走 run_store.atomic_write_json，它用 sort_keys=True
      （run_store.py:98）。若 digest 直接对"插入序"的 json.dumps 取哈希，
      同一份 snapshot 落盘往返之后 digest 就会变 —— 那正是 2026-09-25 在 replay 层
      撞到的同一个坑。digest 必须定义在**规范形式**上，才配当 V3 的对账依据。
    """
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def naive_digest(obj):
    """**故意错误**的 digest：对插入序直接哈希。只用于钉住陷阱的 characterization 测试。"""
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False).encode("utf-8")).hexdigest()


def s8(value):
    return UNKNOWN if value is None else str(value)[:8]


def _tok(text):
    if _estimate_tokens is not None:
        try:
            return int(_estimate_tokens(text or ""))
        except Exception:
            pass
    return max(1, len(text or "") // 4)


def _short(value):
    """Snapshot 字段只允许短字符串：这是"只放程序事实"的机械护栏。"""
    if value is None:
        return None
    return str(value).replace("\r", " ").replace("\n", " ")[:MAX_FIELD_CHARS]


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k)
            for s in _strings(v):
                yield s
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            for s in _strings(v):
                yield s


# ---------------- 状态骨架与 delta ----------------

def empty_state(epoch=0, evidence=UNKNOWN, declared=None):
    """空状态。evidence 只能来自程序实跑结论，缺省即 unknown（绝不用模型声称填充）。"""
    ev = evidence
    if isinstance(declared, dict) and declared.get("evidence") is not None:
        ev = _short(declared.get("evidence"))
    return {
        "seen": {}, "written": {}, "stale": [],
        "commands": 0, "failed": 0,
        "last_command": None, "last_command_ok": None,
        "last_failure": None, "unresolved": [], "reject_count": 0,
        "evidence": str(ev), "epoch": int(epoch),
    }


def delta_of(pair):
    """把一对 (action, observation) 压成**最小状态差分**；不改变状态则返回 None。

    ★ 只放"状态需要"的字段：审计要的 bytes / 时间戳 / 完整正文一律不进 delta（它们在 Event Log 里）。
    ★ 失败永远产生 delta：最后一次失败不得因为窗口滑走而消失（I-B）。
    """
    kind = pair.get("kind")
    ok = pair.get("ok")
    path = pair.get("path")
    if kind == "read_file" and ok:
        return {"op": "read", "path": path, "sha": pair.get("content_sha256")}
    if kind == "write_file" and ok:
        return {"op": "write", "path": path, "sha": pair.get("sha256")}
    if kind == "run_command":
        d = {"op": "cmd", "cmd": _short(pair.get("command")), "ok": bool(ok)}
        if ok is False:
            d["note"] = _short(pair.get("note") or pair.get("error") or "command failed")
        return d
    if kind == "submit_rejected":
        probs = pair.get("problems") or []
        return {"op": "reject", "problems": [_short(x) for x in probs]}
    if ok is False:
        return {"op": "fail", "kind": kind, "path": path,
                "note": _short(pair.get("note") or pair.get("error") or "action failed")}
    return None


def delta_sequence(pairs):
    out = []
    for p in pairs or []:
        d = delta_of(p)
        if d:
            out.append(d)
    return out


def fold_state(state, deltas):
    """把 delta 依次作用到 state 上。**唯一的 apply 实现**（全量重算与增量应用共用它）。

    ★ artifact 版本失效语义（与 1-1 v1 的 derive_state 一致）：
      文件被写出的那一刻，之前"看过"的那一版立即作废 ——
      "模型看过 v2" 绝不能被解释成 "模型知道 v3"。
    """
    seen = dict(state.get("seen") or {})
    written = dict(state.get("written") or {})
    stale = list(state.get("stale") or [])
    commands = int(state.get("commands") or 0)
    failed = int(state.get("failed") or 0)
    last_command = state.get("last_command")
    last_command_ok = state.get("last_command_ok")
    last_failure = state.get("last_failure")
    unresolved = list(state.get("unresolved") or [])
    reject_count = int(state.get("reject_count") or 0)

    for d in deltas or []:
        op = d.get("op")
        if op == "read":
            if d.get("path"):
                seen[d["path"]] = d.get("sha")
        elif op == "write":
            p = d.get("path")
            if p:
                written[p] = d.get("sha")
                if p in seen and seen[p] != d.get("sha"):
                    seen.pop(p, None)
                    if p not in stale:
                        stale.append(p)
        elif op == "cmd":
            commands += 1
            last_command = d.get("cmd")
            last_command_ok = bool(d.get("ok"))
            if d.get("ok") is False:
                failed += 1
                last_failure = {"kind": "run_command", "cmd": d.get("cmd"), "note": d.get("note")}
        elif op == "reject":
            reject_count += 1
            unresolved = list(d.get("problems") or [])
        elif op == "fail":
            failed += 1
            last_failure = {"kind": d.get("kind"), "path": d.get("path"), "note": d.get("note")}

    return {
        "seen": seen, "written": written, "stale": sorted(stale),
        "commands": commands, "failed": failed,
        "last_command": last_command, "last_command_ok": last_command_ok,
        "last_failure": last_failure, "unresolved": unresolved,
        "reject_count": reject_count,
        "evidence": str(state.get("evidence", UNKNOWN)), "epoch": int(state.get("epoch") or 0),
    }


def snapshot_of(pairs, declared=None, epoch=0, evidence=UNKNOWN):
    """从事件前缀**全量重算** snapshot（纯函数，无窗口、无 IO）。"""
    base = empty_state(epoch=epoch, evidence=evidence, declared=declared)
    return fold_state(base, delta_sequence(pairs))


def facts_snapshot(state):
    return {k: state.get(k) for k in REQUIRED_FACTS}


def _nonempty(v):
    if v is None or v == "" or v == [] or v == {}:
        return False
    if isinstance(v, int) and v == 0:
        # commands=0 是"还没跑过命令"这一事实本身，不是缺失
        return True
    return True


def missing_required_facts(snapshot):
    """必含集机检：字段缺失或类型不对 => 该 snapshot 判不合法。"""
    bad = []
    for k in REQUIRED_FACTS:
        if k not in snapshot:
            bad.append(k + ":missing")
            continue
        t = REQUIRED_TYPES[k]
        if not isinstance(snapshot[k], t):
            bad.append(k + ":bad_type")
    return bad


def prose_violations(snapshot):
    """Snapshot 只允许程序事实：任何超长/多行字符串都判定为"疑似 LLM 摘要"。"""
    bad = []
    for k, v in (snapshot or {}).items():
        for s in _strings(v):
            if len(s) > MAX_FIELD_CHARS or "\n" in s:
                bad.append(k)
                break
    return sorted(set(bad))


# ---------------- V2：reset 决策（纯函数，不内置阈值） ----------------

def _sp(policy):
    return (policy or {}).get("state_segment") or {}


BASIS_EXPLICIT_ENABLED = "explicit_enabled"
BASIS_EXPLICIT_DISABLED = "explicit_disabled"
BASIS_LEGACY_MISSING = "legacy_missing_state_segment"


def reset_reachability(policy):
    """reset 配置的**可达性状态**（1-5 Reset Reachability Repair）。

    三态，必须能被程序机械区分：

        enabled = True    → `explicit_enabled`              可达且**开启**
        enabled = False   → `explicit_disabled`             可达但**明确关闭**（production 默认）
        键缺省             → `legacy_missing_state_segment`   历史/未决策 ⇒ 不可达

    ★ 与 `threshold_unknown` 的区别是本质的：
      `disabled` = "这是一个配置决定"；`legacy_missing` = "当时根本表达不了这件事"。
      二者都不 fire，但**不能互相冒充**。
    """
    sp = _sp(policy)
    present = "state_segment" in (policy or {})
    enabled = sp.get("enabled")
    if enabled is True:
        basis, reachable = BASIS_EXPLICIT_ENABLED, True
    elif enabled is False:
        basis, reachable = BASIS_EXPLICIT_DISABLED, False
    else:
        basis, reachable = BASIS_LEGACY_MISSING, False
    return {
        "reset_enabled": enabled,
        "basis": basis,
        "reachable_through_loader": True,          # 1-5 修复后：loader 会带上该块
        "state_segment_present_in_policy": present,
        "state_segment_keys": sorted(k for k in sp if not str(k).startswith("_")),
        "active": enabled is True,
        "supported_keys": {
            "bool": list(STATE_SEGMENT_BOOL_KEYS),
            "int": list(STATE_SEGMENT_INT_KEYS),
            "unknown_keys_are_ignored_with_warning": True,
        },
        "note": "本函数只回答『配置路径是否可达、当前是否开启』；"
                "不回答『阈值应该是多少』（1-5 明确不做 threshold tuning）。",
    }


def should_reset(stats, policy):
    """纯函数：只依赖 (stats, policy)。不读时钟、不用随机、不碰 IO。

    返回 (fired, reason, detail)。detail 里每个触发器的 state 属于 TRIGGER_STATES，
    因此"没有触发"永远不会被误读成"查过了没问题"：阈值没配就是 threshold_unknown。

    ★ 1-5：`state_segment.enabled == False` 时，**五个触发器一律报 `disabled`** ——
      这是"明确的配置决定"，不是"查不到阈值"。缺省（无 enabled 键）仍走
      `threshold_unknown`，以保留 0-1B 的不变式与历史读法。
    """
    sp = _sp(policy)
    stats = stats or {}
    detail = []

    def add(trigger, threshold, observed, when_known):
        if threshold is None:
            detail.append({"trigger": trigger, "state": "threshold_unknown",
                           "threshold": None, "observed": observed})
        elif observed is None:
            detail.append({"trigger": trigger, "state": "threshold_unknown",
                           "threshold": threshold, "observed": None})
        elif when_known(observed):
            detail.append({"trigger": trigger, "state": "fired",
                           "threshold": threshold, "observed": observed})
        else:
            detail.append({"trigger": trigger, "state": "below",
                           "threshold": threshold, "observed": observed})

    if sp.get("enabled") is False:
        for t, th, obs in (
                ("T1", sp.get("segment_token_budget"), stats.get("segment_tokens")),
                ("T2", sp.get("max_deltas"), stats.get("delta_count")),
                ("T3", {"reject": bool(sp.get("reset_on_reject")),
                        "failure": bool(sp.get("reset_on_failure"))},
                 {"reject": bool(stats.get("just_rejected")),
                  "failure": bool(stats.get("just_failed"))}),
                ("T4", True, bool(stats.get("stale_changed"))),
                ("T5", sp.get("min_steps_remaining"), stats.get("steps_remaining"))):
            detail.append({"trigger": t, "state": "disabled", "threshold": th,
                           "observed": obs, "basis": BASIS_EXPLICIT_DISABLED})
        return False, None, detail

    # T1 段内 token 预算（主）
    add("T1", sp.get("segment_token_budget"), stats.get("segment_tokens"),
        lambda v: v >= sp.get("segment_token_budget"))
    # T2 delta 条数
    add("T2", sp.get("max_deltas"), stats.get("delta_count"),
        lambda v: v >= sp.get("max_deltas"))

    # T3 高价值边界：一次 submit_rejected 或失败命令
    t3 = sp.get("reset_on_reject")
    t3f = sp.get("reset_on_failure")
    if not t3 and not t3f:
        detail.append({"trigger": "T3", "state": "disabled",
                       "threshold": None, "observed": bool(stats.get("just_rejected"))})
    else:
        hit = (bool(t3) and bool(stats.get("just_rejected"))) or \
              (bool(t3f) and bool(stats.get("just_failed")))
        detail.append({"trigger": "T3", "state": "fired" if hit else "below",
                       "threshold": {"reject": bool(t3), "failure": bool(t3f)},
                       "observed": {"reject": bool(stats.get("just_rejected")),
                                    "failure": bool(stats.get("just_failed"))}})

    # T4 artifact churn：pending 的写使某个"看过"的版本作废
    t4 = sp.get("reset_on_artifact_churn")
    if not t4:
        detail.append({"trigger": "T4", "state": "disabled",
                       "threshold": None, "observed": bool(stats.get("stale_changed"))})
    else:
        detail.append({"trigger": "T4", "state": "fired" if stats.get("stale_changed") else "below",
                       "threshold": True, "observed": bool(stats.get("stale_changed"))})

    # T5 步数将尽
    add("T5", sp.get("min_steps_remaining"), stats.get("steps_remaining"),
        lambda v: v <= sp.get("min_steps_remaining"))

    fired_trigger = None
    for d in detail:
        if d["state"] == "fired":
            fired_trigger = d
            break
    if fired_trigger is None:
        return False, None, detail
    reason = "%s: %s vs %s" % (fired_trigger["trigger"],
                               fired_trigger["observed"], fired_trigger["threshold"])
    return True, reason, detail


# ---------------- 渲染（state segment 的话术） ----------------

def render_delta(d):
    op = d.get("op")
    if op == "read":
        return "[+read] %s@sha256:%s" % (d.get("path"), s8(d.get("sha")))
    if op == "write":
        return "[+write] %s@sha256:%s" % (d.get("path"), s8(d.get("sha")))
    if op == "cmd":
        return "[+cmd] %s -> %s" % (d.get("cmd"), "ok" if d.get("ok") else "FAIL")
    if op == "reject":
        return "[+reject] problems: " + "; ".join(d.get("problems") or [])
    if op == "fail":
        return "[+fail] %s %s" % (d.get("kind"), d.get("note") or "")
    return "[+%s]" % op


def visible_stale(snapshot):
    """**展示规则**：stale 里哪些路径要写进文本。

    规则：只写"当前不在 seen 里"的 stale 路径 —— 已经重读过的路径不该再被标成 stale，
    否则同一份文本会同时说"内容就在下面"和"内容已失效"，自相矛盾。

    ★ 它被 render 与**校验器**共用：展示规则必须是**具名的单一事实源**，
      否则校验器只能靠猜（这正是「renderer 不得私自生成解释性事实」的第一条执行条款）。
    """
    seen = snapshot.get("seen") or {}
    return [p for p in (snapshot.get("stale") or []) if p not in seen]


def render_snapshot(snapshot):
    """Snapshot 的文本渲染：**只讲状态**，逐字节是 snapshot 的函数。

    ★ V4 发现的硬约束（2026-09-25）：snapshot 必须是**段内冻结**的字节串，
      否则段内 append-only 不成立。因此"哪些内容还在上下文里"这类**会随窗口滑动变化**
      的断言**不允许**出现在 snapshot 里 —— 它属于尾部窗口（见 render_tail_hint）。
      v1 把这种可见性断言写在 ④ 里（而 ④ 每步重写）时看不出问题，一旦要求 append-only
      就会立刻暴露。
    """
    lines = ["[State Snapshot] epoch=%d" % int(snapshot.get("epoch") or 0)]
    seen = snapshot.get("seen") or {}
    if seen:
        lines.append("read (whether the content is still visible is stated by the tail hint below): "
                     + ", ".join("%s@sha256:%s" % (k, s8(v))
                                 for k, v in sorted(seen.items())))
    written = snapshot.get("written") or {}
    if written:
        lines.append("written: " + ", ".join("%s@sha256:%s" % (k, s8(v))
                                             for k, v in sorted(written.items())))
    stale = visible_stale(snapshot)
    if stale:
        lines.append("stale (changed AFTER you read it; old content is NOT valid any more, "
                     "re-read if you need it): " + ", ".join(stale))
    if snapshot.get("last_command") is not None:
        lines.append("last command: %s (%s)" % (snapshot.get("last_command"),
                                                "ok" if snapshot.get("last_command_ok") else "FAILED"))
    lines.append("commands run: %d   failed actions: %d" % (snapshot.get("commands") or 0,
                                                            snapshot.get("failed") or 0))
    if snapshot.get("last_failure"):
        lines.append("last failure (kept regardless of window): "
                     + json.dumps(snapshot["last_failure"], ensure_ascii=False, sort_keys=True))
    if snapshot.get("unresolved"):
        lines.append("unresolved issues: " + "; ".join(snapshot["unresolved"]))
    lines.append("evidence: " + str(snapshot.get("evidence")))
    return "\n".join(lines)


def render_tail_hint(seen, visible_paths=None, step=None, max_steps=None):
    """尾部窗口的可见性提示，返回 (text, claims)。

    ★ 它属于**动态区**（每步可变），所以放在尾巴那一侧，不进 state segment。
    claims = 被声称"内容就在下面"的路径集合，由 grounding_errors 机检。
    v1 的默认行为是把 seen 全当可见 —— 那种实现会在这里被抓住。
    """
    visible = set(visible_paths or [])
    in_ctx = {k: v for k, v in sorted((seen or {}).items()) if k in visible}
    out_ctx = {k: v for k, v in sorted((seen or {}).items()) if k not in visible}
    lines = []
    # ★ step 只能进动态区（C1）：它是每步变化的，写进段首冻结文本会让段内 append-only 当场失效。
    if step is not None:
        lines.append("step: %s/%s" % (step, max_steps if max_steps else "?"))
    if in_ctx:
        lines.append("content already in the context below (no need to re-read): "
                     + ", ".join("%s@sha256:%s" % (k, s8(v)) for k, v in in_ctx.items()))
    if out_ctx:
        lines.append("read earlier but content NO LONGER in context (re-read if needed): "
                     + ", ".join("%s@sha256:%s" % (k, s8(v)) for k, v in out_ctx.items()))
    return "\n".join(lines), sorted(in_ctx)


def visible_from_tail(tail_pairs):
    """尾部窗口里"内容真的还在"的路径 -> 该版本 sha（后出现的覆盖先出现的）。"""
    vis = {}
    for p in tail_pairs or []:
        if p.get("kind") == "read_file" and p.get("ok") and p.get("path"):
            vis[p["path"]] = p.get("content_sha256")
    return vis


def grounding_errors(claims, tail_paths):
    """机检：声称"内容就在下面、不必重读"的路径必须真的在窗口里。"""
    return sorted(set(claims) - set(tail_paths))


def _seg_tokens(snap_text, deltas):
    return _tok(snap_text) + sum(_tok(render_delta(d)) for d in deltas)


def _stats(snapshot, deltas, pending, pair, snap_text):
    d = pending[0] if pending else None
    seen = snapshot.get("seen") or {}
    stale_changed = bool(d and d.get("op") == "write" and d.get("path") in seen
                         and seen.get(d.get("path")) != d.get("sha"))
    return {
        "segment_tokens": _seg_tokens(snap_text, list(deltas) + list(pending)),
        "delta_count": len(deltas) + len(pending),
        "just_rejected": pair.get("kind") == "submit_rejected",
        "just_failed": pair.get("ok") is False,
        "stale_changed": stale_changed,
        "steps_remaining": None,
    }


# ---------------- 段构建与指标 ----------------

def build_segments(pairs, policy, declared=None, evidence=UNKNOWN, tail_max_items=4):
    """把事件流切成 epoch 段，逐步做 V3 对账，并收集指标所需的原始计数。

    注意：reset 在**接纳下一对之前**判定，因此每一段（含被封闭的段）都严格小于
    segment_token_budget —— 这是 V1 可验证的定量边界，而不是感觉上的"有界"。
    """
    pairs = list(pairs or [])
    state = empty_state(0, evidence, declared)
    snapshot = dict(state)
    deltas = []
    epoch = 0
    seg_start = 0
    prev_seq = None
    prev_epoch = None
    calls = []
    segments = []
    reconciliations = []
    append_flags = []
    prefix_resets = 0
    boundary_resets = 0
    reset_storm = 0
    grounding = 0
    dropped_total = 0
    dropped_detail = []
    open_reason = None

    for k, pair in enumerate(pairs):
        # A. 第 k 次调用看到的内容（只读，不改状态）
        tail = pairs[max(0, k - tail_max_items):k]
        vis = visible_from_tail(tail)
        # snapshot 只讲状态；"什么还在上下文里"属于尾部窗口的属性（V4 结论）
        snap_text = render_snapshot(snapshot)
        _, claims = render_tail_hint(snapshot.get("seen") or {}, set(vis))
        seq = [snap_text] + [render_delta(d) for d in deltas]
        append_only = None
        epoch_changed = prev_epoch is not None and epoch != prev_epoch
        if prev_seq is not None:
            append_only = (prev_seq == seq[:len(prev_seq)])
            append_flags.append(append_only)
            if not append_only:
                prefix_resets += 1
                if epoch_changed:
                    boundary_resets += 1
        grounding += len(grounding_errors(claims, set(vis)))
        calls.append({
            "call": k, "epoch": epoch, "epoch_changed": bool(epoch_changed),
            "segment_deltas": len(deltas), "segment_tokens": _seg_tokens(snap_text, deltas),
            "append_only": append_only,
            "grounding_errors": grounding_errors(claims, set(vis)),
            "snapshot_digest": canonical_digest(snapshot),
            "reset_after": None, "rederive_after_apply": None,
        })
        prev_seq = seq
        prev_epoch = epoch

        # B. 接纳这一对之前，是否需要封段（唯一合法的压缩点）
        d = delta_of(pair)
        pending = [d] if d else []
        stats = _stats(snapshot, deltas, pending, pair, snap_text)
        fired, reason, detail = should_reset(stats, policy)
        if fired:
            facts_before = facts_snapshot(state)
            # ★ state 已经是逐步累积的结果（步骤 C 每次 fold）。这里**绝不能**再 fold 一次 deltas，
            #   否则 commands/failed 会被重复计数 —— V3 对账就是用来抓这个的。
            if not deltas:
                reset_storm += 1
            epoch += 1
            state = dict(state)
            state["epoch"] = epoch
            facts_after = facts_snapshot(state)
            dropped = [f for f in REQUIRED_FACTS
                       if _nonempty(facts_before.get(f)) and not _nonempty(facts_after.get(f))]
            dropped_total += len(dropped)
            if dropped:
                dropped_detail.append({"epoch": epoch - 1, "facts": dropped})
            segments.append({"epoch": epoch - 1, "start": seg_start, "end": k - 1,
                             "reset_reason": reason, "detail": detail,
                             "deltas": len(deltas),
                             "tokens": _seg_tokens(snap_text, deltas),
                             "dropped_facts": dropped})
            deltas = []
            snapshot = dict(state)
            seg_start = k
            open_reason = reason
            calls[-1]["reset_after"] = reason

        # C. 应用这一对（段内只追加）
        if d:
            state = fold_state(state, [d])
            deltas.append(d)

        # D. V3 对账：增量链（snapshot + deltas）必须等于全量重算
        full = snapshot_of(pairs[:k + 1], declared, epoch, evidence)
        inc = fold_state(snapshot, deltas)
        match = canonical_digest(inc) == canonical_digest(full)
        reconciliations.append({"after_pair": k, "match": match,
                                "incremental": canonical_digest(inc),
                                "full": canonical_digest(full)})
        calls[-1]["rederive_after_apply"] = match

    if deltas or not segments:
        segments.append({"epoch": epoch, "start": seg_start, "end": len(pairs) - 1,
                         "reset_reason": None, "detail": [], "deltas": len(deltas),
                         "tokens": _seg_tokens(render_snapshot(snapshot), deltas),
                         "dropped_facts": []})

    # 当前**开放段**（renderer 的唯一状态来源）。
    # ★ 只暴露 snapshot + deltas：**不**暴露折叠后的完整状态 —— 那会诱导 renderer
    #   把"完整状态"当成一条大消息渲染，等于把 C2 悄悄绕过。
    open_segment = {"epoch": epoch, "snapshot": dict(snapshot),
                    "deltas": list(deltas), "reset_reason": open_reason}

    return {
        "open_segment": open_segment,
        "pairs": pairs, "calls": calls, "segments": segments,
        "reconciliations": reconciliations, "append_flags": append_flags,
        "prefix_resets": prefix_resets, "boundary_resets": boundary_resets,
        "reset_storm_steps": reset_storm,
        "state_grounding_errors": grounding,
        "dropped_facts_after_reset": dropped_total,
        "dropped_facts_detail": dropped_detail,
        "final_state": state, "policy": policy,
    }


def current_segment(pairs, policy, declared=None, evidence=UNKNOWN, tail_max_items=4):
    """当前开放段 = renderer 的唯一状态来源（纯函数）。"""
    rep = build_segments(pairs, policy, declared=declared, evidence=evidence,
                         tail_max_items=tail_max_items)
    seg = rep["open_segment"]
    return {"epoch": seg["epoch"], "snapshot": dict(seg["snapshot"]),
            "deltas": list(seg["deltas"]), "reset_reason": seg["reset_reason"]}


def is_progress(pair):
    return pair.get("kind") in PROGRESS_KINDS and pair.get("ok") is True


def summarize(report):
    """11 个指标分开报，**不给综合分**。没有分母的指标一律 unknown，绝不写 0。"""
    calls = report["calls"]
    segs = [s for s in report["segments"] if s.get("reset_reason")]
    resets = report["prefix_resets"]
    actions = len(calls)
    progress = sum(1 for p in report["pairs"] if is_progress(p))
    seg_tokens_total = sum(c["segment_tokens"] for c in calls)

    def per(total):
        return UNKNOWN if resets == 0 else round(float(total) / resets, 3)

    flags = [f for f in report["append_flags"] if f is not None]
    ratio = UNKNOWN if not flags else round(sum(1 for f in flags if f) / float(len(flags)), 4)
    max_seg = max([c["segment_tokens"] for c in calls] or [0])
    return {
        "prefix_resets": resets,
        "actions_per_prefix_reset": per(actions),
        "progress_events_per_prefix_reset": per(progress),
        "tokens_per_prefix_reset": per(seg_tokens_total),
        "max_segment_tokens": max_seg,
        "dynamic_suffix_tokens": UNKNOWN,
        "prefix_promise_kept": UNKNOWN,
        "segment_append_only_ratio": ratio,
        "snapshot_rederive_match": all(r["match"] for r in report["reconciliations"]),
        "dropped_facts_after_reset": report["dropped_facts_after_reset"],
        "state_grounding_errors": report["state_grounding_errors"],
        "_counters": {
            "calls": actions, "epoch_resets": len(segs),
            "boundary_resets": report["boundary_resets"],
            "reset_storm_steps": report["reset_storm_steps"],
            "progress_events": progress,
            "per_reset_metrics_unknown": resets == 0,
        },
    }
