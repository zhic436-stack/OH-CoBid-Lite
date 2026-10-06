"""token_account.py —— CoBid Token Accounting（0-1A）

唯一职责：把「钱和 token 到底花在哪」变成可对账的权威计量层。

本层【只记录、只聚合、只报告】。它明确不做：
  - 不优化上下文、不截断 messages、不实现 Context Pack；
  - 不调整组队、不按成本换模型、不改任何 prompt；
  - 不加 token 预算、不做强退、不做三道硬闸（那是 0-1B）；
  - 不发起任何模型调用（0 新增调用）；
  - 不取得任何裁决权：读不到 / 读坏了就降级成 unknown + warnings，绝不影响 VDC 判定。

【数据来源分级】字段自带 grade，不允许混用：
  fact      —— 权威事实：来自 Gateway/API 响应与 P0 调用台账（input/output/cached/request_id/
               agent_id/role/family/model/step/memo_hit）。
  computed  —— 我们自己可以精确计算：calls / memo_replays / network_calls / prompt bytes /
               message count / artifact bytes referenced。
  estimated —— 只能估算，必须以 estimated_ 开头：estimated_redundant_input_tokens /
               estimated_redundancy_ratio / estimated_prefix_stability。

【三个必须分开报的字段】（I8 纪律，禁止合并成单一「缓存命中率」）
  memo_hit_rate              —— 我们自己：这次根本没出网。命中即 0 token。最强。
  provider_cache_read_rate   —— 只有 provider 真返回 cached_tokens 才能算；不返回就是 unknown，
                                **不得填 0**。
  estimated_prefix_stability —— 我们自己比较 prompt：相邻调用的最长公共前缀消息数 ÷ 本次消息数
                               （按 agent 分层取均值）。它描述「我们有没有给供应商创造良好的缓存
                               条件」，**不是**「供应商到底给没给我们缓存」。
  prefix_stability_append_only —— 配套的纪律体检：上一次 prompt 是否整体仍是本次的前缀
                               （=1.0 表示「只追加不改写」这条铁律没被破坏）。

【一个已用证据确认的陷阱】
现有 P0 台账里的 step_id **不是**调用者的角色标识：planner 的调用落在 step_id="bootstrap"、
verifier 的调用落在 step_id="critics_done"。因此 stage 必须以 **role** 为主键（role 来自
team_built 步骤里的权威 team 记录），step_id 只作为原始字段保留。
"""

import argparse
import json
import os
import sys

SCHEMA_VERSION = 1
UNKNOWN = "unknown"

GRADE_FACT = "fact"
GRADE_COMPUTED = "computed"
GRADE_ESTIMATED = "estimated"

STAGE_ORDER = ("planning", "critique", "verification", "worker", "review", "repair", "unknown")

# role -> stage。stage 以 role 为主键，理由见模块 docstring。
ROLE_STAGE = {
    "planner": "planning",
    "critic": "critique",
    "verifier": "verification",
    "worker": "worker",
    "reviewer": "review",
    "repairer": "repair",
}

WORKER_ACTION_KINDS = ("list_dir", "read_file", "write_file", "run_command", "submit")

EFFICIENCY_UNITS = (
    "completed_task",
    "successful_tool_action",
    "validated_objection",
    "resolved_objection",
    "accepted_deliverable",
)

RECORD_FIELDS = (
    "schema_version", "call_id", "source", "run_id", "step_id", "seq", "stage", "role",
    "agent_id", "family", "model", "request_id", "input_tokens", "output_tokens",
    "provider_cache_read_tokens", "memo_hit", "prompt_chars", "prompt_messages",
    "content_chars", "prompt_prefix_hashes", "prompt_fingerprint", "scope_id",
)


# ---------------- 基础工具 ----------------

