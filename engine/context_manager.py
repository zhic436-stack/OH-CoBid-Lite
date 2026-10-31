"""context_manager.py —— 1-1 Context Manager

**确定性构造，无模型、无摘要、无外部调用。** 它只做一件事：
把"下一步要发给 Worker 的 messages"按 pack 的不同版本装配出来。

两套装配：
  `legacy-full-history@1`  —— **逐字节复刻** 0-2 之前 worker_runtime 的构造方式
                         （system + brief + 全部历史 (assistant, user) 对）
  `layered-context@2`      —— ①②③ 稳定前缀 + ④ 程序状态 + ⑤ 观察尾部 + ⑥ 工件引用 + ⑦ 黑名单

七层（顺序固定；位置一变，供应商前缀缓存全废）：

  ① Immutable Prefix      系统协议文本（跨 role / 跨 family 可共享）
  ② Role / Family Prefix  角色与 family 适配（**v1 留空但留位**）；family 段必须独立（I7）
  ③ Task Context Pack     本任务真正需要的事实（单任务恒定、只读）
  ④ Working State         程序维护的结构化状态（每步变、有界）
  ⑤ Observation Tail      最近若干 (action, observation) 原文 + 更早条目降级为引用
  ⑥ Artifact References   路径 + sha256 + 状态（**版本变化即 seen 失效**）
  ⑦ Never Repeat          黑名单：不进任何消息

**红线**：
  - 不减少探索权限：不设 read/action 数量上限，只改"历史怎么表示"。
  - 不做 LLM 摘要。
  - ④⑤ 每 Agent 独立，绝不跨 Agent 复用。
"""

import hashlib
import json
import os
import sys

import context_pack as cp

LAYERS = ("immutable_prefix", "role_family_prefix", "task_context_pack",
          "working_state", "observation_tail", "artifact_references", "never_repeat")

# ⑦ 黑名单：这些东西永远不进 Worker 上下文
NEVER_REPEAT = (
    "完整 event log",
    "全量历史 action/observation 原文",
    "已写入文件且可重新读取的代码正文",
    "其他 Critic 的盲审意见",
    "与当前 task 无关的 Plan 内容",
    "全公司 memory（Company/Role/Family/Agent 四层都不进）",
)

DEFAULT_POLICY = {"observation_tail": {"estimated_token_budget": 2000, "max_items": 6},
                  # ★ 1-5 Reset Reachability Repair：
                  #   production 默认**明确关闭** reset（`enabled: false`）——
                  #   "关闭"必须是一个**配置决定**，而不是"字段缺失碰巧不触发"。
                  #   三态语义（见 epoch_state.reset_reachability）：
                  #     enabled=false → 触发态 disabled（明确关闭）
                  #     enabled=true  → 按阈值判 fired/below
                  #     缺省          → threshold_unknown（保留 0-1B「阈值未知」不变式）
                  "state_segment": {"enabled": False}}
DEFAULT_POLICY_PATH = "context_policy.json"

# loader 允许从 context_policy.json 带进 effective policy 的 state_segment 键。
# ★ 单一事实源在 epoch_state（reset 语义的拥有者），此处只做 lazy 引用，不另抄一份。
def _state_segment_keys():
    import epoch_state as _es
    return _es.STATE_SEGMENT_BOOL_KEYS, _es.STATE_SEGMENT_INT_KEYS


def _load_state_segment(doc, pol, warnings):
    """把 `state_segment` 从 policy 文件带进 effective policy（带校验）。

    **只做接线与校验**，不选择任何阈值：文件里没有的键就不出现。
    非法值 → 记 warning 并**忽略该键**（不静默应用半截配置，也不假装它是默认值）。
    """
    bool_keys, int_keys = _state_segment_keys()
    seg = doc.get("state_segment")
    if seg is None:
        return
    if not isinstance(seg, dict):
        warnings.append("state_segment 不是对象，已忽略：" + repr(seg)[:80])
        return
    out = dict(pol.get("state_segment") or {})
    unknown = []
    for k, v in seg.items():
        if str(k).startswith("_"):
            continue                                    # 注释键，静默接受
        if k in bool_keys:
            if isinstance(v, bool):
                out[k] = v
            else:
                warnings.append("state_segment.%s 不是 bool，已忽略：%r" % (k, v))
        elif k in int_keys:
            if isinstance(v, int) and not isinstance(v, bool) and v > 0:
                out[k] = int(v)
            else:
                warnings.append("state_segment.%s 不是正 int，已忽略：%r" % (k, v))
        else:
            unknown.append(k)
    if unknown:
        warnings.append("state_segment 含未识别键（已忽略）：" + ", ".join(sorted(unknown)))
    pol["state_segment"] = out


