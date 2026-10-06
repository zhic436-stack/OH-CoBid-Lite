"""token_budget.py —— 0-1B Token Budget Policy（第一阶段：SHADOW / 影子预算）

三层预算：reply / task / run。第一阶段 enforcement 恒为 **shadow**：
**只计算，不拦截。** 任何情况下都不会中止、不会改判定、不会砍上下文。

设计红线（用户 2026-09-24 发令）：
  - **没有足够数据前不拍脑袋定阈值。** 因此本模块**不内置任何魔数**：
    soft_limit / hard_limit 只能来自人写的 `budget_policy.json`；文件里没有就是 unknown。
  - 限额为 unknown 时，`would_warn` / `would_abort` 必须是 **unknown**，不能写 false ——
    false 意味着「查过了，没问题」，而实际是「根本没有可比的线」。
  - 影子层**不取得裁决权**：它只产出观察结论，绝不参与 VDC 的 LOCK / execution_allowed 判定。
  - 本模块读 token_account 的账，**不修改** 0-1A 的已冻结产物。

三层语义（不同层防的是不同的病）：
  reply —— 一次模型响应不能无限膨胀（模型突然长篇废话 / Worker 一步吐大量无用内容）。
  task  —— 一个 Agent 完成一个任务最多能花多少（防 Agent 卡住以后反复重试）。
  run   —— 整个「AI 公司」为一个用户目标消耗多少（防十几个 AI 为一个小问题开董事会）。

除 token 之外，本模块还计算 **work_progress**（花的钱有没有换来事）：
  - progress 事件 = 成功且**会改变世界**的动作：write_file / run_command / submit（ok=True）
  - recon 事件    = 成功的侦察动作：list_dir / read_file（ok=True）——**不算进展**
  - 干跑指标：最长「连续无进展」调用数、该期间烧掉的 token、全程用在无进展调用上的 token
  这些在 shadow 阶段只记录、只报告，**不做硬门**。
"""

import json
import os
import sys

import token_account as ta

MODE_SHADOW = "shadow"
MODE_ENFORCE = "enforce"

LAYERS = ("reply", "task", "run")

# 会改变世界的动作（= 进展）
PROGRESS_KINDS = ("write_file", "run_command", "submit")
# 侦察动作（= 不算进展；用户点名要盯的就是「read read read 再 read」）
RECON_KINDS = ("list_dir", "read_file")

# 样本充足度策略。**这不是阈值**，只是「够不够拿来算分布」的门槛；
# 真实的 soft/hard 线仍然只能由人写进 budget_policy.json。
MIN_BASELINE_SAMPLES = 20

DEFAULT_POLICY_PATH = "budget_policy.json"


def load_policy(path=None):
    """读策略文件。没有文件 / 没有 limits → 全部 unknown（不猜）。"""
    p = path or DEFAULT_POLICY_PATH
    # 无论走哪条返回路径，limits 的形状必须一致（三层齐全），
    # 否则「没有策略文件」和「有策略文件但没填」会产出两种报告结构。
    empty = {l: {"soft": None, "hard": None, "per_scope": {}} for l in LAYERS}
    out = {"mode": MODE_SHADOW, "limits": empty, "source": None, "warnings": []}
    if not os.path.exists(p):
        out["warnings"].append("没有策略文件，所有限额记为 unknown：" + os.path.abspath(p))
        return out
    try:
        with open(p, "r", encoding="utf-8") as f:
            doc = json.load(f)
    except Exception as e:
        out["warnings"].append("策略文件不可读：" + repr(e)[:120])
        return out
    out["source"] = os.path.abspath(p)
    mode = str(doc.get("mode") or MODE_SHADOW)
    out["mode"] = mode if mode in (MODE_SHADOW, MODE_ENFORCE) else MODE_SHADOW
    if out["mode"] == MODE_ENFORCE:
        # 第一阶段不允许真拦截；即使策略写了 enforce，也降级并在报告里说明。
        out["warnings"].append("策略要求 enforce，但 0-1B 第一阶段只实现 shadow：已降级为 shadow")
        out["mode"] = MODE_SHADOW
        out["mode_requested"] = MODE_ENFORCE
    limits = doc.get("limits") or {}
    out["limits"] = {l: {"soft": None, "hard": None, "per_scope": {}} for l in LAYERS}
    for layer in LAYERS:
        spec = limits.get(layer) or {}
        soft = spec.get("soft")
        hard = spec.get("hard")
        out["limits"][layer] = {
            "soft": int(soft) if isinstance(soft, (int, float)) else None,
            "hard": int(hard) if isinstance(hard, (int, float)) else None,
            "per_scope": {str(k): v for k, v in (spec.get("per_scope") or {}).items()},
        }
    return out


