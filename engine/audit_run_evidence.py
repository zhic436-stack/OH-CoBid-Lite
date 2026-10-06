"""离线只读证据审计 —— event-chain + schema-v2 exact replay 分类。

用途：I9 的证据分类（`recorded_raw` / `inferred` / 不可回收），
以及 2026-09-27 两次 `NON_PROTOCOL_WORKER_OBSERVATION` 的 replay fidelity 裁定。

★ 只读：不调用任何模型，不写任何 run 产物。
★ 不猜：构造 prompt 所需的输入若**没有被记录下来**，就如实报 `inputs_source` 与
  `inputs_incomplete`，**不做候选空间搜索**。
  （`context_metrics.recover_inputs` 已经把「日志只记 prompt 哈希、不记 scheme / max_steps / policy」
    记成装置缺口，并明确禁止现场扩大候选空间。）

用法：
    python audit_run_evidence.py <log_dir> --pack legacy|layered-context@3 \
        --task demo-runs/p1c_task.json --steps 12 [--scheme-file X]
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import context_manager as cm        # noqa: E402
import context_pack as cp           # noqa: E402
import event_log                    # noqa: E402
import worker_runtime as wr         # noqa: E402


def load_task_started(log_dir):
    el = event_log.EventLog(log_dir)
    for ev in el.events()[0]:
        if ev.get("kind") == "task_started":
            return ev["payload"]
    return {}


def audit(log_dir, *, pack, task, scheme_text="", max_steps=None, policy=None,
          system_text=None):
    """返回一次证据审计结论。全字段如实，缺失即 unknown。"""
    log_dir = os.path.abspath(log_dir)
    el = event_log.EventLog(log_dir)
    evs, corrupt = el.events()
    chain = el.verify()

    model_calls = [e for e in evs if e.get("kind") == "model_call"]
    pushed = [e for e in evs if e.get("kind") == "pair_pushed"]
    schema_versions = sorted({int(e.get("schema_version") or 0) for e in evs})

    ts = load_task_started(log_dir)
    declared_raw = ts.get("declared") or []
    # ★ 输入来源如实标注：事件日志只记了资源名字符串，没有 is_dir 字段。
    declared = [{"rel": d, "is_dir": False} for d in declared_raw]
    inputs = {
        "declared_source": "task_started.declared（字符串列表；is_dir 按 False 解读）",
        "scheme_source": "调用方提供（日志**未记录**）" if scheme_text else "空（调用方未提供）",
        "max_steps_source": "调用方提供（日志**未记录**）" if max_steps else "未知",
        "policy_source": "调用方提供" if policy is not None else "None（日志未记录）",
    }
    inputs_incomplete = (max_steps is None)

    out = {"log_dir": log_dir, "event_chain": chain, "corrupt_count": len(corrupt),
           "schema_versions": schema_versions, "model_calls": len(model_calls),
           "pair_pushed": len(pushed), "inputs": inputs,
           "inputs_incomplete": inputs_incomplete}

    # ---- schema v2 是精确 replay 的前提 ----
    if not pushed:
        out.update({"replay_fidelity": "NOT_SUPPORTED",
                    "reason": "日志里没有 pair_pushed ⇒ 不支持精确 replay（event schema v1）",
                    "evidence_class": "historical_recovery_only"})
        return out

    pairs, warn = cm.read_recorded_pairs(log_dir)
    out["read_recorded_pairs_warning"] = warn
    out["pairs"] = len(pairs)

    # 三层证据不得互相替代：装配层原文必须来自 recorded_raw
    out["evidence_class"] = sorted({p.get("evidence_class") for p in pairs})
    out["request_role"] = sorted({p.get("request_role") for p in pairs})
    out["serialized_matches_in_process"] = sorted({p.get("serialized_matches") for p in pairs})

    recorded = [(e["payload"].get("prompt_prefix_hashes"),
                 e["payload"].get("estimated_prompt_tokens"),
                 e["payload"].get("canonical_digest")) for e in model_calls]

    if inputs_incomplete:
        out.update({"replay_fidelity": "UNKNOWN",
                    "reason": "构造 prompt 的 max_steps 未记录且调用方未提供 ⇒ 不猜，记 unknown"})
        return out

    task_text = wr.build_brief(task, declared, scheme_text, max_steps)
    rows, ok = [], True
    for k in range(len(pairs) + 1):
        _m, meta = cm.build_messages(pack=pack, system_text=system_text or wr.SYS_WORKER,
                                     task_text=task_text, pairs=pairs[:k], step=k + 1,
                                     max_steps=max_steps, policy=policy)
        rec = recorded[k] if k < len(recorded) else (None, None, None)
        row = {"call": k + 1,
               "prefix_hashes_match": meta.get("prefix_hashes") == rec[0],
               "estimated_prompt_tokens_match": meta.get("estimated_prompt_tokens") == rec[1],
               "canonical_digest_match": (rec[2] is None or meta.get("canonical_digest") == rec[2])}
        if not (row["prefix_hashes_match"] and row["estimated_prompt_tokens_match"]
                and row["canonical_digest_match"]):
            ok = False
        rows.append(row)
    out["rows"] = rows
    out["replay_fidelity"] = "PASS" if ok else "FAIL"
    return out


def _recorded_pairs(log_dir):
    """按 index 取回每次 push 的**记录原文**（pair_pushed 是 replay 的唯一数据源）。"""
    el = event_log.EventLog(log_dir)
    out = {}
    for ev in el.events()[0]:
        if ev.get("kind") != "pair_pushed":
            continue
        p = ev.get("payload") or {}
        out[int(p.get("index", len(out)))] = p
    return out


def compare_arms(log_dir_a, log_dir_b):
    """跨臂逐 call 比较**记录下来的内容**（用户 2026-09-28 裁定 A）。

    比较 5 类：`assistant_raw` / `user_raw`（observation/tool-result 原文）/
    action request canonical form / artifact-or-file result digest / kind。
    每步输出 `equal` / `different` / `unavailable`。

    ★ 缺失一律记 `unavailable`，**禁止**用历史猜测补齐。
    ★ 即使全 equal，也只允许说"recorded action/observation content confound
      was not observed in this canary"——**不能**说"行为完全相同"（模型内部状态不可观测）。
    """
    pa, pb = _recorded_pairs(log_dir_a), _recorded_pairs(log_dir_b)
    idx = sorted(set(pa) | set(pb))
    fields = ("assistant_raw", "user_raw", "kind")
    rows = []
    for i in idx:
        a, b = pa.get(i), pb.get(i)
        row = {"index": i}
        if a is None or b is None:
            for f in fields:
                row[f] = "unavailable"
            row["request_canonical"] = "unavailable"
            row["result_digest"] = "unavailable"
            rows.append(row)
            continue
        for f in fields:
            if f not in a or f not in b or a.get(f) is None or b.get(f) is None:
                row[f] = "unavailable"
            else:
                row[f] = "equal" if a.get(f) == b.get(f) else "different"
        ra = json.dumps(a.get("request"), sort_keys=True, ensure_ascii=False)
        rb = json.dumps(b.get("request"), sort_keys=True, ensure_ascii=False)
        row["request_canonical"] = ("unavailable" if a.get("request") is None
                                    or b.get("request") is None
                                    else ("equal" if ra == rb else "different"))
        da = a.get("content_sha256") or a.get("sha256")
        db = b.get("content_sha256") or b.get("sha256")
        if not da or not db:
            # 该步本身不产生工件摘要（例如 list_dir）⇒ 不适用，不混成 unknown
            row["result_digest"] = "not_applicable" if da == db else "unavailable"
        else:
            row["result_digest"] = "equal" if da == db else "different"
        rows.append(row)

    checked = [f for r in rows for f in ("assistant_raw", "user_raw", "request_canonical")]
    first_div = None
    for r in rows:
        bad = [f for f in ("assistant_raw", "user_raw", "request_canonical", "result_digest")
               if r.get(f) == "different"]
        if bad:
            first_div = {"index": r["index"], "fields": bad}
            break
    unavailable = sorted({f for r in rows for f in
                          ("assistant_raw", "user_raw", "request_canonical", "result_digest")
                          if r.get(f) == "unavailable"})
    if first_div is not None:
        verdict = "DIVERGED"
    elif unavailable:
        verdict = "UNAVAILABLE_FIELDS_PRESENT"
    else:
        verdict = "ALL_RECORDED_ACTION_OBSERVATION_RAW_EQUAL"
    return {
        "pairs_compared": len(rows),
        "rows": rows,
        "first_divergence": first_div,
        "unavailable_fields": unavailable,
        "verdict": verdict,
        "allowed_claim": ("recorded action/observation content confound was not observed "
                          "in this canary") if verdict == "ALL_RECORDED_ACTION_OBSERVATION_RAW_EQUAL"
                         else None,
        "forbidden_claim": "不得表述为「行为完全相同」——模型内部状态不可观测。",
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="离线只读证据审计")
    ap.add_argument("log_dir", nargs="?")
    ap.add_argument("--compare-arms", nargs=2, metavar=("LOG_A", "LOG_B"),
                    help="跨臂比较记录内容（0 次模型调用）")
    ap.add_argument("--pack", default="legacy")
    ap.add_argument("--task", default="")
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--scheme-file", default="")
    ap.add_argument("--policy", default="")
    args = ap.parse_args(argv)

    if args.compare_arms:
        res = compare_arms(args.compare_arms[0], args.compare_arms[1])
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["verdict"] == "ALL_RECORDED_ACTION_OBSERVATION_RAW_EQUAL" else 1

    if not args.log_dir or not args.task or args.steps is None:
        ap.error("单臂审计需要 log_dir + --task + --steps（或用 --compare-arms）")
    pack = wr.resolve_pack_arg(args.pack)
    cp.resolve(pack)
    task = json.load(open(args.task, "r", encoding="utf-8"))
    scheme_text = open(args.scheme_file, "r", encoding="utf-8").read() if args.scheme_file else ""
    policy = json.load(open(args.policy, "r", encoding="utf-8")) if args.policy else None

    res = audit(args.log_dir, pack=pack, task=task, scheme_text=scheme_text,
                max_steps=args.steps, policy=policy)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("replay_fidelity") in ("PASS", "NOT_SUPPORTED") else 1


if __name__ == "__main__":
    sys.exit(main())