def load_policy(path=None):
    p = path or DEFAULT_POLICY_PATH
    pol = json.loads(json.dumps(DEFAULT_POLICY))
    src = None
    warnings = []
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                doc = json.load(f)
            src = os.path.abspath(p)
            tail = doc.get("observation_tail") or {}
            for k in ("estimated_token_budget", "max_items"):
                if isinstance(tail.get(k), int) and tail[k] > 0:
                    pol["observation_tail"][k] = int(tail[k])
            _load_state_segment(doc, pol, warnings)
        except Exception as e:
            warnings.append("context_policy 不可读，用内置起始值：" + repr(e)[:100])
    else:
        warnings.append("没有 context_policy.json，用内置起始值（provisional）：" + os.path.abspath(p))
    pol["_source"] = src
    pol["_warnings"] = warnings
    return pol


def effective_policy_digest(policy=None):
    """effective policy 的 canonical 摘要（**审计用**，可序列化核对）。

    ★ 它与 prompt semantics 是两件事：policy_digest 只说明"当时生效的是哪份配置"，
      不证明 prompt 语义相同；memo 安全以实际 messages 为准（见 1-5 的 F 项碰撞对照）。
    """
    import hashlib
    pol = load_policy() if policy is None else policy
    body = json.dumps(pol, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def estimate_tokens(text):
    """**估算**，不是精确 tokenizer。

    CJK 记 1 token/字，其余按 4 字符/token。**任何地方都不许把它当成精确 token 数**，
    所以字段名一律带 estimated_。
    """
    if not text:
        return 0
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other = len(text) - cjk
    return cjk + (other + 3) // 4


def _sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _sha_role(role, content):
    """角色感知的消息指纹。

    ★ 2026-09-25 裁定：**前缀不变量只能定义在 (role, content) 消息序列上，
      不能定义在"拼接后的正文"上**——Chat API 的 role 与消息边界由 provider 的
      chat template 序列化，其 token 形态我们无法观测（见 1-1-v2-design.md §11.0）。
      仅哈希 content 会把 system/user 的同文本误判成同一条消息。
    v1 的 prefix_hashes（仅 content）**保持不动**，用于历史逐字节复现。
    """
    return hashlib.sha256(((role or "") + "\x00" + (content or "")).encode("utf-8")).hexdigest()


# ---------------- ④ 状态推导（纯程序，无模型） ----------------

def derive_state(pairs):
    """从已经有结构字段的 (action, observation) 对推出 Working State。

    ★ **artifact 版本失效语义**：文件被写过之后，之前"看过"的那一版立即作废——
      "模型看过 v2" 绝不能被解释成 "模型知道 v3"。
    """
    seen = {}          # path -> sha256（模型看过的内容）
    written = {}       # path -> sha256（程序写出的内容）
    stale = []
    commands = 0
    failed = 0
    last_cmd = None
    for p in pairs or []:
        kind = p.get("kind")
        ok = p.get("ok")
        path = p.get("path")
        if ok is False:
            failed += 1
        if kind == "read_file" and ok:
            if path:
                seen[path] = p.get("content_sha256")
        elif kind == "write_file" and ok:
            if path:
                written[path] = p.get("sha256")
        elif kind == "run_command" and ok:
            commands += 1
            if p.get("command"):
                last_cmd = str(p.get("command"))[:160]
    for path, sha in sorted(list(seen.items())):
        if path in written and written[path] != sha:
            seen.pop(path, None)
            stale.append(path)
    return {"seen": seen, "written": written, "stale": sorted(stale),
            "commands": commands, "failed": failed, "last_command": last_cmd}


def render_state(state, step=None, max_steps=None, visible_paths=None):
    """[4] Working State.

    只对"内容就在上下文里"的文件说 no need to re-read；已经滑出窗口的不算——
    否则就是在告诉模型别去读它根本看不见的东西。那些文件进 [6] 并被明确标出。
    """
    visible = set(visible_paths) if visible_paths is not None else set(state["seen"])
    lines = ["[Working State]"]
    if step is not None:
        lines.append("step: %s/%s" % (step, max_steps if max_steps else "?"))
    in_ctx = {k: v for k, v in sorted(state["seen"].items()) if k in visible}
    if in_ctx:
        lines.append("content already in the context below (no need to re-read): "
                     + ", ".join("%s@sha256:%s" % (k, str(v)[:8]) for k, v in in_ctx.items()))
    if state["written"]:
        lines.append("written: "
                     + ", ".join("%s@sha256:%s" % (k, str(v)[:8])
                                 for k, v in sorted(state["written"].items())))
    if state["stale"]:
        lines.append("stale (file changed AFTER you read it; its old content is NOT valid "
                     "any more, re-read if you need it): " + ", ".join(state["stale"]))
    if state["last_command"]:
        lines.append("last command: " + state["last_command"])
    lines.append("commands run: %d   failed actions: %d" % (state["commands"], state["failed"]))
    return "\n".join(lines)


def render_artifacts(state, limit=12, visible_paths=None):
    """[6] Artifact References：只放"正文已经不在上下文里"的东西。

    正文仍在 [5] 里的文件不在这里重复——同一份 sha 在 [4] 和 [6] 各写一遍纯属浪费。
    """
    visible = set(visible_paths) if visible_paths is not None else set(state["seen"])
    refs = []
    for path, sha in sorted(state["written"].items()):
        refs.append("%s  sha256=%s  (written by you)" % (path, str(sha)[:12]))
    for path, sha in sorted(state["seen"].items()):
        if path in visible:
            continue
        refs.append("%s  sha256=%s  (read earlier; content NO LONGER in context, re-read if needed)" % (path, str(sha)[:12]))
    for path in state["stale"]:
        refs.append("%s  (STALE: changed after you read it, must re-read)" % path)
    if not refs:
        return None
    body = refs[:limit]
    if len(refs) > limit:
        body.append("... +%d more" % (len(refs) - limit))
    return "[Artifact References]\n" + "\n".join(body)


# ---------------- L3 / @3 renderer（契约见 1-1-v3-L3-renderer-contract.md） ----------------

RENDERER_ID_V3 = "epoch-segment-v1"


def _es():
    """局部取 epoch_state：避免 context_manager <-> epoch_state 的循环导入。"""
    import epoch_state
    return epoch_state


class RendererContractError(RuntimeError):
    """renderer 违反冻结契约（C1-C5）。"""


def render_epoch_segment(ctx):
    """@3 renderer：把 EpochContext 渲染成 (messages, meta)。

       C1 稳定区只来自 immutable prefix + task context；tail / step / 时间 / run_id 一律不得进入。
       C2 delta 只以**段内追加的最小差分**出现，绝不展开成历史正文（因此本函数**看不见 pairs**）。
       C3 reset 后旧段冻结、新段重建 —— 只渲染当前 epoch 的 deltas，绝不往旧段追加。
       C4 meta 必须同时声明 pack 与 renderer。
       C5 **只读视图**：不修改入参、不删除事实、无裁决权（事实由 epoch_state 决定）。

    ★ 它只接收 EpochContext —— 这是 C2 能被机检的前提：看不见完整历史，就无法把它渲染成正文。
    """
    es = _es()
    if not isinstance(ctx, dict):
        raise RendererContractError("EpochContext 必须是 dict")
    decl = cp._as_decl(ctx.get("pack") or cp.legacy())
    if cp.component(decl) != cp.component(cp.make(cp.LAYERED_ID, cp.LAYERED_V3)):
        raise RendererContractError(
            "epoch-segment-v1 只服务 layered-context@3，收到 " + cp.component(decl))
    stable = ctx.get("stable") or {}
    state = ctx.get("state") or {}
    snapshot = state.get("snapshot")
    if not isinstance(snapshot, dict):
        raise RendererContractError("EpochContext.state.snapshot 缺失")
    bad = es.missing_required_facts(snapshot)
    if bad:
        raise RendererContractError("snapshot 必含集不合法：" + ", ".join(bad))
    deltas = list(state.get("deltas") or [])
    tail = list(ctx.get("tail") or [])
    epoch = int(state.get("epoch") or 0)

    messages = [{"role": "system", "content": stable.get("system_text") or ""}]
    layout = [{"i": 0, "layer": "immutable_prefix", "role": "system"}]
    if stable.get("role_prefix") or stable.get("family_prefix"):        # ②（与 @2 保持同一行为：空则不出）
        messages.append({"role": "system",
                         "content": ((stable.get("role_prefix") or "")
                                     + (stable.get("family_prefix") or "")).strip()})
        layout.append({"i": len(messages) - 1, "layer": "role_family_prefix", "role": "system"})
    messages.append({"role": "user", "content": stable.get("task_text") or ""})
    layout.append({"i": len(messages) - 1, "layer": "task_context_pack", "role": "user"})

    # State Segment：段首冻结 snapshot 一条 + 段内 append-only deltas（段内**不再改写**任何字节）
    snap_text = es.render_snapshot(snapshot)
    messages.append({"role": "user", "content": "[State Segment] epoch=%d\n%s" % (epoch, snap_text)})
    layout.append({"i": len(messages) - 1, "layer": "state_snapshot", "role": "user"})
    for d in deltas:
        messages.append({"role": "user", "content": es.render_delta(d)})
        layout.append({"i": len(messages) - 1, "layer": "state_delta", "role": "user"})

    # 动态区：tail hint（含 step）+ recency-first 观察对
    visible = es.visible_from_tail(tail)
    hint, claims = es.render_tail_hint(snapshot.get("seen") or {}, set(visible),
                                       step=ctx.get("step"),
                                       max_steps=(ctx.get("bounds") or {}).get("max_steps"))
    if hint:
        messages.append({"role": "user", "content": hint})
        layout.append({"i": len(messages) - 1, "layer": "tail_hint", "role": "user"})
    for p in tail:
        messages.append({"role": "assistant", "content": p.get("assistant") or ""})
        layout.append({"i": len(messages) - 1, "layer": "observation_tail", "role": "assistant"})
        messages.append({"role": "user", "content": p.get("user") or ""})
        layout.append({"i": len(messages) - 1, "layer": "observation_tail", "role": "user"})

    names = []
    for e in layout:
        if e["layer"] not in names:
            names.append(e["layer"])
    return messages, {
        "pack": cp.component(decl),
        "renderer": RENDERER_ID_V3,
        "layout": layout,
        "layer_names": names,
        "epoch": epoch,
        "reset_reason": state.get("reset_reason"),
        "state_segment": {"deltas": len(deltas)},
        "tail_claims": claims,
    }


# ---------------- ⑤ 尾部窗口 ----------------

def select_tail(pairs, policy):
    """尾部窗口选择。返回 (keep_sorted, dropped_sorted, mandatory_set)。

    规则（可机检、无模型）：
      1. 总是保留最后一条 observation（模型下一步的直接输入）
      2. 总是保留**最后一次失败**（错误信息不能因为窗口滑走而消失）
      3. 其余按 max_items 取最近若干条
      4. 再用 estimated_token_budget 从**最旧的可选条目**开始丢
    ★ 1 与 2 是 mandatory：即使超出 W 也保留（W 只约束可选条目）。
    """
    n = len(pairs or [])
    if n == 0:
        return [], [], set()
    # mandatory = 最后一条 + 最后一次失败。
    # ★ 必须在"按 max_items 扩窗口"【之前】取，否则 mandatory 会把整个窗口吞进去，
    #   optional 恒为空、estimated_token_budget 变成死开关。
    keep = {n - 1}
    for i in range(n - 1, -1, -1):
        if pairs[i].get("ok") is False:
            keep.add(i)
            break
    mandatory = set(keep)
    cfg = (policy or {}).get("observation_tail") or {}
    max_items = cfg.get("max_items")
    if isinstance(max_items, int) and max_items > 0:
        keep |= set(range(max(0, n - max_items), n))
    budget = cfg.get("estimated_token_budget")

    def cost(idxs):
        total = 0
        for i in idxs:
            total += estimate_tokens(pairs[i].get("assistant"))
            total += estimate_tokens(pairs[i].get("user"))
        return total

    if isinstance(budget, int) and budget > 0:
        optional = sorted(i for i in keep if i not in mandatory)
        while optional and cost(keep) > budget:
            keep.discard(optional.pop(0))
    return sorted(keep), sorted(set(range(n)) - keep), mandatory


def tail_tokens(pairs, idxs):
    return sum(estimate_tokens(pairs[i].get("assistant")) + estimate_tokens(pairs[i].get("user"))
               for i in idxs)


# ---------------- 装配 ----------------

def build_messages(*, pack, system_text, task_text, pairs, step=None, max_steps=None,
                   policy=None, role_prefix="", family_prefix=""):
    """返回 (messages, meta)。**纯函数、确定性、无模型调用。**"""
    pairs = list(pairs or [])
    decl = pack if isinstance(pack, dict) else cp.legacy()
    cp.resolve(decl)                      # 拿不到实现就直接抛（不允许 fallback）
    meta = {"pack": cp.component(decl), "layers": [], "kept_pairs": [], "dropped_pairs": [],
            "mandatory_pairs": [], "estimated_tail_tokens": 0,
            "role_family_prefix_present": bool(role_prefix or family_prefix)}
    if cp.is_legacy(decl):
        # ★ 逐字节复刻 0-2 之前的构造：system + brief + 全部历史对
        messages = [{"role": "system", "content": system_text},
                    {"role": "user", "content": task_text}]
        for p in pairs:
            messages.append({"role": "assistant", "content": p.get("assistant") or ""})
            messages.append({"role": "user", "content": p.get("user") or ""})
        meta["layers"] = ["immutable_prefix", "task_context_pack", "observation_tail"]
        # layout = 装配器自己记的「第 i 条消息属于哪一层」，供指标层判定稳定区边界；
        # ★ 只加字段，不改 messages —— 旧 run 的 prompt_prefix_hashes 必须仍能逐字节复现。
        meta["layout"] = sorted(
            [{"i": 0, "layer": "immutable_prefix", "role": "system"},
             {"i": 1, "layer": "task_context_pack", "role": "user"}]
            + [{"i": 2 + 2 * j, "layer": "observation_tail", "role": "assistant", "pair": j}
               for j in range(len(pairs))]
            + [{"i": 3 + 2 * j, "layer": "observation_tail", "role": "user", "pair": j}
               for j in range(len(pairs))],
            key=lambda e: e["i"])
        meta["kept_pairs"] = list(range(len(pairs)))
        meta["estimated_tail_tokens"] = tail_tokens(pairs, list(range(len(pairs))))
        return _finish(messages, meta)

    if cp.component(decl) == cp.component(cp.make(cp.LAYERED_ID, cp.LAYERED_V3)):
        # ---- L3 / @3：装配器（可见 pairs）→ renderer（只准见 EpochContext）----
        # ★ 一致性门：pack 注册的 renderer 必须等于实现自报的 renderer，否则就是「标签与实现不符」。
        reg = cp.renderer(decl)
        if reg != RENDERER_ID_V3:
            raise RendererContractError(
                "pack " + cp.component(decl) + " 注册的 renderer=" + repr(reg)
                + "，实现自报=" + repr(RENDERER_ID_V3) + " ⇒ 拒绝装配（禁止标签与实现不符）。")
        pol = policy if policy is not None else load_policy()
        keep, dropped, mandatory = select_tail(pairs, pol)
        seg = _es().current_segment(pairs, pol)
        ctx = {"pack": decl,
               "stable": {"system_text": system_text, "task_text": task_text,
                          "role_prefix": role_prefix, "family_prefix": family_prefix},
               "state": seg,
               "tail": [pairs[i] for i in keep],
               "step": step, "bounds": {"max_steps": max_steps}}
        messages, rmeta = render_epoch_segment(ctx)
        meta.update(rmeta)
        meta["layers"] = rmeta["layer_names"]
        meta["kept_pairs"] = keep
        meta["dropped_pairs"] = dropped
        meta["mandatory_pairs"] = sorted(mandatory)
        meta["estimated_tail_tokens"] = tail_tokens(pairs, keep)
        meta["estimated_dropped_tokens"] = tail_tokens(pairs, dropped)
        meta["state"] = {"epoch": seg["epoch"], "deltas": len(seg["deltas"])}
        return _finish(messages, meta)

    pol = policy if policy is not None else load_policy()
    state = derive_state(pairs)
    keep, dropped, mandatory = select_tail(pairs, pol)

    messages = [{"role": "system", "content": system_text}]              # ①
    layout = [{"i": 0, "layer": "immutable_prefix", "role": "system"}]
    if role_prefix or family_prefix:                                     # ②（v1 留空）
        messages.append({"role": "system", "content": (role_prefix + family_prefix).strip()})
        layout.append({"i": len(messages) - 1, "layer": "role_family_prefix", "role": "system"})
    messages.append({"role": "user", "content": task_text})              # ③
    layout.append({"i": len(messages) - 1, "layer": "task_context_pack", "role": "user"})
    # [5] 决定"哪些正文此刻真的在上下文里"，[4][6] 必须与它对齐
    visible_paths = {pairs[i].get("path") for i in keep
                     if pairs[i].get("kind") == "read_file" and pairs[i].get("ok")}
    messages.append({"role": "user",
                     "content": render_state(state, step, max_steps, visible_paths)})
    layout.append({"i": len(messages) - 1, "layer": "working_state", "role": "user"})
    refs = render_artifacts(state, visible_paths=visible_paths)
    if refs:
        messages.append({"role": "user", "content": refs})
        layout.append({"i": len(messages) - 1, "layer": "artifact_references", "role": "user"})
    for i in keep:                                                       # ⑤
        messages.append({"role": "assistant", "content": pairs[i].get("assistant") or ""})
        layout.append({"i": len(messages) - 1, "layer": "observation_tail",
                       "role": "assistant", "pair": i})
        messages.append({"role": "user", "content": pairs[i].get("user") or ""})
        layout.append({"i": len(messages) - 1, "layer": "observation_tail",
                       "role": "user", "pair": i})

    meta["layout"] = layout
    meta["layers"] = ["immutable_prefix", "task_context_pack", "working_state",
                      "observation_tail"] + (["role_family_prefix"] if role_prefix or family_prefix else []) \
                     + (["artifact_references"] if refs else [])
    meta["kept_pairs"] = keep
    meta["dropped_pairs"] = dropped
    meta["mandatory_pairs"] = sorted(mandatory)
    meta["estimated_tail_tokens"] = tail_tokens(pairs, keep)
    meta["estimated_dropped_tokens"] = tail_tokens(pairs, dropped)
    meta["state"] = state
    return _finish(messages, meta)


def _main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="1-1 Context Manager（只读工具 + 零成本 dry-run）")
    ap.add_argument("cmd", choices=["dry-run"])
    ap.add_argument("--log-dir", required=True)
    ap.add_argument("--prefix-tokens", type=int, required=True,
                    help="第 1 次调用实测的 prompt_tokens，用来锚定估算")
    ap.add_argument("--policy", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    pol = load_policy(args.policy or None)
    try:
        res = dry_run_curves(args.log_dir, args.prefix_tokens, policy=pol)
    except ReplayFidelityError as e:
        # I9：宁可不出数，也不出不可信的数
        print("[拒绝] " + str(e))
        return 3
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    print("DRY-RUN PROMPT CURVES (estimated, 0 次模型调用)")
    print("=" * 52)
    print("pairs replayed: %d   prefix anchor: %d" % (res["pairs"], res["prefix_tokens"]))
    for name in ("legacy", "layered"):
        c = res["pack"][name]
        print("")
        print(name + ":")
        print("  " + " -> ".join(str(x) for x in c))
        print("  total=%d  last=%d  first=%d" % (sum(c), c[-1], c[0]))
    lc, ly = res["pack"]["legacy"], res["pack"]["layered"]
    print("")
    print("total input: legacy=%d  layered=%d  delta=%+d (%.1f%%)"
          % (sum(lc), sum(ly), sum(ly) - sum(lc),
             100.0 * (sum(ly) - sum(lc)) / max(sum(lc), 1)))
    return 0


def _finish(messages, meta):
    meta["message_count"] = len(messages)
    meta["estimated_prompt_tokens"] = sum(estimate_tokens(m.get("content")) for m in messages)
    meta["prefix_hashes"] = [_sha(m.get("content")) for m in messages]
    meta["prefix_hashes_role_aware"] = [_sha_role(m.get("role"), m.get("content")) for m in messages]
    lay = meta.get("layout")
    if lay is not None and len(lay) != len(messages):
        # 静默错位的 layout 会让"稳定区边界"整条指标失真 —— 宁可直接炸
        raise ValueError("layout 与 messages 长度不一致：%d vs %d" % (len(lay), len(messages)))
    meta["canonical_digest"] = _sha(cp.canonical_messages(messages))
    # 前缀稳定性辅助：① 层（第 0 条）是否恒定，由调用方跨步比较 hash 得出
    meta["immutable_prefix_hash"] = meta["prefix_hashes"][0] if meta["prefix_hashes"] else None
    # ---- 1-2 Context Boundary Provenance（用户 2026-09-28 裁定 C）----
    # 在**装配时**把边界变成只读 provenance（逐消息 component 字节范围 + 摘要）。
    # ★ 它只读 messages、绝不修改、绝不注入标记；messages 必须逐字节不变。
    #   机检：test_context_boundary 的 golden 测试 + 正式 canary 的 replay 复现。
    if lay is not None:
        import context_boundary as _cb
        meta["context_boundary"] = _cb.build_boundary(messages, lay)
    return messages, meta


class ReplayFidelityError(RuntimeError):
    """日志不足以做精确 replay（对应不变式 I9 Measurement Fidelity）。"""


def event_schema_versions(log_dir):
    """日志里出现过的 event schema_version 集合（升序 list）。"""
    found = set()
    d = os.path.join(log_dir, "events")
    if not os.path.isdir(d):
        return []
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, name), "r", encoding="utf-8") as f:
                ev = json.load(f)
        except Exception:
            continue
        try:
            found.add(int(ev.get("schema_version") or 0))
        except Exception:
            found.add(0)
    return sorted(found)