def _limit_for(policy, layer, scope_id):
    spec = (policy.get("limits") or {}).get(layer) or {}
    per = spec.get("per_scope") or {}
    if scope_id in per:
        v = per[scope_id]
        if isinstance(v, dict):
            return (int(v["soft"]) if isinstance(v.get("soft"), (int, float)) else None,
                    int(v["hard"]) if isinstance(v.get("hard"), (int, float)) else None,
                    "per_scope")
        if isinstance(v, (int, float)):
            return None, int(v), "per_scope"
    return spec.get("soft"), spec.get("hard"), ("layer" if (spec.get("soft") or spec.get("hard")) else None)


# ---------------- worker 事件级进展 ----------------

def worker_progress(result_path):
    """读 worker 事件日志，逐次调用统计进展 / 侦察 / 干跑。"""
    out = {"calls": [], "progress_events": 0, "recon_events": 0, "failed_events": 0,
            "evidence_passed": 0, "submitted": False, "warnings": []}
    result_path = os.path.abspath(result_path)
    if not os.path.exists(result_path):
        out["warnings"].append("result 不存在：" + result_path)
        return out
    try:
        with open(result_path, "r", encoding="utf-8") as f:
            res = json.load(f)
    except Exception as e:
        out["warnings"].append("result 不可读：" + repr(e)[:120])
        return out
    events_dir = os.path.join(res.get("log_dir") or "", "events")
    if not os.path.isdir(events_dir):
        out["warnings"].append("没有事件日志目录：" + str(events_dir))
        return out

    cur = None
    for name in sorted(os.listdir(events_dir)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(events_dir, name), "r", encoding="utf-8") as f:
                ev = json.load(f)
        except Exception as e:
            out["warnings"].append("event 不可读 " + name + "：" + repr(e)[:100])
            continue
        kind = str(ev.get("kind") or "")
        payload = ev.get("payload") or {}
        if kind == "model_call":
            usage = payload.get("usage") or {}
            cur = {"step": payload.get("step"),
                   "input_tokens": ta._int_or_none(usage.get("prompt_tokens")),
                   "output_tokens": ta._int_or_none(usage.get("completion_tokens")),
                   "progress": 0, "recon": 0, "failed": 0, "actions": []}
            out["calls"].append(cur)
            continue
        if kind == "observation":
            # 权威结果在 observation 里：payload.action + payload.result.ok。
            # 动作事件（list_dir / write_file ...）只带请求参数，**没有 ok**，
            # 若照它统计会把每一次动作都误判成失败。
            action = str(payload.get("action") or "")
            res = payload.get("result") or {}
            if action not in PROGRESS_KINDS + RECON_KINDS:
                continue
            if cur is None:
                cur = _new_call()
                out["calls"].append(cur)
            cur["actions"].append(action)
            if not bool(res.get("ok")):
                cur["failed"] += 1
                out["failed_events"] += 1
            elif action in PROGRESS_KINDS:
                cur["progress"] += 1
                out["progress_events"] += 1
            else:
                cur["recon"] += 1
                out["recon_events"] += 1
        elif kind == "task_finished":
            for e in payload.get("evidence_results") or []:
                if isinstance(e, dict) and e.get("passed") is True:
                    out["evidence_passed"] += 1
            # submit 没有 observation（提交成功即结束回合），因此把「交差成功」记在当次调用上
            if "changed_resources" in payload:
                if cur is None:
                    cur = _new_call()
                    out["calls"].append(cur)
                cur["progress"] += 1
                cur["actions"].append("submit")
                out["progress_events"] += 1
                out["submitted"] = True
    return out


def _new_call():
    return {"step": None, "input_tokens": None, "output_tokens": None,
            "progress": 0, "recon": 0, "failed": 0, "actions": []}


def dry_streak(calls):
    """连续无进展的干跑统计（描述性，不设阈值）。"""
    longest = 0
    cur = 0
    tokens_in_dry = 0
    longest_tokens = 0
    cur_tokens = 0
    spend_without_progress = 0
    for c in calls:
        n = (c.get("input_tokens") or 0) + (c.get("output_tokens") or 0)
        if c.get("progress", 0) > 0:
            cur = 0
            cur_tokens = 0
        else:
            cur += 1
            cur_tokens += n
            spend_without_progress += n
            if cur > longest:
                longest = cur
                longest_tokens = cur_tokens
            tokens_in_dry += n
    return {"max_calls_without_progress": longest,
            "tokens_in_longest_dry_streak": longest_tokens,
            "tokens_spent_without_progress": spend_without_progress,
            "calls": len(calls),
            "progress_calls": sum(1 for c in calls if c.get("progress", 0) > 0)}


