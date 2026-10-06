"""canonical_trajectory —— 从已完成的 formal canary recorded_raw 冻结一条只读轨迹（1-3）。

## 选择规则（在看任何 provider token 结果**之前**固定，用户 2026-09-28 裁定 B）

canonical source = **formal canary A 臂（`legacy-full-history@1`）的 recorded action + observation raw**。

理由（不是"legacy 更正确"）：
  - A 是**预先执行的第一臂**；
  - source 已经存在；
  - 规则确定；
  - **不根据未来结果去挑 `0.02` 还是 `0.03`**。

## 纪律

- **不得手工改任何字节**（`5 passed in 0.03s` 原样保留——duration 在 performance / timeout /
  benchmark 类任务里可能是**有效事实**，不是噪声）；
- **不得把 B 臂的字段拼进 A**；
- fixture 必须能从 recorded_raw **机械重建**，并能证明 byte-identical；
- 本模块**只读**，不写 run 产物、不调用模型。
"""

import hashlib
import json
import os

import event_log
import run_store


def chain_digest(log_dir):
    """事件链摘要：按 seq 把 (event_id, checksum) 规范化后取 sha256。

    它同时覆盖"事件内容 + 链式顺序"，因此改任何一个字节都会变。
    """
    el = event_log.EventLog(os.path.abspath(log_dir))
    evs, _ = el.events()
    rows = [[e.get("seq"), e.get("event_id"), e.get("checksum")] for e in evs]
    return hashlib.sha256(run_store.canonical(rows).encode("utf-8")).hexdigest()


def recorded_pairs(log_dir):
    """按 index 取回 pair_pushed 的**完整记录 payload**（一个字段都不丢）。

    ★ 必须完整：装配器/状态层真正消费的是 `ok` / `path` / `command` /
      `content_sha256` / `sha256` 等字段（见 `epoch_state.delta_of`）。
      只留 assistant/user 会让状态派生看到比真实运行更少的信息——那是**伪造输入**，不是固轨迹。
    """
    el = event_log.EventLog(os.path.abspath(log_dir))
    out = []
    for ev in el.events()[0]:
        if ev.get("kind") != "pair_pushed":
            continue
        p = dict(ev.get("payload") or {})
        p.setdefault("index", len(out))
        out.append(p)
    out.sort(key=lambda p: p["index"])
    return out


def assembler_pairs(rows, n):
    """把 recorded payload 还原成**装配器消费的形状**（键名映射，逐字节不动原文）。

    ★ 必须**摊平** `recorded_payload`：fixture 的行把它嵌在子字典里，
      而 `epoch_state.delta_of` 读的是顶层的 `ok` / `path` / `command` /
      `content_sha256` / `sha256`。把嵌套字典当 payload 会让状态层静默少看字段
      （实测表现：@3 从第一条 state_delta 起就与真实记录不符）。
    """
    out = []
    for p in rows[:max(0, int(n))]:
        embedded = p.get("recorded_payload")
        src = embedded if isinstance(embedded, dict) else p
        q = dict(src)
        if "assistant" not in q:
            q["assistant"] = src.get("assistant_raw", p.get("assistant_raw"))
        if "user" not in q:
            q["user"] = src.get("user_raw", p.get("user_raw"))
        out.append(q)
    return out


def build(source_log_dir, timezone_note=""):
    """构造 canonical trajectory（含可核对的 digests）。"""
    pairs = recorded_pairs(source_log_dir)
    if not pairs:
        raise ValueError("source 里没有 pair_pushed，无法建立 canonical trajectory")
    rows = []
    for p in pairs:
        rows.append({
            "index": p["index"],
            "kind": p.get("kind"),
            "assistant_raw": p.get("assistant_raw"),
            "user_raw": p.get("user_raw"),
            "assistant_sha256": hashlib.sha256(
                (p.get("assistant_raw") or "").encode("utf-8")).hexdigest(),
            "user_sha256": hashlib.sha256(
                (p.get("user_raw") or "").encode("utf-8")).hexdigest(),
            "result_digest": p.get("content_sha256") or p.get("sha256"),
            "recorded_payload": p,        # ★ 完整原样，供装配器逐字段消费
        })
    core = [[r["index"], r["kind"], r["assistant_sha256"], r["user_sha256"]] for r in rows]
    return {
        "schema": 1,
        "source_run_dir": os.path.abspath(source_log_dir),
        "source_arm": "A / legacy-full-history@1（formal canary 第一臂）",
        "source_event_chain_digest": chain_digest(source_log_dir),
        "selection_rule": "预先执行的第一臂；规则在看 provider token 结果之前固定；不按结果挑 0.02/0.03",
        "verbatim_note": "assistant_raw / user_raw 原样保留，**未做任何 normalize / regex 替换**"
                         "（含 `passed in 0.03s` 这类墙钟文本）",
        "timezone_note": timezone_note,
        "pair_count": len(rows),
        "pairs": rows,
        "canonical_trajectory_digest": hashlib.sha256(
            run_store.canonical(core).encode("utf-8")).hexdigest(),
        "usage": "只读 fixture：两臂用**同一份** pairs 前缀驱动 context assembly；"
                 "模型输出一律丢弃，不进入 trajectory。",
    }


def pairs_for_step(fixture, step):
    """第 step 次调用使用 pairs[:step-1]（与正式 canary 的装配顺序一致）。"""
    return assembler_pairs(fixture["pairs"], int(step) - 1)


def verify_rebuild(fixture, source_log_dir):
    """机检：fixture 能从 recorded_raw **机械重建**且 byte-identical。"""
    again = build(source_log_dir)
    same_pairs = ([(p["index"], p["assistant_raw"], p["user_raw"]) for p in fixture["pairs"]]
                  == [(p["index"], p["assistant_raw"], p["user_raw"]) for p in again["pairs"]])
    return {
        "rebuild_pair_bytes_identical": same_pairs,
        "digest_stable": fixture["canonical_trajectory_digest"]
                         == again["canonical_trajectory_digest"],
        "chain_digest_stable": fixture["source_event_chain_digest"]
                               == again["source_event_chain_digest"],
        "contains_verbatim_wallclock": any("passed in " in (p["user_raw"] or "")
                                           for p in fixture["pairs"]),
    }


def write_fixture(fixture, out_path):
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    # 冻结证据值得防篡改：带 checksum 写，并用 checked 读回验证落盘往返逐字节一致。
    run_store.atomic_write_json(out_path, run_store._with_checksum(dict(fixture)))
    back = run_store.read_checked_json(out_path)
    return (back["canonical_trajectory_digest"] == fixture["canonical_trajectory_digest"]
            and [(p["index"], p["assistant_raw"], p["user_raw"]) for p in back["pairs"]]
            == [(p["index"], p["assistant_raw"], p["user_raw"]) for p in fixture["pairs"]])