def read_recorded_pairs(log_dir):
    """★ **规范路径**（event schema >= 2）：逐字节读回当时进入 _push 的 assistant/user 原文。

    原则（2026-09-25 裁定）：**从已记录的原文确定性取回，绝不从执行结果反推请求。**
    v1 日志（没有 pair_pushed）直接抛 ReplayFidelityError —— **禁止静默降级**。
    """
    vers = event_schema_versions(log_dir)
    d = os.path.join(log_dir, "events")
    if not os.path.isdir(d):
        return [], ["没有事件日志目录：" + d]
    evs = []
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, name), "r", encoding="utf-8") as f:
                ev = json.load(f)
        except Exception:
            continue
        if str(ev.get("kind")) == "pair_pushed":
            evs.append(ev)
    if vers and max(vers) < 2:
        raise ReplayFidelityError(
            "event schema v" + str(max(vers)) + " 没有 pair_pushed 事件 ⇒ 不支持精确 replay；"
            "如确需抢救历史请显式调用 historical_recovery_pairs()，其结果必须标为 inferred。")
    if not evs:
        raise ReplayFidelityError("日志里没有 pair_pushed 事件 ⇒ 无法做规范 replay。")
    pairs = []
    for ev in evs:
        p = ev.get("payload") or {}
        raw_a, raw_u = p.get("assistant_raw"), p.get("user_raw")
        # 装配层仍叫 assistant / user（build_messages 读的是这两个）；
        # 同时保留 *_raw 与证据类别字段，让下游无法"顺手"用 request 去还原字节。
        pairs.append({
            "assistant": raw_a, "user": raw_u,
            "assistant_raw": raw_a, "user_raw": raw_u,
            "evidence_class": "recorded_raw",
            "request": p.get("request"),
            "request_role": p.get("request_role") or "semantic_evidence_only",
            "kind": p.get("kind"), "ok": p.get("ok"),
            "path": p.get("path"), "sha256": p.get("sha256"),
            "command": p.get("command"), "exit_code": p.get("exit_code"),
            "content_sha256": p.get("content_sha256"),
            "index": p.get("index"),
            "serialized_matches": p.get("serialized_matches"),
        })
    pairs.sort(key=lambda r: (r["index"] if isinstance(r["index"], int) else 0))
    return pairs, []


