"""装配层 V1-V5：验证 build_messages(@3) 真的把 State Segment / tail 按契约装进去。

★ 与机制层 V1-V5 的分工：
  机制层（epoch_state + verify_l3_v1_v5.py）验「状态算得对不对」；
  装配层（本文件）验「算出来的状态**真的进入了 messages**，且没有被篡改/截断/漏放」。
  用户评审指定的重点：snapshot 是否真的进入 / delta 是否真的进入 / tail 是否仍 recency-first /
  reset 后是否正确切 epoch —— **不看 token**。

evidence_class = offline_assembly_fixture（合成轨迹、0 API）。
"""

import re

import context_manager as cm
import context_pack as cp
import epoch_state as es

V3 = cp.make(cp.LAYERED_ID, cp.LAYERED_V3)

_CMD_RE = re.compile(r"commands run:\s*(\d+)\s+failed actions:\s*(\d+)")


def _build(pairs, policy, step, tail_policy=None):
    return cm.build_messages(pack=V3, system_text="SYS", task_text="TASK", pairs=pairs,
                             step=step, max_steps=200,
                             policy=(policy if tail_policy is None else tail_policy))


def _by_layer(messages, meta):
    out = {}
    for e in meta["layout"]:
        out.setdefault(e["layer"], []).append(messages[e["i"]]["content"])
    return out


def parse_snapshot_text(text):
    """从**渲染后的文本**反解事实 —— 装配层对账用（不能只信内部对象）。"""
    out = {"written": [], "stale": [], "commands": None, "failed": None,
           "last_failure": False, "unresolved": [], "in_context": []}
    for line in text.split("\n"):
        if line.startswith("written: "):
            out["written"] = [x.split("@sha256:")[0] for x in line[len("written: "):].split(", ")]
        elif line.startswith("stale ("):
            out["stale"] = [x for x in line.split(": ", 1)[-1].split(", ") if x]
        elif line.startswith("last failure"):
            out["last_failure"] = True
        elif line.startswith("unresolved issues: "):
            out["unresolved"] = line[len("unresolved issues: "):].split("; ")
        elif line.startswith("content already in the context below"):
            out["in_context"] = [x.split("@sha256:")[0]
                                 for x in line.split(": ", 1)[-1].split(", ")]
        m = _CMD_RE.search(line)
        if m:
            out["commands"], out["failed"] = int(m.group(1)), int(m.group(2))
    return out


def _state_layers(meta):
    return ("state_snapshot", "state_delta")