def _read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _int_or_none(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def tokens_of(usage):
    """把任意 usage 形状归一化成 (input, output, cached_or_None)。"""
    if not isinstance(usage, dict):
        return None, None, None
    tin = _int_or_none(usage.get("prompt_tokens"))
    if tin is None:
        tin = _int_or_none(usage.get("input_tokens"))
    if tin is None:
        tin = _int_or_none(usage.get("input"))
    tout = _int_or_none(usage.get("completion_tokens"))
    if tout is None:
        tout = _int_or_none(usage.get("output_tokens"))
    if tout is None:
        tout = _int_or_none(usage.get("output"))
    cached = _int_or_none(usage.get("cached"))
    if cached is None:
        details = usage.get("prompt_tokens_details")
        if isinstance(details, dict):
            cached = _int_or_none(details.get("cached_tokens"))
        elif isinstance(details, list) and details and isinstance(details[0], dict):
            cached = _int_or_none(details[0].get("cached_tokens"))
    if cached is None and isinstance(usage.get("cache_read_input_tokens"), (int, str)):
        cached = _int_or_none(usage.get("cache_read_input_tokens"))
    return tin, tout, cached


def role_of(agent_id, team):
    """agent_id -> role。team 来自 team_built 步骤的权威 state.team。"""
    if not isinstance(team, dict):
        return "unknown"
    aid = str(agent_id or "")
    if aid and aid == str(team.get("planner") or ""):
        return "planner"
    if aid and aid in [str(x) for x in (team.get("critics") or [])]:
        return "critic"
    if aid and aid in [str(x) for x in (team.get("verifiers") or [])]:
        return "verifier"
    if aid and aid in [str(x) for x in (team.get("reviewers") or [])]:
        return "reviewer"
    return "unknown"


def stage_of(step_id, role):
    sid = str(step_id or "")
    if sid.startswith("repair") or role == "repairer":
        return "repair"
    if sid.startswith("review") or sid == "decision" or role == "reviewer":
        return "review"
    if sid.startswith("worker") or role == "worker":
        return "worker"
    return ROLE_STAGE.get(role, "unknown")


def _new_record(**kw):
    rec = {k: None for k in RECORD_FIELDS}
    rec["schema_version"] = SCHEMA_VERSION
    rec["memo_hit"] = False
    rec.update(kw)
    return rec


# ---------------- 读：P0 journal（run_store 落盘格式） ----------------

def records_from_journal(run_dir):
    """读一个 P0 风格 run 目录（manifest.json + steps/ + calls/ + result.json）。"""
    run_dir = os.path.abspath(run_dir)
    out = {"source": "journal", "path": run_dir, "records": [], "replays": 0,
           "step_network_calls": 0, "warnings": [], "run_id": os.path.basename(run_dir),
           "meta": {}, "counts": {}}
    if not os.path.isdir(run_dir):
        out["warnings"].append("目录不存在：" + run_dir)
        return out
    if not (os.path.isdir(os.path.join(run_dir, "calls"))
            or os.path.isdir(os.path.join(run_dir, "steps"))):
        # 传错层级时绝不能静默返回 0 条记录（那会让「记账为 0」看起来像「没花钱」）
        out["warnings"].append("目录里既没有 calls/ 也没有 steps/，看起来不是 run 目录：" + run_dir)
        return out

    man_path = os.path.join(run_dir, "manifest.json")
    if os.path.exists(man_path):
        try:
            man = _read_json(man_path)
            out["run_id"] = man.get("run_id") or out["run_id"]
            out["meta"]["status"] = man.get("status")
            out["meta"]["workflow_fingerprint"] = man.get("workflow_fingerprint")
        except Exception as e:
            out["warnings"].append("manifest 不可读：" + repr(e)[:120])

    team = {}
    steps_dir = os.path.join(run_dir, "steps")
    step_files = []
    if os.path.isdir(steps_dir):
        step_files = sorted(f for f in os.listdir(steps_dir) if f.endswith(".json"))
    for name in step_files:
        try:
            st = _read_json(os.path.join(steps_dir, name))
        except Exception as e:
            out["warnings"].append("step 不可读 " + name + "：" + repr(e)[:100])
            continue
        extra = st.get("extra") or {}
        # 注意：steps 里的 calls/replayed 是**进程内累计计数器**，不是每步增量。
        # 直接求和会得到无意义的 3 / 12；必须取最大值，并优先采用 result.recovery 的权威值。
        if isinstance(extra.get("replayed"), int):
            out["replays"] = max(out["replays"], int(extra["replayed"]))
        if isinstance(extra.get("calls"), int):
            out["step_network_calls"] = max(out["step_network_calls"], int(extra["calls"]))
        state = st.get("state_after") or st.get("state_before") or {}
        if not team and isinstance(state.get("team"), dict):
            team = state["team"]
    out["meta"]["team"] = team or None
    if not team:
        out["warnings"].append("没有找到 team 记录：所有 role 记为 unknown")

    calls_dir = os.path.join(run_dir, "calls")
    call_files = []
    if os.path.isdir(calls_dir):
        call_files = sorted(f for f in os.listdir(calls_dir) if f.endswith(".json"))
    for i, name in enumerate(call_files):
        p = os.path.join(calls_dir, name)
        try:
            c = _read_json(p)
        except Exception as e:
            out["warnings"].append("call 不可读 " + name + "：" + repr(e)[:100])
            continue
        if not isinstance(c, dict):
            out["warnings"].append("call 形状异常 " + name)
            continue
        tin, tout, cached = tokens_of(c.get("usage") or {})
        if tin is None and tout is None:
            out["warnings"].append("call 无 usage 字段：" + name + "（记为 unknown，不填 0）")
        role = role_of(c.get("agent_id"), team)
        if role == "unknown":
            # review journal 没有 team 记录，靠 step_id 兜底
            sid = str(c.get("step_id") or "")
            if sid.startswith("review") or sid == "decision":
                role = "reviewer"
        rec = _new_record(
            call_id=str(c.get("key") or os.path.splitext(name)[0]),
            source="journal",
            scope_id=run_dir + "|" + str(c.get("run_id") or out["run_id"]),
            run_id=c.get("run_id") or out["run_id"],
            step_id=c.get("step_id"),
            seq=i + 1,
            stage=stage_of(c.get("step_id"), role),
            role=role,
            agent_id=c.get("agent_id"),
            family=c.get("family"),
            model=c.get("model"),
            request_id=c.get("request_id"),
            input_tokens=tin,
            output_tokens=tout,
            provider_cache_read_tokens=cached,
            content_chars=len(c.get("content") or ""),
        )
        out["records"].append(rec)

    res_path = os.path.join(run_dir, "result.json")
    if os.path.exists(res_path):
        try:
            res = _read_json(res_path)
            out["counts"] = counts_from_vdc_result(res)
            rec = res.get("recovery") or {}
            if isinstance(rec.get("calls_replayed_from_journal"), int):
                out["replays"] = int(rec["calls_replayed_from_journal"])
                out["meta"]["replay_source"] = "result.recovery.calls_replayed_from_journal"
            if isinstance(rec.get("calls_this_process"), int):
                out["meta"]["calls_this_process"] = int(rec["calls_this_process"])
            if isinstance(rec.get("resumed_from"), str):
                out["meta"]["resumed_from"] = rec["resumed_from"]
        except Exception as e:
            out["warnings"].append("result.json 不可读：" + repr(e)[:120])
    return out


def counts_from_vdc_result(res):
    """从 VDC result.json 抽出效率分母（都是程序判定的事实）。"""
    ledger = res.get("ledger") or []
    validated = 0
    resolved = 0
    if isinstance(ledger, list):
        for o in ledger:
            st = str((o or {}).get("status") or "").upper()
            if st == "VALIDATED":
                validated += 1
            if st == "RESOLVED":
                resolved += 1
    lock = str(res.get("state") or "")
    counts = {
        "completed_task": 1 if lock in ("LOCK_RESOLVED", "LOCK_DISPUTED") else 0,
        "accepted_deliverable": 1 if res.get("execution_allowed") is True else 0,
        "validated_objection": validated,
        "resolved_objection": resolved,
        "successful_tool_action": None,
    }
    counts["_lock_state"] = lock
    counts["_grade"] = GRADE_FACT
    counts["_source"] = "vdc_result.ledger/state/execution_allowed"
    return counts


# ---------------- 读：P1-C worker（事件日志 + result.json） ----------------

def records_from_worker_run(result_path, log_dir=None):
    result_path = os.path.abspath(result_path)
    out = {"source": "worker", "path": result_path, "records": [], "replays": 0,
           "step_network_calls": 0, "warnings": [], "run_id": "", "meta": {}, "counts": {}}
    if not os.path.exists(result_path):
        out["warnings"].append("result 不存在：" + result_path)
        return out
    try:
        res = _read_json(result_path)
    except Exception as e:
        out["warnings"].append("result 不可读：" + repr(e)[:120])
        return out

    agent = res.get("agent") or "worker"
    out["run_id"] = str(res.get("task_id") or os.path.splitext(os.path.basename(result_path))[0])
    out["meta"]["status"] = res.get("status")
    out["meta"]["steps"] = res.get("steps")

    events_dir = os.path.join(log_dir or res.get("log_dir") or "", "events")
    if not os.path.isdir(events_dir):
        out["warnings"].append("没有事件日志目录，退化为 result.json 汇总（无 per-call 记录）：" + str(events_dir))
    else:
        actions_ok = 0
        actions_total = 0
        for name in sorted(os.listdir(events_dir)):
            if not name.endswith(".json"):
                continue
            try:
                ev = _read_json(os.path.join(events_dir, name))
            except Exception as e:
                out["warnings"].append("event 不可读 " + name + "：" + repr(e)[:100])
                continue
            kind = str(ev.get("kind") or "")
            payload = ev.get("payload") or {}
            if kind == "model_call":
                tin, tout, cached = tokens_of(payload.get("usage") or {})
                out["records"].append(_new_record(
                    call_id=str(ev.get("event_id") or name),
                    source="worker_log",
                    scope_id=result_path + "|" + out["run_id"],
                    run_id=out["run_id"],
                    step_id="worker",
                    seq=_int_or_none(payload.get("step")) or len(out["records"]) + 1,
                    stage="worker",
                    role="worker",
                    agent_id=agent,
                    family=res.get("family"),
                    model=res.get("model") or agent,
                    input_tokens=tin,
                    output_tokens=tout,
                    provider_cache_read_tokens=cached,
                    content_chars=_int_or_none(payload.get("chars")),
                ))
            elif kind in WORKER_ACTION_KINDS:
                actions_total += 1
                r = payload.get("result")
                if isinstance(r, dict) and r.get("ok") is True:
                    actions_ok += 1
        out["counts"] = {
            "completed_task": 1 if str(res.get("status") or "").upper() in ("SUBMITTED", "DONE") else 0,
            "successful_tool_action": actions_ok,
            "actions_total": actions_total,
            "validated_objection": None,
            "resolved_objection": None,
            "accepted_deliverable": None,
            "_grade": GRADE_FACT,
            "_source": "worker log events + result.json",
        }
    # result.json 自带汇总，作为对账用
    out["meta"]["result_tokens_in"] = _int_or_none(res.get("tokens_in"))
    out["meta"]["result_tokens_out"] = _int_or_none(res.get("tokens_out"))
    out["meta"]["result_calls"] = _int_or_none(res.get("calls"))
    return out


# ---------------- 读：显式 jsonl 计量记录（供后续 emitter 使用） ----------------

def read_records_jsonl(path):
    out = {"source": "records_jsonl", "path": os.path.abspath(path), "records": [], "replays": 0,
           "step_network_calls": 0, "warnings": [], "run_id": "", "meta": {}, "counts": {}}
    if not os.path.exists(path):
        out["warnings"].append("records 文件不存在：" + str(path))
        return out
    try:
        with open(path, "r", encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception as e:
                    out["warnings"].append("第 %d 行不可解析：%s" % (i, repr(e)[:80]))
                    continue
                full = _new_record()
                full.update({k: v for k, v in rec.items() if k in RECORD_FIELDS})
                out["records"].append(full)
    except Exception as e:
        out["warnings"].append("records 不可读：" + repr(e)[:120])
    if out["records"]:
        out["run_id"] = out["records"][0].get("run_id") or ""
    return out


def write_records_jsonl(path, records):
    """把记录追加进 jsonl。预留接口：0-1A 不做 emitter，仅用于离线导出与测试。"""
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    return len(records)


# ---------------- 聚合 ----------------

def _sum(values):
    vals = [v for v in values if isinstance(v, int)]
    return sum(vals) if vals else None


def aggregate(records, key):
    buckets = {}
    for r in records:
        k = r.get(key)
        k = UNKNOWN if k in (None, "") else str(k)
        b = buckets.setdefault(k, {"calls": 0, "input_tokens": [], "output_tokens": [],
                                   "provider_cache_read_tokens": []})
        b["calls"] += 1
        b["input_tokens"].append(r.get("input_tokens"))
        b["output_tokens"].append(r.get("output_tokens"))
        b["provider_cache_read_tokens"].append(r.get("provider_cache_read_tokens"))
    for k, b in buckets.items():
        b["input_tokens"] = _sum(b["input_tokens"])
        b["output_tokens"] = _sum(b["output_tokens"])
        cached = _sum(b["provider_cache_read_tokens"])
        b["provider_cache_read_tokens"] = cached if cached is not None else UNKNOWN
        b["cached_known"] = cached is not None
    return buckets


def estimate_redundancy(records):
    """估算「累积式重发」造成的冗余输入。

    只对**可判定为累积追加**的组（同一 agent 连续 >=3 次调用且输入严格递增）估算：
        estimated_redundant_input = Σ input − max(input)
    其余组一律 unknown —— 一次性独立调用（例如逐条验证 4 条异议）不构成重发，
    若强行套用会把独立调用误判成浪费。
    """
    # 分组必须带上 scope（source 路径 + run_id）：不同 run 里的同名 agent 不能混在一起，
    # 否则 Worker 的递增序列会被别的 run 的单次调用打断，估算直接失效。
    groups = {}
    for i, r in enumerate(records):
        key = (r.get("scope_id") or r.get("run_id") or UNKNOWN, r.get("agent_id") or UNKNOWN)
        groups.setdefault(key, (i, []))[1].append(r)
    redundant = 0
    qualified_input = 0
    qualified = []
    per_scope = {}
    for (scope, aid), (_i, rs) in sorted(groups.items(), key=lambda kv: kv[1][0]):
        seq = [r.get("input_tokens") for r in rs]
        if len(seq) < 3 or any(v is None for v in seq):
            continue
        if all(seq[i] < seq[i + 1] for i in range(len(seq) - 1)):
            label = str(rs[0].get("run_id") or scope) + "/" + str(aid)
            qualified.append(label)
            red = sum(seq) - max(seq)
            redundant += red
            qualified_input += sum(seq)
            per_scope[label] = {"redundant": red, "sum_input": sum(seq), "max_input": max(seq),
                                "calls": len(seq)}
    if not qualified:
        return {"estimated_redundant_input_tokens": UNKNOWN,
                "estimated_redundancy_ratio": UNKNOWN,
                "estimate_basis": "无可判定的累积追加组（需同一 scope+agent >=3 次且输入严格递增）",
                "estimate_scope": [], "estimate_per_scope": {}}
    return {"estimated_redundant_input_tokens": redundant,
            # 分母只用**可判定组自己的输入**，不用全报告输入：
            # 否则把独立调用混进分母，会把「重发比例」稀释成没有意义的小数字。
            "estimated_redundancy_ratio": round(redundant / qualified_input, 4) if qualified_input else UNKNOWN,
            "estimate_basis": "cumulative_append_assumption: Σinput − max(input)，仅对同一 scope+agent 且输入严格递增的组",
            "estimate_scope": sorted(qualified),
            "estimate_per_scope": per_scope}


def estimate_prefix_stability(records):
    """估算前缀稳定性：需要记录里带 prompt_prefix_hashes（逐条消息哈希链）。

    现有台账**不存 prompt**，因此历史 run 一律 unknown —— 这是诚实结果，
    不允许用 usage 数字反推前缀稳定性。
    """
    groups = {}
    for r in records:
        h = r.get("prompt_prefix_hashes")
        if isinstance(h, list) and h:
            groups.setdefault(r.get("agent_id") or UNKNOWN, []).append(h)
    pairs = 0
    share = 0.0
    append_only = 0
    for aid, chains in groups.items():
        for a, b in zip(chains, chains[1:]):
            pairs += 1
            n = 0
            for x, y in zip(a, b):
                if x == y:
                    n += 1
                else:
                    break
            # 口径 1（占比）：本次 prompt 里「与上一次逐字相同的前缀」占多少 —— 缓存条件。
            share += n / float(max(len(b), 1))
            # 口径 2（纪律）：上一次 prompt 是否整体仍是本次的前缀 —— 只准尾部追加的体检。
            if n == len(a):
                append_only += 1
    if pairs == 0:
        return {"estimated_prefix_stability": UNKNOWN,
                "prefix_stability_append_only": UNKNOWN,
                "prefix_stability_pairs": 0,
                "prefix_stability_basis": "记录中没有 prompt_prefix_hashes（台账不存 prompt）→ unknown"}
    return {"estimated_prefix_stability": round(share / pairs, 4),
            "prefix_stability_append_only": round(append_only / float(pairs), 4),
            "prefix_stability_pairs": pairs,
            "prefix_stability_basis": "estimated_prefix_stability = 相邻调用的最长公共前缀消息数 ÷ 本次消息数，按 agent 分层取均值；prefix_stability_append_only = 上一次 prompt 是本次完整前缀的相邻对占比（只追加不改写的体检）"}


def efficiency(counts, total_input):
    """useful_token_efficiency：花这些 token 做成了多少事（单位成本。第 1 版只记录单位成本）。"""
    out = {"units": {}, "unit_source": counts.get("_source"), "unit_grade": counts.get("_grade")}
    for u in EFFICIENCY_UNITS:
        n = counts.get(u)
        if isinstance(n, int) and n > 0 and isinstance(total_input, int) and total_input > 0:
            out["units"][u] = {"count": n, "input_tokens_per_unit": int(round(total_input / float(n)))}
        else:
            out["units"][u] = {"count": UNKNOWN if not isinstance(n, int) else n,
                               "input_tokens_per_unit": UNKNOWN}
    return out


# ---------------- 报告 ----------------

def build(sources):
    records = []
    replays = 0
    step_network_calls = 0
    warnings = []
    counts = {}
    metas = []
    for s in sources:
        records.extend(s.get("records") or [])
        replays += int(s.get("replays") or 0)
        step_network_calls += int(s.get("step_network_calls") or 0)
        warnings.extend(s.get("warnings") or [])
        if s.get("counts"):
            counts = s["counts"] if not counts else counts
        metas.append({"source": s.get("source"), "path": s.get("path"), "run_id": s.get("run_id"),
                      "meta": s.get("meta") or {}})

    # 每个数据源单独出一份小账（回答「哪个阶段/哪个 run 才值得优先优化」）
    per_source = []
    for s in sources:
        srecs = s.get("records") or []
        s_in = _sum([r.get("input_tokens") for r in srecs])
        s_out = _sum([r.get("output_tokens") for r in srecs])
        red = estimate_redundancy(srecs)
        scounts = s.get("counts") or {}
        per_source.append({
            "source": s.get("source"),
            "path": s.get("path"),
            "run_id": s.get("run_id"),
            "calls": len(srecs),
            "input_tokens": s_in if s_in is not None else UNKNOWN,
            "output_tokens": s_out if s_out is not None else UNKNOWN,
            "memo_replays": int(s.get("replays") or 0),
            "counts": scounts,
            "useful_token_efficiency": efficiency(scounts, s_in),
            "estimated_redundant_input_tokens": red["estimated_redundant_input_tokens"],
            "estimated_redundancy_ratio": red["estimated_redundancy_ratio"],
            "estimate_scope": red["estimate_scope"],
        })

    # 唯一性：一次真实调用一条记录
    seen = {}
    dupes = []
    for r in records:
        cid = (r.get("run_id"), r.get("call_id"))
        if cid in seen:
            dupes.append(cid)
        seen[cid] = True
    if dupes:
        warnings.append("发现重复 call_id %d 条（已去重）：%s" % (len(dupes), dupes[:3]))
        uniq = {}
        for r in records:
            uniq[(r.get("run_id"), r.get("call_id"))] = r
        records = list(uniq.values())

    total_in = _sum([r.get("input_tokens") for r in records])
    total_out = _sum([r.get("output_tokens") for r in records])
    cached_vals = [r.get("provider_cache_read_tokens") for r in records]
    cached_known = [v for v in cached_vals if isinstance(v, int)]

    report = {
        "schema_version": SCHEMA_VERSION,
        "run_id": metas[0]["run_id"] if metas else UNKNOWN,
        "sources": metas,
        "calls": len(records),
        "network_calls": len(records),
        "memo_replays": replays,
        "step_network_calls": step_network_calls,
        "input_tokens": total_in if total_in is not None else UNKNOWN,
        "output_tokens": total_out if total_out is not None else UNKNOWN,
        "provider_cache_read_tokens": sum(cached_known) if cached_known else UNKNOWN,
        "provider_cache_read_coverage": "%d/%d 次调用返回了 cached_tokens" % (len(cached_known), len(records)),
        "memo_hit_rate": (round(replays / float(replays + len(records)), 4)
                          if (replays + len(records)) else UNKNOWN),
        "provider_cache_read_rate": (round(sum(cached_known) / float(total_in), 4)
                                     if (cached_known and total_in) else UNKNOWN),
        "by_stage": aggregate(records, "stage"),
        "by_role": aggregate(records, "role"),
        "by_agent": aggregate(records, "agent_id"),
        "by_family": aggregate(records, "family"),
        "by_model": aggregate(records, "model"),
        "by_step": aggregate(records, "step_id"),
        "counts": counts,
        "per_source": per_source,
        "warnings": warnings,
    }
    report.update(estimate_redundancy(records))
    report.update(estimate_prefix_stability(records))
    report["useful_token_efficiency"] = efficiency(counts, total_in)
    report["accounting_calls"] = 0  # 计量层自身永远 0 次模型调用
    return report


def _fmt(n):
    if n == UNKNOWN or n is None:
        return "unknown"
    if isinstance(n, int):
        return "{:,}".format(n)
    return str(n)


def render(report):
    lines = []
    lines.append("RUN TOKEN ACCOUNT  " + str(report.get("run_id")))
    lines.append("=" * 46)
    roles = report.get("by_role") or {}
    stage_order = list(STAGE_ORDER)
    ordered = []
    for st in stage_order:
        for role, b in sorted(roles.items()):
            if ROLE_STAGE.get(role, "unknown") == st and role not in ordered:
                ordered.append(role)
    for role in ordered:
        b = roles[role]
        lines.append("")
        lines.append(role.capitalize())
        lines.append("  calls      %6s" % _fmt(b["calls"]))
        lines.append("  input      %6s" % _fmt(b["input_tokens"]))
        lines.append("  output     %6s" % _fmt(b["output_tokens"]))
    lines.append("")
    lines.append("-" * 46)
    lines.append("network calls      %6s" % _fmt(report["network_calls"]))
    lines.append("memo replays       %6s" % _fmt(report["memo_replays"]))
    lines.append("total input        %6s" % _fmt(report["input_tokens"]))
    lines.append("total output       %6s" % _fmt(report["output_tokens"]))
    lines.append("")
    lines.append("--- 三个必须分开报的字段（禁止合并成单一「缓存命中率」）---")
    lines.append("memo_hit_rate                    %s" % _fmt(report["memo_hit_rate"]))
    lines.append("provider_cache_read_rate         %s" % _fmt(report["provider_cache_read_rate"]))
    lines.append("  provider cached tokens         %s   [%s]"
                 % (_fmt(report["provider_cache_read_tokens"]), report["provider_cache_read_coverage"]))
    lines.append("estimated_prefix_stability       %s   (estimated)"
                 % _fmt(report["estimated_prefix_stability"]))
    lines.append("  append_only pairs              %s   (1.0 = 只追加不改写的体检通过)"
                 % _fmt(report["prefix_stability_append_only"]))
    lines.append("")
    lines.append("--- per source（哪个阶段/哪个 run 才值得优先优化）---")
    for ps in report.get("per_source") or []:
        lines.append("  [%s] %s" % (ps.get("source"), ps.get("run_id")))
        lines.append("    calls=%s input=%s output=%s replays=%s"
                     % (_fmt(ps["calls"]), _fmt(ps["input_tokens"]), _fmt(ps["output_tokens"]),
                        _fmt(ps["memo_replays"])))
        if ps.get("estimated_redundancy_ratio") != UNKNOWN:
            lines.append("    estimated_redundancy=%s (%s)"
                         % (_fmt(ps["estimated_redundancy_ratio"]), ", ".join(ps["estimate_scope"])))
    lines.append("")
    lines.append("--- estimated（估算，不是测量）---")
    lines.append("estimated_redundant_input_tokens %s" % _fmt(report["estimated_redundant_input_tokens"]))
    lines.append("estimated_redundancy_ratio       %s" % _fmt(report["estimated_redundancy_ratio"]))
    lines.append("  basis: " + str(report["estimate_basis"]))
    if report.get("estimate_scope"):
        lines.append("  scope: " + ", ".join(report["estimate_scope"]))
    lines.append("")
    lines.append("--- useful_token_efficiency（单位成本）---")
    for u, v in (report["useful_token_efficiency"]["units"] or {}).items():
        lines.append("  input_tokens / %-24s %s   (count=%s)"
                     % (u, _fmt(v["input_tokens_per_unit"]), _fmt(v["count"])))
    if report["warnings"]:
        lines.append("")
        lines.append("--- warnings ---")
        for w in report["warnings"]:
            lines.append("  ! " + str(w))
    return "\n".join(lines)


# ---------------- CLI ----------------

def collect(run_dirs=(), worker_results=(), review_dirs=(), records_files=()):
    sources = []
    for d in run_dirs or ():
        sources.append(records_from_journal(d))
    for r in review_dirs or ():
        sources.append(records_from_journal(r))
    for w in worker_results or ():
        sources.append(records_from_worker_run(w))
    for f in records_files or ():
        sources.append(read_records_jsonl(f))
    if not sources:
        sources.append({"source": "empty", "path": "", "records": [], "replays": 0,
                        "step_network_calls": 0, "warnings": ["没有给出任何数据源"], "run_id": UNKNOWN,
                        "meta": {}, "counts": {}})
    return sources


def main(argv=None):
    ap = argparse.ArgumentParser(description="CoBid Token Accounting（只读计量层）")
    ap.add_argument("--run-dir", action="append", default=[], help="P0 风格 run 目录（可多次）")
    ap.add_argument("--review-dir", action="append", default=[], help="P1-D review journal 目录（可多次）")
    ap.add_argument("--worker-result", action="append", default=[], help="P1-C worker result.json（可多次）")
    ap.add_argument("--records", action="append", default=[], help="显式 accounting jsonl（可多次）")
    ap.add_argument("--json", action="store_true", help="输出 JSON 而不是文本报告")
    args = ap.parse_args(argv)

    sources = collect(args.run_dir, args.worker_result, args.review_dir, args.records)
    report = build(sources)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