def historical_recovery_pairs(log_dir, limit=None, max_steps=None):
    """**A：历史抢救**——只用于 schema v1 旧日志，结果一律标 reconstruction=inferred。

    ⚠ 它不是 replay：这是「按残留结果 + 已知代码反推当年最可能的 assistant 文本」。
    已知缺陷（2026-09-25 A-G1 实测）：只重建 {"action": 种类}，丢掉 path/command/content。
    **即使某次搜索结果碰巧匹配历史哈希，也只能说明"找到一个产生相同已记录哈希的候选输入"，
    不能升级成"证明这就是原始输入"。**
    """
    d = os.path.join(log_dir, "events")
    pairs = []
    if not os.path.isdir(d):
        return pairs, ["没有事件日志目录：" + d]
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, name), "r", encoding="utf-8") as f:
                ev = json.load(f)
        except Exception:
            continue
        if str(ev.get("kind")) != "observation":
            continue
        p = ev.get("payload") or {}
        action = p.get("action")
        result = p.get("result") or {}
        if not action or not isinstance(result, dict):
            continue
        pairs.append({
            "assistant": json.dumps({"action": action}, ensure_ascii=False)[:1500],
            "user": "观察结果：" + json.dumps(result, ensure_ascii=False)[:3000],
            "kind": action, "ok": bool(result.get("ok")),
            "path": result.get("path"), "sha256": result.get("sha256"),
            "command": result.get("command"), "exit_code": result.get("exit_code"),
            "content_sha256": (_sha(result["content"]) if isinstance(result.get("content"), str)
                               else None),
            "request": None, "index": len(pairs),
            # ★ 证据等级标注：这是推断值，不是记录值
            "reconstruction": "inferred",
            "confidence": "assistant_text_lossy",
        })
        if limit and len(pairs) >= limit:
            break
    return pairs, []