# ---------------- 三层 scope ----------------

def _scope(layer, scope_id):
    return {"layer": layer, "scope_id": scope_id, "calls": 0,
            "used_input_tokens": 0, "used_output_tokens": 0, "used_tokens": 0}


def build_scopes(sources):
    """从 token_account 的 reader 取记录，切出 reply / task / run 三层 scope。"""
    records = []
    for s in sources:
        records.extend(s.get("records") or [])
    replies, tasks, runs = [], {}, {}
    for r in records:
        run_id = str(r.get("run_id") or ta.UNKNOWN)
        task_id = str(r.get("task_id") or run_id)
        tin = r.get("input_tokens") or 0
        tout = r.get("output_tokens") or 0

        rep = _scope("reply", "%s/%s#%s" % (run_id, task_id, r.get("call_id")))
        rep.update({"calls": 1, "used_input_tokens": tin, "used_output_tokens": tout,
                    "used_tokens": tin + tout, "agent_id": r.get("agent_id"),
                    "role": r.get("role")})
        replies.append(rep)

        t = tasks.setdefault((run_id, task_id), _scope("task", "%s/%s" % (run_id, task_id)))
        t["calls"] += 1
        t["used_input_tokens"] += tin
        t["used_output_tokens"] += tout
        t["used_tokens"] += tin + tout

        u = runs.setdefault(run_id, _scope("run", run_id))
        u["calls"] += 1
        u["used_input_tokens"] += tin
        u["used_output_tokens"] += tout
        u["used_tokens"] += tin + tout
    return replies, list(tasks.values()), list(runs.values())


def judge(scope, policy):
    """对一个 scope 出影子结论。**永远 action='observe'。**"""
    soft, hard, limit_src = _limit_for(policy, scope["layer"], scope["scope_id"])
    used = scope["used_tokens"]
    would_warn = ta.UNKNOWN if soft is None else bool(used >= soft)
    would_abort = ta.UNKNOWN if hard is None else bool(used >= hard)
    return {
        "layer": scope["layer"],
        "scope_id": scope["scope_id"],
        "calls": scope["calls"],
        "used_input_tokens": scope["used_input_tokens"],
        "used_output_tokens": scope["used_output_tokens"],
        "used_tokens": used,
        "soft_limit_candidate": soft if soft is not None else ta.UNKNOWN,
        "hard_limit_candidate": hard if hard is not None else ta.UNKNOWN,
        "limit_source": limit_src or "none",
        "would_warn": would_warn,
        "would_abort": would_abort,
        "enforced": False,
        "action": "observe",   # shadow 阶段恒为 observe，绝不 abort
    }


def evaluate(sources, policy=None, progress=None):
    policy = policy or load_policy()
    replies, tasks, runs = build_scopes(sources)
    out = {
        "mode": policy.get("mode", MODE_SHADOW),
        "mode_requested": policy.get("mode_requested"),
        "policy_source": policy.get("source"),
        "policy_warnings": policy.get("warnings") or [],
        "enforcement": "shadow",
        "reply": [judge(s, policy) for s in replies],
        "task": [judge(s, policy) for s in tasks],
        "run": [judge(s, policy) for s in runs],
        "warnings": list(policy.get("warnings") or []),
    }
    if progress:
        out["work_progress"] = progress
    return out


# ---------------- 基线累积与分布（不做自动定线） ----------------

def baseline_rows(report):
    rows = []
    for layer in LAYERS:
        for b in report.get(layer) or []:
            rows.append({"layer": layer, "scope_id": b["scope_id"], "used_tokens": b["used_tokens"],
                         "calls": b["calls"]})
    return rows


def record_baseline(path, rows):
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    return len(rows)


def read_baseline(path):
    rows = []
    if not os.path.exists(path):
        return rows
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except Exception:
                    continue
    except Exception:
        return rows
    return rows