def run_assembly_gates(pairs, policy, label="bounded", tail_policy=None):
    """返回 list[dict]：每条 = {id, criteria, observed, verdict, note}。"""
    gates = []

    # ---------- V1：snapshot / delta 真的进入 + 状态段有界 ----------
    budget = (policy.get("state_segment") or {}).get("segment_token_budget")
    obs = {"steps": {}, "snapshot_entered": [], "delta_entered": []}
    worst_state_tokens = 0
    control_worst = 0
    for k in (20, 60, 140):
        msgs, meta = _build(pairs[:k], policy, step=k, tail_policy=tail_policy)
        lay = _by_layer(msgs, meta)
        snap = (lay.get("state_snapshot") or [""])[0]
        deltas = lay.get("state_delta") or []
        seg = es.current_segment(pairs[:k], policy)
        state_tokens = sum(cm.estimate_tokens(x) for x in [snap] + deltas)
        worst_state_tokens = max(worst_state_tokens, state_tokens)
        obs["steps"][k] = {"messages": len(msgs), "state_tokens": state_tokens,
                           "deltas": len(deltas), "epoch": meta["epoch"]}
        obs["snapshot_entered"].append(bool(snap.strip()) and "written:" in snap or "commands run:" in snap)
        obs["delta_entered"].append(len(deltas) == len(seg["deltas"]))
    # 对照臂：阈值全缺省 ⇒ 不 reset ⇒ 状态段随步数增长
    for k in (20, 140):
        msgs, meta = _build(pairs[:k], {}, step=k, tail_policy=tail_policy)
        lay = _by_layer(msgs, meta)
        control_worst = max(control_worst,
                            sum(cm.estimate_tokens(x) for x in
                                (lay.get("state_snapshot") or []) + (lay.get("state_delta") or [])))
    v1 = (bool(budget) and worst_state_tokens <= budget and all(obs["snapshot_entered"])
          and all(obs["delta_entered"]) and control_worst > budget)
    gates.append({"id": "V1", "name": "Assembly Boundedness",
                  "criteria": "snapshot/delta 真的进入；状态段 <= budget；对照臂（阈值缺省）必须超预算",
                  "observed": dict(obs, worst_state_tokens=worst_state_tokens, budget=budget,
                                   control_worst=control_worst),
                  "verdict": "PASS" if v1 else "FAIL",
                  "note": "用户指定重点：不看 token，只看 snapshot/delta 是否真的进去"})

    # ---------- V2：装配确定性 + reset 只在门触发时发生 ----------
    a, ma = _build(pairs[:80], policy, step=80, tail_policy=tail_policy)
    b, mb = _build(pairs[:80], policy, step=80, tail_policy=tail_policy)
    deterministic = a == b and ma["layout"] == mb["layout"]
    reasons = []
    for k in range(1, 141):
        _, meta = _build(pairs[:k], policy, step=k, tail_policy=tail_policy)
        if meta["epoch"] > 0:
            reasons.append({"k": k, "epoch": meta["epoch"], "reason": meta["reset_reason"]})
    all_reasons = all(r["reason"] for r in reasons)
    gates.append({"id": "V2", "name": "Assembly Determinism",
                  "criteria": "同前缀两次装配逐字节相同；epoch > 0 时必须带 reset_reason",
                  "observed": {"deterministic": deterministic, "resets": len(reasons),
                               "first_reset": reasons[0] if reasons else None},
                  "verdict": "PASS" if (deterministic and all_reasons and reasons) else "FAIL"})

    # ---------- V3：装配出的文本 == 独立重算的状态（**从文本反解**对账） ----------
    mism = []
    for k in (25, 75, 135):
        msgs, meta = _build(pairs[:k], policy, step=k, tail_policy=tail_policy)
        lay = _by_layer(msgs, meta)
        snap = (lay.get("state_snapshot") or [""])[0]
        got = parse_snapshot_text(snap)
        seg = es.current_segment(pairs[:k], policy)
        want = {"written": sorted(seg["snapshot"]["written"]),
                # ★ 用**同一条具名展示规则**，不让校验器自己发明：见 epoch_state.visible_stale
                "stale": sorted(es.visible_stale(seg["snapshot"])),
                "commands": seg["snapshot"]["commands"],
                "failed": seg["snapshot"]["failed"],
                "last_failure": bool(seg["snapshot"]["last_failure"]),
                "unresolved": list(seg["snapshot"]["unresolved"])}
        for key, w in want.items():
            g = got.get(key)
            if key in ("written", "stale"):
                if sorted(g) != w:
                    mism.append({"k": k, "field": key, "got": g, "want": w})
            elif g != w:
                mism.append({"k": k, "field": key, "got": g, "want": w})
        # delta 逐条对账（顺序 + 内容）
        want_deltas = [es.render_delta(d) for d in seg["deltas"]]
        if (lay.get("state_delta") or []) != want_deltas:
            mism.append({"k": k, "field": "deltas"})
    gates.append({"id": "V3", "name": "Assembly Fidelity (HARD GATE)",
                  "criteria": "从 messages 文本反解出的 written/stale/commands/failed/last_failure/unresolved 与独立重算一致；delta 逐条一致",
                  "observed": {"steps_checked": 3, "mismatches": mism[:4], "n_mismatch": len(mism)},
                  "verdict": "PASS" if not mism else "FAIL",
                  "note": "装配层对应物：不许篡改、截断、漏放事实"})

    # ---------- V4：段内前缀延长 + reset 处切换 + tail recency-first ----------
    prev, prev_epoch = None, None
    breaks = epoch_changes = 0
    tail_bad = []
    for k in range(1, 141):
        msgs, meta = _build(pairs[:k], policy, step=k, tail_policy=tail_policy)
        lay = _by_layer(msgs, meta)
        part = [(x, "snapshot") for x in (lay.get("state_snapshot") or [])] + \
               [(x, "delta") for x in (lay.get("state_delta") or [])]
        if prev is not None:
            if meta["epoch"] != prev_epoch:
                epoch_changes += 1
                if prev == part[:len(prev)] and len(part) > len(prev):
                    breaks += 1  # 换段还在旧段上追加 = 违约
            elif prev != part[:len(prev)]:
                breaks += 1      # 段内没前缀延长 = 违约
        prev, prev_epoch = part, meta["epoch"]
        keep = meta["kept_pairs"]
        if keep:
            if keep != sorted(keep) or max(keep) != k - 1:
                tail_bad.append({"k": k, "keep": keep})
            failed = [i for i in range(k) if pairs[i].get("ok") is False]
            if failed and failed[-1] not in keep:
                tail_bad.append({"k": k, "missing_last_failure_pair": failed[-1]})
    gates.append({"id": "V4", "name": "Append-Only + Recency-First Tail",
                  "criteria": "段内必须前缀延长、reset 处必须切换；kept_pairs 升序且含最后一条；含最后一次失败",
                  "observed": {"violations": breaks, "epoch_changes": epoch_changes,
                               "tail_violations": tail_bad[:3], "n_tail_violations": len(tail_bad)},
                  "verdict": "PASS" if (breaks == 0 and epoch_changes >= 1 and not tail_bad) else "FAIL"})

    # ---------- V5：跨 reset 事实不丢（含 written 单调、最后失败长存） ----------
    prev_written, prev_cmds = set(), 0
    drops = []
    for k in range(1, 141):
        msgs, meta = _build(pairs[:k], policy, step=k, tail_policy=tail_policy)
        lay = _by_layer(msgs, meta)
        snap = (lay.get("state_snapshot") or [""])[0]
        got = parse_snapshot_text(snap)
        w, c = set(got["written"]), got["commands"] or 0
        if meta["epoch"] == 0 and prev_written:
            pass  # epoch 0 之前无 snapshot，跳过
        if prev_written - w:
            drops.append({"k": k, "lost_written": sorted(prev_written - w)})
        prev_written |= w
        prev_cmds = max(prev_cmds, c)
        failure_pair = [i for i in range(k) if pairs[i].get("ok") is False]
        if failure_pair and meta["epoch"] > 0 and not got["last_failure"]:
            drops.append({"k": k, "lost_last_failure": failure_pair[-1]})
    gates.append({"id": "V5", "name": "Assembly Fact Preservation",
                  "criteria": "snapshot 文本里的 written 集合不得回退；失败发生后跨 reset 必须仍能看到 last failure",
                  "observed": {"drops": drops[:3], "n_drops": len(drops),
                               "final_written": sorted(prev_written)},
                  "verdict": "PASS" if not drops else "FAIL"})
    return gates


def summary(gates):
    failed = [g["id"] for g in gates if g["verdict"] != "PASS"]
    return {"verdict": "PASS" if not failed else "FAIL", "failed": failed}