def replay_pairs(log_dir, limit=None, max_steps=None):
    """兼容入口 —— 现在只做**门**：schema v2 走规范路径；v1 直接拒绝。

    保留这个名字是为了让旧调用点炸得**显式**，而不是继续静默走错路径（I9）。
    """
    vers = event_schema_versions(log_dir)
    if vers and max(vers) >= 2:
        return read_recorded_pairs(log_dir)
    raise ReplayFidelityError(
        "该日志是 event schema v" + str(max(vers) if vers else 0)
        + "（没有 pair_pushed）⇒ **不支持精确 replay**；"
        "历史抢救请显式调用 historical_recovery_pairs()，并标为 inferred。")


def dry_run_curves(log_dir, prefix_tokens, pairs=None, policy=None, max_steps=None):
    """零成本 dry-run：同一段真实轨迹上，两套 pack 的 prompt 曲线。

    prefix_tokens = 第 1 次调用**实测**的 prompt_tokens（= ①+③ 的大小，用来锚定估算，
    避免把估算器和真实 tokenizer 混为一谈）。
    """
    import os as _os
    if pairs is None:
        pairs, warn = replay_pairs(log_dir)
    pol = policy if policy is not None else load_policy()
    out = {"pack": {}, "prefix_tokens": prefix_tokens, "pairs": len(pairs)}
    for name, decl in (("legacy", cp.legacy()), ("layered", {"id": "layered-context", "version": 2})):
        curve = []
        for k in range(len(pairs) + 1):
            _msgs, meta = build_messages(pack=decl, system_text="X" * 1, task_text="",
                                         pairs=pairs[:k], step=k + 1,
                                         max_steps=max_steps, policy=pol)
            # 估算口径：锚定实测 prefix + 本步装配出的可变部分（去掉那个 1 字符占位）
            var = meta["estimated_prompt_tokens"] - estimate_tokens("X")
            curve.append(prefix_tokens + var)
        out["pack"][name] = curve
    return out


def forbidden_check(messages):
    """⑦ 黑名单的自检：返回命中的黑名单条目（正常情况下应为空）。

    只做**结构性**检查（不含语义判断）：
      - 单条 user 消息超过 NEVER_REPEAT 里"代码正文"量级（>12000 字符）视为内联大正文；
      - 出现 event log 特征串。
    """
    hits = []
    for m in messages:
        c = m.get("content") or ""
        if '"event_id"' in c or '"prev":' in c:
            hits.append("完整 event log")
        if len(c) > 12000:
            hits.append("疑似内联大正文（>12000 字符）")
    return sorted(set(hits))


if __name__ == "__main__":
    sys.exit(_main())