def observed_distribution(rows, layer):
    vals = sorted(int(r["used_tokens"]) for r in rows
                  if r.get("layer") == layer and isinstance(r.get("used_tokens"), int))
    n = len(vals)
    if n == 0:
        return {"layer": layer, "n": 0, "min": ta.UNKNOWN, "p50": ta.UNKNOWN,
                "p90": ta.UNKNOWN, "max": ta.UNKNOWN,
                "samples_sufficient": False}
    return {"layer": layer, "n": n, "min": vals[0], "p50": vals[n // 2],
            "p90": vals[min(n - 1, int(n * 0.9))], "max": vals[-1],
            # 样本够不够**只**决定「能不能拿这个分布去和人对线」，
            # 绝不自动生成 soft/hard —— 那仍然是人写进策略文件的事。
            "samples_sufficient": n >= MIN_BASELINE_SAMPLES,
            "min_samples_required": MIN_BASELINE_SAMPLES}


def render(report):
    lines = []
    lines.append("BUDGET SHADOW REPORT  mode=%s / enforcement=%s"
                 % (report.get("mode"), report.get("enforcement")))
    lines.append("=" * 52)
    for layer in LAYERS:
        items = report.get(layer) or []
        if not items:
            continue
        lines.append("")
        if layer == "reply":
            # 一次响应一个 scope，逐个列会刷屏；只给分布 + 最大的三条
            used = sorted((b["used_tokens"] for b in items), reverse=True)
            lines.append("[reply]  %d 个 scope（单次响应）" % len(items))
            lines.append("  used_tokens  max=%s  p50=%s  min=%s"
                         % (used[0], used[len(used) // 2], used[-1]))
            lines.append("  最大三条：")
            for b in sorted(items, key=lambda x: -x["used_tokens"])[:3]:
                lines.append("    %s -> %s tokens (in %s / out %s)"
                             % (b["scope_id"].split("#")[-1][:12], b["used_tokens"],
                                b["used_input_tokens"], b["used_output_tokens"]))
            continue
        lines.append("[" + layer + "]  %d 个 scope" % len(items))
        for b in items:
            lines.append("  %s" % b["scope_id"])
            lines.append("    calls                %s" % b["calls"])
            lines.append("    used_tokens          %s (in %s / out %s)"
                         % (b["used_tokens"], b["used_input_tokens"], b["used_output_tokens"]))
            lines.append("    soft_limit_candidate %s   [%s]"
                         % (b["soft_limit_candidate"], b["limit_source"]))
            lines.append("    hard_limit_candidate %s" % b["hard_limit_candidate"])
            lines.append("    would_warn=%s  would_abort=%s  enforced=%s  action=%s"
                         % (b["would_warn"], b["would_abort"], b["enforced"], b["action"]))
    wp = report.get("work_progress")
    if wp:
        lines.append("")
        lines.append("--- work_progress（花的钱有没有换来事）---")
        lines.append("  calls=%s progress_events=%s recon_events=%s failed_events=%s evidence_passed=%s"
                     % (len(wp.get("calls") or []), wp.get("progress_events"),
                        wp.get("recon_events"), wp.get("failed_events"), wp.get("evidence_passed")))
        ds = wp.get("dry_streak") or {}
        if ds:
            lines.append("  max_calls_without_progress   %s" % ds.get("max_calls_without_progress"))
            lines.append("  tokens_in_longest_dry_streak %s" % ds.get("tokens_in_longest_dry_streak"))
            lines.append("  tokens_spent_without_progress %s" % ds.get("tokens_spent_without_progress"))
    if report.get("warnings"):
        lines.append("")
        lines.append("--- warnings ---")
        for w in report["warnings"]:
            lines.append("  ! " + str(w))
    return "\n".join(lines)


# ---------------- CLI ----------------

def collect_sources(run_dirs=(), worker_results=(), review_dirs=()):
    return ta.collect(run_dirs, worker_results, review_dirs, ())


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="0-1B 影子预算（只计算，不拦截）")
    ap.add_argument("--run-dir", action="append", default=[])
    ap.add_argument("--worker-result", action="append", default=[])
    ap.add_argument("--review-dir", action="append", default=[])
    ap.add_argument("--policy", default="")
    ap.add_argument("--baseline-out", default="", help="把本报告的 scope 用量追加进基线 jsonl")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    sources = collect_sources(args.run_dir, args.worker_result, args.review_dir)
    policy = load_policy(args.policy or None)
    progress = None
    if args.worker_result:
        progress = worker_progress(args.worker_result[0])
        progress["dry_streak"] = dry_streak(progress["calls"])
    report = evaluate(sources, policy, progress)
    if args.baseline_out:
        n = record_baseline(args.baseline_out, baseline_rows(report))
        report["baseline_written"] = n
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
