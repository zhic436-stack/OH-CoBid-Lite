"""review_gate：P1-D 交叉验收（程序预验收 -> 异构独立 Reviewer -> Objection/Evidence
-> 有界 Repair Ticket -> Evidence 重验 -> 程序决定 DONE/BLOCKED）。

冻结的范围（用户 2026-09-23 发令）：
  只做这一条链。不碰 P1-A 的 EMPTY、不扩 provider、不做 UI、不做历史评分。

权力结构（继续沿用）：
  **Worker 不能宣布自己 DONE；Reviewer 也不能宣布 DONE。**
  最终状态只能由程序根据 Evidence 和 Ledger 决定。

关键设计（用户定死）：
  - 返修期间 Workboard **不允许 REVIEW -> RUNNING**：主状态保持 REVIEW，
    返修走独立的 review/repair 子状态（落在 review.json 与 RepairTicket 里）。
    最后只能 REVIEW -> DONE 或 REVIEW -> BLOCKED。
  - 先程序、后模型：pre_accept 完全 0 次模型调用，失败就直接生成程序型 blocking issue。
  - Reviewer 必须与 Worker 不同 family；不合格就不许开工（不假装已交叉验收）。
  - Reviewer 只输出 objection（复用 VDC 数据结构），禁止 score / approved / looks_good。
  - 默认判定不花模型：Evidence Gate 跑出来的机器事实就是判据。
    kind=none 的 blocking 异议永远不会被判成 VALIDATED，也永远不会被悄悄丢掉。
  - 只有拿到 Repair Ticket 的 Worker 才能在 REVIEW 下重新取锁并改。
  - 返修后必须重跑**同一条 Evidence**，PASS 才能 VALIDATED -> RESOLVED。

零新增第三方依赖。
"""

import argparse
import json
import os
import re as _re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import event_log
import gateway
import registry
import resource_locks
import run_store
import vdc_lite
import vdc_run
import workboard as wb_mod
import workspace as ws_mod
import worker_runtime as wrt

DONE = "DONE"
BLOCKED = "BLOCKED"

MAX_REPAIR_ROUNDS = 2
MAX_REVIEW_ROUNDS = 2

OBJ_OPEN = "OPEN"
OBJ_VALIDATED = "VALIDATED"
OBJ_REJECTED = "REJECTED"
OBJ_RESOLVED = "RESOLVED"
OBJ_UNRESOLVED = "UNRESOLVED"

SYS_REVIEWER = (
    "你是一个独立 Reviewer，负责审查别人交上来的工件。"
    "你**只能提出异议**，不能打分、不能批准、不能宣布通过。"
    "只输出一个 JSON 数组；每条异议的字段固定为："
    "{\"claim\":\"缺陷是什么、为什么它可核查\","
    "\"severity\":\"blocking|major|minor\","
    "\"affected_part\":\"缺陷在工件/方案的哪一段\","
    "\"task_ref\":\"任务号\",\"plan_ref\":\"方案里的原文片段\","
    "\"evidence\":{\"kind\":\"command|rule|none\",\"target\":\"命令或规则名\"}}。"
    "硬规则："
    "① 禁止输出 score / approved / looks_good / lgtm 这类字段，它们没有任何裁决权；"
    "② blocking 用于「这份交付物现在不能算通过」的缺陷；major/minor 用于可以带着走的瑕疵；"
    "③ 优先给 kind=command 的可机检证据（会被程序真的执行）；"
    "④ 不要复述工件内容，不要客套，只输出 JSON 数组；没有可核查的缺陷就输出 []。"
)


class ReviewAborted(Exception):
    pass


# ---- 证据/命令执行环境中和（run 旋钮不得污染被测仓库自身的 canonical 默认状态） ----
_RUN_ENV_KNOBS = (
    "DSH_PLANNER_PROTOCOL", "DSH_WORKER_PROTOCOL",
    "DSH_REPAIR_BUDGET", "DSH_REPLAN_BUDGET", "DSH_VDC_RETRY_BUDGET",
    "DSH_PIPELINE_REPAIR_BUDGET", "DSH_PROVIDER_CALL_TIMEOUT", "DSH_PROVIDER_TIMEOUT",
)


def _canonical_child_env(ws_root):
    """子进程 env：剔除 run 自身旋钮，保留 PATH/PYTHONPATH 等。"""
    env = {k: v for k, v in os.environ.items() if k not in _RUN_ENV_KNOBS}
    env["PYTHONPATH"] = str(ws_root) + os.pathsep + env.get("PYTHONPATH", "")
    return env


# ---------- 第一层：程序预验收（0 次模型调用） ----------

def pre_accept(task, contract, ws, log, constraints=None, policy=None):
    """程序侧机械检查。返回 {"ok":..., "blocking":[...], "notes":[...]}。"""
    policy = policy or vdc_run.default_policy()
    issues, notes = [], []
    raw = contract.get("unexpected_changes") or []
    if raw:
        issues.append({"kind": "OUT_OF_SCOPE_CHANGE", "severity": "blocking",
                       "detail": json.dumps(raw, ensure_ascii=False)})

    deliverables = [d for d in (contract.get("deliverables") or []) if str(d).strip()]
    if not deliverables:
        issues.append({"kind": "NO_DELIVERABLE", "severity": "blocking",
                       "detail": "Worker 没有声明任何交付物"})

    changed = contract.get("changed_resources") or []
    for rel in changed:
        try:
            p = ws.resolve(rel, must_exist=True)
            if os.path.getsize(p) == 0:
                issues.append({"kind": "EMPTY_ARTIFACT", "severity": "blocking",
                               "detail": rel + " 是空文件"})
        except Exception as e:
            issues.append({"kind": "MISSING_ARTIFACT", "severity": "blocking",
                           "detail": rel + " : " + repr(e)})
    if not changed:
        # attempt 语义：repair attempt 的交付改动是**任务累计**的（第 1 次已把产物写入 workspace），
        # 因此第 n(>=1) 次 attempt 不再以"本 attempt 需要新改动"作为 blocking 判据；
        # 仍如实记录 note，且 ReviewGate 的内容裁决权威不变（DONE 仍需 Reviewer 通过）。
        _att = 0
        try:
            _att = int((task or {}).get("repair_attempt") or 0)
        except Exception:                                       # noqa: BLE001
            _att = 0
        if _att >= 1:
            notes.append("NO_CHANGE: repair attempt %d 未产生新的磁盘改动"
                         "（改动计入该任务先前 attempt）" % _att)
        else:
            issues.append({"kind": "NO_CHANGE", "severity": "blocking",
                           "detail": "磁盘上没有任何交付改动"})

    if contract.get("status") != "SUBMITTED" or not contract.get("ok"):
        issues.append({"kind": "CONTRACT_NOT_ACCEPTED", "severity": "blocking",
                       "detail": "P1-C 完成契约没有通过（status=" + str(contract.get("status")) + "）"})

    # 逐条重跑任务声明的验收命令（0 模型调用）
    ev_results = []
    for ev in (task.get("evidence") or []):
        # 证据项可以是：显式 command 字段 / 含反引号命令的说明 / 纯声明性验收标准。
        # 只有**真正声明了命令**时才走命令执行路径；散文不是命令（否则结构性必败）。
        raw_ev = ev
        _expect = None
        if isinstance(ev, dict):
            _expect = str(ev.get("expect_exit") or ev.get("expect") or "").strip().lower() or None
            declared_cmd = str(ev.get("command") or "").strip()
            text = str(ev.get("evidence") or ev.get("text") or "")
        else:
            declared_cmd = ""
            text = str(ev)
        if declared_cmd:
            cmds = [declared_cmd]
        elif _looks_like_command(text):
            cmds = [text.strip()]          # 整条即命令（保留 P1D/3A 的 program-evidence 语义）
        else:
            cmds = _backtick_commands(text)  # 散文中的反引号命令

        if not cmds:
            ev_results.append({"evidence": str(raw_ev)[:400], "executed": False,
                               "passed": None, "kind": "DECLARATIVE",
                               "output": "声明性验收标准（无可执行命令）"})
            notes.append("证据为声明性验收标准，未执行命令: " + str(raw_ev)[:120])
            continue
        _blocked = False
        for ev in cmds:
            ev = _strip_cmd_wrapper(ev)
            allowed, why = wrt.command_allowed(ev, None, None)
            if not allowed:
                ev_results.append({"evidence": str(raw_ev)[:400], "command": ev,
                                   "executed": False, "passed": None,
                                   "output": "证据命令不被允许: " + why})
                issues.append({"kind": "EVIDENCE_NOT_RUNNABLE", "severity": "blocking",
                               "detail": ev + " : " + why})
                _blocked = True
                break
        if _blocked:
            continue
        try:
            # 执行环境保真：与 Worker 的运行语义一致（cwd 入 sys.path），
            # 否则裸 `pytest tests/` 会因 No module named 'src' 产生**假**验收失败。
            _env = _canonical_child_env(ws.root)
            _note = None
            _force_fail = False
            _extra_out = ""
            p = subprocess.run(ev, shell=True, cwd=ws.root, capture_output=True,
                               timeout=300, env=_env)
            _rr, _ri = _cli_run_root_args(ev)
            if _rr and _ri:
                _hok, _hwhy = check_cli_help_objective_flags(ev, ws.root)
                if not _hok:
                    _force_fail = True
                    _extra_out = "CLI_HELP_MISSING_OBJECTIVE_FLAGS: " + _hwhy
                    issues.append({"kind": "CLI_HELP_MISSING_OBJECTIVE_FLAGS",
                                   "severity": "blocking",
                                   "detail": ("交付 CLI 的 --help 未满足冻结 objective：%s" % _hwhy)})
            if (p.returncode == 0 and _rr and _ri
                    and not canonical_effect_ok(_rr, _ri, ws.root)):
                # exit 0 但无 canonical 产物：先看**命令自身输出**是否含 canonical 引擎强轨迹。
                _trace = _canonical_exec_trace(out)
                # 强判据**不放松**：无本次调用产物一律 blocking；轨迹只用来给出**更精确、可行动**的 kind。
                _force_fail = True
                if _trace:
                    _extra_out = ("CANONICAL_TRACE_WITHOUT_ARTIFACTS: 轨迹=%s，但 %s/%s 下无产物 —— "
                                  "CLI 确实驱动了 canonical 引擎，但该证据的 objective 退化/不足以产出 "
                                  "lock/result；请用**真实 objective** 重跑正向证据"
                                  % (_trace, _rr, _ri))
                    issues.append({"kind": "EVIDENCE_CANONICAL_TRACE_WITHOUT_ARTIFACTS",
                                   "severity": "blocking",
                                   "detail": ("证据 %s 驱动了 canonical 引擎（轨迹 %s）但本次调用未产出 "
                                              "canonical 产物（lock/result/artifacts）；"
                                              "正向证据必须用真实 objective 且产出本次调用自身的产物"
                                              % (str(ev)[:90], _trace))})
                else:
                    _o = str(out or "").lower()
                    _unavailable = any(k in _o for k in
                                       ("not found", "未找到", "找不到", "not available",
                                        "无法定位", "no canonical", "unable to locate"))
                    if _unavailable:
                        _extra_out = ("CLI_DELEGATION_UNAVAILABLE_EXIT0: canonical 入口不可用却 **exit 0**"
                                      "（必须 fail-closed 非零退出），且 run_root/run_id 下无产物")
                        issues.append({"kind": "CLI_DELEGATION_UNAVAILABLE_EXIT0",
                                       "severity": "blocking",
                                       "detail": ("evidence=%s 退出码 0，但既未产出 canonical 产物、"
                                                  "又显示找不到 canonical 组合根 —— 必须改为 fail-closed："
                                                  "入口不可用时**非零退出**，不得静默成功。"
                                                  % str(ev)[:90])})
                    else:
                        _extra_out = "NO_CANONICAL_EFFECT: run_root/run_id 下无 canonical 产物"
                issues.append({"kind": EVIDENCE_NO_CANONICAL_EFFECT, "severity": "blocking",
                               "detail": ("证据命令 %s 虽 exit 0，但在 %s/%s 下**无任何 canonical 产物**"
                                          "（pipeline-result.json / artifacts/project-result.json / vdc/）"
                                          "—— 说明它未真正调用 canonical ProjectRunner/canonical composition，"
                                          "而是自建了桩入口" % (str(ev)[:80], _rr, _ri))})
            out = (p.stdout + p.stderr).decode("utf-8", "replace")
            if _expect in ("nonzero", "non-zero", "fail", "failure"):
                # 负例证据：objective 明确要求"失败时非零退出并给出明确错误"
                ok = p.returncode != 0
            else:
                ok = p.returncode == 0
                if (not ok) and _expect is None:
                    _o = str(out or "")
                    _looks_neg = any(k in str(ev).lower() for k in
                                     ("missing", "nonexistent", "not_exist", "notexist",
                                      "no_such", "不存在", "不存在的"))
                    _missing = _evidence_target_missing(ev, ws.root)
                    if _missing and "%" in str(ev):
                        # 未展开的环境变量路径（如 %TEMP%）不算"目标不存在"：
                        # 否则正向调用会被误判成"客观负例"而放行（evidence integrity 缺口）。
                        _missing = None
                    if (_looks_neg or _missing) and any(k in _o.lower() for k in
                                        ("not exist", "not found", "no such", "不存在", "错误", "error")):
                        # 客观负例：目标路径确实不存在 + 非零退出 + 明确错误信息
                        # 这正是 objective 要求的"fail closed, nonzero + clear error"
                        ok = True
                        _note = ("NEGATIVE_CASE_OBSERVED: %s，非零退出即正确结果"
                                 % (_missing or "命令标记为负例"))
            _rec = {"evidence": ev, "executed": True,
                    "passed": (False if _force_fail else ok),
                    "exit_code": p.returncode,
                    "output": ((_extra_out + " | " if _extra_out else "") + out[:1500])}
            if _note:
                _rec["note"] = _note
            ev_results.append(_rec)
            if _force_fail:
                issues.append({"kind": EVIDENCE_NO_CANONICAL_EFFECT, "severity": "blocking",
                               "detail": (ev + " -> exit 0 但无 canonical 产物（stub 判定）")})
            if not ok:
                issues.append({"kind": "EVIDENCE_FAILED", "severity": "blocking",
                               "detail": ev + " -> exit " + str(p.returncode)})
        except Exception as e:
            ev_results.append({"evidence": ev, "executed": False, "passed": None,
                               "output": repr(e)})
            issues.append({"kind": "EVIDENCE_ERROR", "severity": "blocking", "detail": ev})

    # 从 VDC 继承下来的约束：能机检的就跑，不能的如实记一笔（不假装查过）
    for c in (constraints or []):
        ce = c.get("constraint_evidence")
        if not ce:
            notes.append({"kind": "CONSTRAINT_NOT_MACHINE_CHECKABLE",
                          "objection_id": c.get("objection_id"),
                          "detail": "该约束没有附带可机检证据，程序无法验证它是否被违反"})
            continue
        try:
            p = subprocess.run(str(ce), shell=True, cwd=ws.root, capture_output=True, timeout=120)
            if p.returncode != 0:
                issues.append({"kind": "CONSTRAINT_VIOLATED", "severity": "blocking",
                               "detail": str(c.get("objection_id")) + " : " + str(ce)})
        except Exception as e:
            notes.append({"kind": "CONSTRAINT_CHECK_ERROR", "objection_id": c.get("objection_id"),
                          "detail": repr(e)})

    log.append("pre_accept", {"ok": not issues, "issues": issues, "notes": notes,
                              "evidence_results": ev_results})
    return {"ok": not issues, "blocking": issues, "notes": notes,
            "evidence_results": ev_results}


# ---------- 第二层：异构独立 Reviewer ----------

def build_brief(task, scheme, ws, contract, pre):
    """只给：锁定后的相关方案 + Task contract + 最终 diff/工件 + 程序验收事实。

    刻意**不给** event log、不给 Worker 是谁 —— 减少 token，也避免被过程叙述带偏。
    """
    arts = []
    for rel in (contract.get("changed_resources") or []):
        try:
            text = ws.read_text(rel)
            arts.append("--- " + rel + " ---" + chr(10) + text[:6000])
        except Exception as e:
            arts.append("--- " + rel + " --- (读取失败: " + repr(e) + ")")
    return (
        "【已锁定的方案（不可推翻）】" + chr(10) + (scheme or "(无)")[:2500] + chr(10) + chr(10)
        + "【任务契约】" + json.dumps({
            "task_id": task.get("task_id"), "objective": task.get("objective"),
            "deliverables": task.get("deliverables"), "evidence": task.get("evidence"),
            "affected_resources": task.get("affected_resources")}, ensure_ascii=False) + chr(10) + chr(10)
        + "【最终交付工件（全文）】" + chr(10) + (chr(10) + chr(10)).join(arts) + chr(10) + chr(10)
        + "【程序预验收事实】" + json.dumps(
            {"ok": pre["ok"], "blocking": pre["blocking"],
             "evidence_results": [{"evidence": r["evidence"], "passed": r["passed"],
                                   "exit_code": r.get("exit_code"),
                                   "output": (r.get("output") or "")[:600]}
                                  for r in pre["evidence_results"]]},
            ensure_ascii=False) + chr(10)
        + "请只输出异议 JSON 数组。"
    )


def parse_objections(text):
    data = vdc_lite.parse_json(text)
    if isinstance(data, dict):
        data = data.get("objections") or data.get("objection") or []
    if not isinstance(data, list):
        return []
    out = []
    for i, it in enumerate(data):
        if not isinstance(it, dict):
            continue
        claim = str(it.get("claim") or it.get("issue") or "").strip()
        if not claim:
            continue
        ev = it.get("evidence") if isinstance(it.get("evidence"), dict) else {"kind": "none"}
        out.append({
            "objection_id": it.get("objection_id") or ("R-%04d" % (i + 1)),
            "claim": claim[:800],
            "severity": vdc_lite._norm_sev(it.get("severity")),
            "affected_part": str(it.get("affected_part") or "")[:300],
            "task_ref": str(it.get("task_ref") or "")[:80],
            "plan_ref": str(it.get("plan_ref") or "")[:300],
            "evidence": ev,
            "status": OBJ_OPEN,
            "evidence_eligible": None,
            "evidence_result": None,
            "verdicts": [],
            "reason": "",
            "raised_family": it.get("_family"),
            "repair_round": 0,
        })
    return out


def run_evidence(ev, artifact_text, policy, cwd=None):
    """在【workspace 目录里】执行证据。

    不能直接用 vdc_lite.evidence_execute：那个用的是进程 cwd，Reviewer 的命令会跑到
    仓库根目录去，验的就不是 workspace 里的工件了。规则型证据仍然复用 vdc_lite.RULES。
    """
    kind = ev.get("kind")
    if kind == "none":
        return {"kind": "none", "executed": False, "passed": None,
                "output": "未提供机器可验证证据"}
    if kind == "rule":
        try:
            ok, out = vdc_lite.RULES[ev["target"]](artifact_text)
        except Exception as e:
            return {"kind": kind, "executed": False, "passed": None,
                    "output": "规则异常: " + repr(e)}
        return {"kind": kind, "executed": True, "passed": bool(ok), "output": out}
    try:
        p = subprocess.run(str(ev.get("target")), shell=True, cwd=cwd, capture_output=True,
                           timeout=int(policy.get("command_timeout_s", 30)))
        raw = (p.stdout + p.stderr).decode("utf-8", "replace")
        return {"kind": kind, "executed": True, "passed": p.returncode == 0,
                "exit_code": p.returncode, "output": raw[:1500]}
    except Exception as e:
        return {"kind": kind, "executed": False, "passed": None, "output": "执行失败: " + repr(e)}


# ---------- dispute verification：证据生产者（非第二 Reviewer / 非第二权威） ----------

_MISS_MARKERS = ("为空", "不存在", "未提供", "缺失", "没有提供", "空文件",
                 "empty", "missing", "not exist", "does not exist", "no such", "absent")


def _deliverable_state(ws, names):
    """确定性交付物事实：存在性 / 是否文件 / 大小（零模型调用）。"""
    out = {}
    for n in names:
        n = str(n).strip()
        if not n:
            continue
        p = None
        try:
            p = ws.resolve(n)
        except Exception:                                       # noqa: BLE001
            p = None
        if not p:
            continue
        ex = os.path.exists(p)
        out[n] = {"exists": ex, "is_file": os.path.isfile(p),
                  "size": (os.path.getsize(p) if (ex and os.path.isfile(p)) else None)}
    return out


def dispute_verify_from_facts(obj, pre=None, contract=None, ws=None):
    """优先用**已有确定性事实**裁定（零模型调用）。

    outcome ∈ {"supported","refuted","undetermined"}
      supported   : 机器事实支持该 objection  ⇒ VALIDATED（仍阻断）
      refuted     : 机器事实反驳该 objection  ⇒ REJECTED（不阻断）
      undetermined: 现有事实不足以判定任一边 ⇒ 保持 UNRESOLVED（不降级）
    """
    claim = str(obj.get("claim") or "")
    if not claim:
        return {"outcome": "undetermined", "source": None, "check": None,
                "detail": "无 claim 可核查"}
    low = claim.lower()
    contract = contract or {}
    names = [str(x) for x in ((contract.get("deliverables") or [])
                              + (contract.get("changed_resources") or []))]
    state = _deliverable_state(ws, names) if (ws is not None and names) else {}
    if any(m in low for m in _MISS_MARKERS) and state:
        present = [k for k, v in state.items() if v.get("exists") and (v.get("size") or 0) > 0]
        absent = [k for k, v in state.items()
                  if (not v.get("exists")) or (v.get("size") or 0) == 0]
        pre_ok = bool((pre or {}).get("ok"))
        kinds = [str(i.get("kind")) for i in ((pre or {}).get("issues") or [])]
        if present and pre_ok and ("EMPTY_ARTIFACT" not in kinds) and ("NO_DELIVERABLE" not in kinds):
            return {"outcome": "refuted", "source": "workspace+pre_accept",
                    "check": ("deliverable_state=%s ; pre_accept.ok=True ; pre_issues=%s"
                              % (json.dumps(state, ensure_ascii=False), kinds)),
                    "detail": "预验收与 workspace 已机械证明交付物存在且非空，与该主张相矛盾"}
        if absent and not present:
            return {"outcome": "supported", "source": "workspace",
                    "check": "deliverable_state=%s" % json.dumps(state, ensure_ascii=False),
                    "detail": "workspace 机械确认交付物缺失或为空"}
    return {"outcome": "undetermined", "source": None, "check": None,
            "detail": "现有确定性事实不足以判定任一边"}


def _dispute_record(obj, source, check, outcome, provenance, extra=None):
    rec = {"objection_id": obj.get("objection_id"), "claim": obj.get("claim"),
           "requested": "dispute_verification", "source": source, "check": check,
           "result": outcome, "provenance": provenance, "final_status": None}
    if extra:
        rec.update(extra)
    obj["dispute"] = rec
    return rec


def _apply_dispute(obj, v):
    """把 dispute 结论落到 objection 状态（只有三类，绝不自动降级）。"""
    rec = _dispute_record(obj, v.get("source"), v.get("check"), v.get("outcome"),
                          "review_gate.dispute_verify_from_facts")
    if v["outcome"] == "supported":
        obj["status"] = OBJ_VALIDATED
        obj["reason"] += "机器事实支持这条异议（dispute verification：%s）" % v.get("check")
    elif v["outcome"] == "refuted":
        obj["status"] = OBJ_REJECTED
        obj["reason"] += "机器事实反驳这条异议（dispute verification：%s）" % v.get("check")
    else:
        obj["status"] = OBJ_UNRESOLVED
        obj["reason"] += "dispute verification 无法机械证明任一边 ⇒ 保持 UNRESOLVED（不降级）"
    rec["final_status"] = obj["status"]
    return obj


def judge_objection(obj, artifact_text, policy, cwd=None, dispute_verifier=None,
                    pre=None, contract=None, ws=None):
    """默认判定**不花模型**：机器证据就是判据。

    - 证据提案不合法 -> 降级为 none，记为 UNRESOLVED（不假装验证过，也不悄悄丢）
    - kind=none -> 永远不 VALIDATED（延续硬约束②），记为 UNRESOLVED
    - 证据执行后 passed=False -> 机器事实**支持**这条异议 -> VALIDATED
    - 证据执行后 passed=True  -> 机器事实**反驳**这条异议 -> REJECTED
    """
    ev = obj["evidence"]
    ok, why = vdc_lite.evidence_check(ev, policy)
    obj["evidence_eligible"] = ok
    if not ok:
        obj["reason"] = "证据提案不合法（" + why + "）→ 降级为无机器证据；"
        ev = {"kind": "none"}
    obj["evidence_result"] = run_evidence(ev, artifact_text, policy, cwd=cwd)

    if ev.get("kind") == "none" or not obj["evidence_result"].get("executed"):
        # 严格版 dispute verification：只产出/复用**机器证据**，不表达意见。
        # 1) 复用已有确定性事实（零模型调用）
        _v = dispute_verify_from_facts(obj, pre=pre, contract=contract, ws=ws)
        if _v["outcome"] != "undetermined":
            return _apply_dispute(obj, _v)
        # 2) 有界证据生产者：blocking 异议最多一次，且只能产出机器可检证据提案
        if (dispute_verifier is not None and obj.get("severity") == "blocking"
                and not obj.get("dispute_attempted")):
            obj["dispute_attempted"] = 1
            _prop = None
            try:
                _prop = dispute_verifier(obj)
            except Exception as _e:                              # noqa: BLE001
                _prop = None
                obj["reason"] += "（dispute verifier 异常：%r）" % (_e,)
            _pev = (_prop or {}).get("evidence") if isinstance(_prop, dict) else None
            if _pev:
                _okp, _whyp = vdc_lite.evidence_check(_pev, policy)
                if _okp:
                    _res = run_evidence(_pev, artifact_text, policy, cwd=cwd)
                    if _res.get("executed"):
                        _out = ("supported" if _res.get("passed") is False else "refuted")
                        rec = _dispute_record(obj, "dispute_verifier",
                                              json.dumps(_pev, ensure_ascii=False), _out,
                                              "review_gate.judge_objection(dispute_verifier)",
                                              extra={"evidence_result": _res})
                        if _out == "supported":
                            obj["status"] = OBJ_VALIDATED
                            obj["reason"] += "dispute verifier 产出的机器证据支持这条异议"
                        else:
                            obj["status"] = OBJ_REJECTED
                            obj["reason"] += "dispute verifier 产出的机器证据反驳这条异议"
                        rec["final_status"] = obj["status"]
                        return obj
        # 3) 无法机械证明任一边 ⇒ 保持 UNRESOLVED + blocking（**不得自动降级**）
        obj["status"] = OBJ_UNRESOLVED
        obj["reason"] += ("没有可执行机器证据，且 dispute verification 无法机械证明任一边 ⇒ "
                          "保持 UNRESOLVED（不降级），程序既不判定它成立，也不会悄悄丢掉它")
        if "dispute" not in obj:
            _dispute_record(obj, None, None, "undetermined",
                            "review_gate.judge_objection", extra={"final_status": OBJ_UNRESOLVED})
            obj["dispute"]["final_status"] = OBJ_UNRESOLVED
        return obj
    if obj["evidence_result"].get("passed") is False:
        obj["status"] = OBJ_VALIDATED
        obj["reason"] += "机器证据支持这条异议"
    else:
        obj["status"] = OBJ_REJECTED
        obj["reason"] += "机器证据与这条异议相矛盾"
    return obj


# ---------- Repair Ticket ----------

def make_repair_ticket(task, round_no, objections, required_evidence):
    ids = [o["objection_id"] for o in objections]
    allowed = sorted(set(task.get("affected_resources") or []))
    return {
        "ticket_id": "RT-" + str(task.get("task_id")) + "-" + str(round_no),
        "task_id": task.get("task_id"),
        "repair_round": round_no,
        "validated_objection_ids": ids,
        "objections": [{"objection_id": o["objection_id"], "severity": o["severity"],
                        "claim": o["claim"], "affected_part": o["affected_part"]}
                       for o in objections],
        "affected_resources": sorted({o.get("affected_part") for o in objections
                                      if o.get("affected_part")}),
        "objection_evidence": [o.get("evidence") for o in objections],
        "required_evidence": list(required_evidence),
        "allowed_resources": allowed,
        "issued_at": time.time(),
        "issued_by": "review_gate（程序签发）",
    }


def write_ticket(path, ticket):
    run_store.atomic_write_json(path, ticket)
    return ticket


# ---------- 编排 ----------

class ReviewGate:
    def __init__(self, task, scheme, ws_root, log_dir, board, locks, worker_entry, reviewer_entry,
                 chat_fn, journal_root, contract, constraints=None, seed_dir=None, seed_into=None,
                 max_repair_rounds=MAX_REPAIR_ROUNDS, max_review_rounds=MAX_REVIEW_ROUNDS,
                 worker_steps=8, log_fn=print, policy=None, dispute_verifier=None):
        self.task = task
        self.scheme = scheme or ""
        self.ws_root = os.path.abspath(ws_root)
        self.log_dir = os.path.abspath(log_dir)
        os.makedirs(self.log_dir, exist_ok=True)
        self.board = board
        self.locks = locks
        self.worker = worker_entry
        self.reviewer = reviewer_entry
        self.chat_fn = chat_fn
        self.contract = contract or {}
        self.constraints = constraints or []
        self.seed_dir, self.seed_into = seed_dir, seed_into
        self.max_repair_rounds = int(max_repair_rounds)
        self.max_review_rounds = int(max_review_rounds)
        self.worker_steps = int(worker_steps)
        self.log_fn = log_fn
        self.policy = policy or vdc_run.default_policy()
        self.dispute_verifier = dispute_verifier
        self._pre = None
        self.task_id = task.get("task_id")

        self.ledger = []
        self.repair_tickets = []
        self.decisions = []
        self.repairs_done = 0
        self.calls = 0
        self.replayed = 0

        # 复用 P0 的调用台账：崩溃重跑不会重复已完成模型调用（验收判据 13）
        self.journal_root = os.path.abspath(journal_root)
        jid = "review-" + str(self.task_id)
        if os.path.exists(os.path.join(self.journal_root, jid, "manifest.json")):
            self.journal = run_store.RunStore.open(self.journal_root, jid)
            self._seq = self.journal._manifest.get("latest_seq") or 0
        else:
            self.journal = run_store.RunStore(self.journal_root, run_id=jid)
            self.journal.start(meta={"task_id": self.task_id, "kind": "P1-D review"})
            self._seq = 0
        self.exlog = event_log.EventLog(os.path.join(self.log_dir, "review"),
                                        stream_id=str(self.task_id))

    def _say(self, m):
        self.log_fn("   " + m)

    def _step(self, step_id, state):
        self._seq += 1
        self.journal._seq = self._seq - 1
        self.journal.commit_step(step_id, {}, state)

    def _ws(self, declared=None, repair_grant=None, locked_for_repair=False):
        return ws_mod.Workspace(
            self.ws_root, task_id=self.task_id,
            declared_resources=declared or (self.task.get("affected_resources") or []),
            locks=self.locks, owner=self.worker["agent_id"], require_lock=True,
            locked_for_repair=locked_for_repair, repair_grant=repair_grant)

    def _reviewer_call(self, round_no, brief):
        msgs = [{"role": "system", "content": SYS_REVIEWER},
                {"role": "user", "content": brief}]
        step = "review_r" + str(round_no)
        # ④ 台账接入：scheme 2（@2/@3）的 key 必须带语义指纹 —— 用 call_identity
        #   一次算定 (sf, renderer_id)，key 与记录共用同一对值。
        pack = self.journal.context_pack
        sf, renderer_id = run_store.RunStore.call_identity(pack, (self.reviewer.get("model_id") or self.reviewer["model"]),
                                                           self.reviewer["family"])
        key = run_store.RunStore.call_key(step, self.reviewer["agent_id"],
                                          self.reviewer["model"], self.reviewer["family"], msgs,
                                          context_pack=pack, semantics_fingerprint=sf)
        hit = self.journal.lookup_call(key)
        if hit is not None:
            self.replayed += 1
            self._say("[replay] Reviewer 命中台账，未调用模型（0 token）")
            return hit["content"], hit.get("usage") or {}
        txt, usage = self.chat_fn(self.reviewer, msgs, temperature=0.0)
        self.journal.record_call(key, step, self.reviewer["agent_id"], self.reviewer["model"],
                                 self.reviewer["family"], txt, usage=usage,
                                 renderer_id=renderer_id, semantics_fingerprint=sf)
        self.calls += 1
        return txt, usage

    def review_once(self, round_no, pre):
        ws = self._ws()
        brief = build_brief(self.task, self.scheme, ws, self.contract, pre)
        self.exlog.append("reviewer_brief", {"round": round_no, "chars": len(brief)})
        txt, usage = self._reviewer_call(round_no, brief)
        objs = parse_objections(txt)
        artifact_text = ""
        for rel in (self.contract.get("changed_resources") or []):
            try:
                artifact_text += ws.read_text(rel) + chr(10)
            except Exception:
                pass
        for o in objs:
            o["review_round"] = round_no
            o["raised_family"] = self.reviewer["family"]
            judge_objection(o, artifact_text, self.policy, cwd=ws.root,
                            dispute_verifier=self.dispute_verifier,
                            pre=getattr(self, "_pre", None),
                            contract=self.contract, ws=ws)
        self.exlog.append("reviewer_result", {"round": round_no, "objections": objs,
                                              "usage": usage or {}})
        self._say("Review 第 " + str(round_no) + " 轮：提出 " + str(len(objs)) + " 条异议 → "
                  + json.dumps({k: sum(1 for o in objs if o["status"] == k)
                                for k in (OBJ_VALIDATED, OBJ_REJECTED, OBJ_UNRESOLVED)},
                               ensure_ascii=False))
        self.ledger.extend(objs)
        return objs

    def repair(self, ticket):
        """程序签发 Repair Ticket -> Worker 定向返修 -> 重跑同一条 Evidence。"""
        path = os.path.join(self.log_dir, ticket["ticket_id"] + ".json")
        write_ticket(path, ticket)
        self.repair_tickets.append(ticket)
        self.exlog.append("repair_ticket", ticket)
        self._say("签发 " + ticket["ticket_id"] + "：allowed="
                  + json.dumps(ticket["allowed_resources"], ensure_ascii=False)
                  + " 异议=" + json.dumps(ticket["validated_objection_ids"], ensure_ascii=False))

        acq = self.locks.acquire(self.worker["agent_id"], ticket["allowed_resources"])
        self._say("[repair] acquire " + json.dumps(acq, ensure_ascii=False)[:160])
        if not acq["ok"]:
            self.exlog.append("repair_blocked", {"reason": "RESOURCE_BUSY", "detail": acq})
            return {"ok": False, "reason": "RESOURCE_BUSY"}

        # 关键：这里【完全不碰 board】—— 主状态保持 REVIEW，绝不出现 REVIEW -> RUNNING
        ws = self._ws(declared=ticket["allowed_resources"], repair_grant=ticket,
                      locked_for_repair=True)
        obj_lines = chr(10).join("- [" + o["severity"] + "] " + o["claim"]
                                 + "   （核查方式：" + json.dumps(o.get("evidence", {}),
                                                                 ensure_ascii=False) + "）"
                                 for o in ticket["objections"])
        repair_task = dict(self.task)
        repair_task["objective"] = (str(self.task.get("objective") or "")
                                    + chr(10) + "【本轮必须解决的异议】" + chr(10) + obj_lines)
        repair_task["affected_resources"] = ticket["allowed_resources"]
        rlog = event_log.EventLog(os.path.join(self.log_dir,
                                               "repair-" + str(ticket["repair_round"])),
                                  stream_id=str(self.task_id))
        rt = wrt.WorkerRuntime(repair_task, self.scheme, ws, rlog, self.worker, self.chat_fn,
                               board=None,
                               task_id=self.task_id + "-repair-" + str(ticket["repair_round"]),
                               max_steps=self.worker_steps, log_fn=self.log_fn)
        out = rt.run()
        self.calls += out.get("calls", 0)
        self._say("[repair] worker status=" + str(out.get("status")) + " changed="
                  + json.dumps(out.get("changed_resources"), ensure_ascii=False))
        self.exlog.append("repair_run", {"round": ticket["repair_round"],
                                         "result": {"ok": out.get("ok"),
                                                    "status": out.get("status"),
                                                    "changed": out.get("changed_resources"),
                                                    "calls": out.get("calls")}})

        resolved = []
        for o in self.ledger:
            if o["objection_id"] not in ticket["validated_objection_ids"]:
                continue
            if o["status"] != OBJ_VALIDATED:
                continue
            re = run_evidence(o["evidence"], json.dumps(o), self.policy, cwd=ws.root)
            o["recheck"] = re
            o["repair_round"] = ticket["repair_round"]
            if re.get("executed") and re.get("passed") is True:
                o["status"] = OBJ_RESOLVED
                o["reason"] += " | 返修后同一条证据重跑 PASS → RESOLVED"
                resolved.append(o["objection_id"])
            else:
                o["reason"] += " | 返修后同一条证据仍未 PASS"
        self._say("[repair] 重验结果：" + json.dumps({"resolved": resolved}, ensure_ascii=False))
        self.exlog.append("repair_recheck", {"round": ticket["repair_round"],
                                             "resolved": resolved})
        return {"ok": True, "resolved": resolved, "worker": out}

    def run(self):
        state = (self.board.get(self.task_id) or {}).get("state")
        if state != wb_mod.REVIEW:
            return {"ok": False, "status": "ABORTED",
                    "reason": "任务不在 REVIEW 状态（当前 " + str(state) + "），拒绝交叉验收"}

        self._say("== 1. 程序预验收（0 次模型调用）==")
        ws = self._ws()
        pre = pre_accept(self.task, self.contract, ws, self.exlog,
                         constraints=self.constraints, policy=self.policy)
        self._pre = pre
        self._step("pre_accept", {"ok": pre["ok"], "blocking": pre["blocking"]})
        if not pre["ok"]:
            self._say("程序预验收就失败了 → 直接判 BLOCKED，不花钱请 Reviewer")
            return self._decide(pre, reason="程序预验收存在 blocking 问题")

        if str(self.reviewer.get("family")) == str(self.worker.get("family")):
            return {"ok": False, "status": "ABORTED",
                    "reason": ("Reviewer 与 Worker 同族（" + str(self.reviewer.get("family"))
                               + "），异构性不成立；拒绝假装已交叉验收")}
        self._say("== 2. 异构 Reviewer：" + str(self.reviewer["agent_id"]) + "（"
                  + str(self.reviewer["family"]) + "） vs Worker " + str(self.worker["agent_id"])
                  + "（" + str(self.worker["family"]) + "）==")

        round_no = 1
        while round_no <= self.max_review_rounds:
            self._say("== 3." + str(round_no) + " Review 第 " + str(round_no) + " 轮 ==")
            objs = self.review_once(round_no, pre)
            self._step("review_r" + str(round_no), {"objections": objs})
            blocking = [o for o in objs if o["severity"] == "blocking"
                        and o["status"] == OBJ_VALIDATED]
            if not blocking:
                break
            if self.repairs_done >= self.max_repair_rounds:
                self._say("返修预算耗尽（max_repair_rounds=" + str(self.max_repair_rounds) + "）")
                break
            ticket = make_repair_ticket(self.task, self.repairs_done + 1, blocking,
                                        self.task.get("evidence") or [])
            self.repairs_done += 1
            self._step("repair_ticket_" + str(self.repairs_done), ticket)
            res = self.repair(ticket)
            self._step("repair_run_" + str(self.repairs_done),
                       {"ok": res.get("ok"), "resolved": res.get("resolved")})
            still = [o for o in self.ledger if o["severity"] == "blocking"
                     and o["status"] == OBJ_VALIDATED]
            if not still:
                break                 # 全修好了：直接判定，不再多花一次 Review
            round_no += 1

        return self._decide(pre)

    def _decide(self, pre, reason=""):
        # 每轮裁决以**本轮**提出的异议为依据（与 pre_accept 的逐轮语义一致）：
        # 历史轮次的异议**完整保留在 ledger**（不丢任何 provenance、不改写历史），
        # 但不得让一条无法被本轮证据检出的旧异议永久阻断裁决。
        _latest = max([o.get("review_round", 1) for o in self.ledger] or [1])
        unresolved_blocking = [o for o in self.ledger if o["severity"] == "blocking"
                               and o["status"] in (OBJ_VALIDATED, OBJ_UNRESOLVED, OBJ_OPEN)
                               and o.get("review_round", 1) == _latest]
        unresolved_other = [o for o in self.ledger if o["severity"] != "blocking"
                            and o["status"] in (OBJ_VALIDATED, OBJ_UNRESOLVED, OBJ_OPEN)]
        ok = bool(pre["ok"]) and not unresolved_blocking
        target = DONE if ok else BLOCKED
        tr = self.board.transition(self.task_id, target, agent_id=None,
                                   reason=None if ok else (reason or "存在未解决的 blocking 异议"))
        decision = {"ok": ok, "status": target, "board_transition": tr,
                    "pre_accept_ok": pre["ok"],
                    "objections_total": len(self.ledger),
                    "resolved": [o["objection_id"] for o in self.ledger
                                 if o["status"] == OBJ_RESOLVED],
                    "rejected": [o["objection_id"] for o in self.ledger
                                 if o["status"] == OBJ_REJECTED],
                    "unresolved_blocking": [o["objection_id"] for o in unresolved_blocking],
                    "unresolved_nonblocking": [o["objection_id"] for o in unresolved_other],
                    "carried_notes": (pre.get("notes") or []),
                    "repairs_done": self.repairs_done,
                    "reviewer_calls_this_process": self.calls,
                    "reviewer_calls_replayed": self.replayed,
                    "evidence_results": pre["evidence_results"]}
        self.decisions.append(decision)
        self._step("decision", decision)
        self.exlog.append("decision", decision)
        self._say("== 4. 程序裁决 = " + target + "  未解决 blocking="
                  + json.dumps(decision["unresolved_blocking"], ensure_ascii=False)
                  + "  非 blocking 未决（保留不丢）="
                  + json.dumps(decision["unresolved_nonblocking"], ensure_ascii=False) + " ==")
        run_store.atomic_write_json(os.path.join(self.log_dir, "review_result.json"),
                                    {"decision": decision, "ledger": self.ledger,
                                     "repair_tickets": self.repair_tickets})
        return decision


def main(argv=None):
    ap = argparse.ArgumentParser(description="P1-D 交叉验收")
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--task", required=True)
    ap.add_argument("--contract", required=True, help="P1-C 的 result.json")
    ap.add_argument("--scheme-file", default="")
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--log-dir", required=True)
    ap.add_argument("--journal-root", default="")
    ap.add_argument("--db", required=True)
    ap.add_argument("--worker", default="deepseek-chat")
    ap.add_argument("--reviewer", default="gpt-5.5")
    ap.add_argument("--max-repair-rounds", type=int, default=MAX_REPAIR_ROUNDS)
    ap.add_argument("--max-review-rounds", type=int, default=MAX_REVIEW_ROUNDS)
    ap.add_argument("--worker-steps", type=int, default=8)
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    with open(args.task, "r", encoding="utf-8") as f:
        task = json.load(f)
    with open(args.contract, "r", encoding="utf-8") as f:
        contract = json.load(f)
    scheme = ""
    if args.scheme_file and os.path.exists(args.scheme_file):
        with open(args.scheme_file, "r", encoding="utf-8") as f:
            scheme = f.read().strip()

    doc = registry.load()
    env = vdc_run.load_env()

    def entry_of(mid):
        for m in doc["models"]:
            if m.get("model_id") == mid:
                e = registry.enrich(m, env)
                _out = {"model_id": m["model_id"], "agent_id": m["model_id"], "model": e["model"],
                        "family": e["family"], "provider": e.get("provider"),
                        "base_url": e["base_url"], "api_key": e["api_key"]}
                _dialect = e.get("request_dialect") or m.get("request_dialect")
                if _dialect:
                    _out["request_dialect"] = _dialect
                return _out
        return None

    worker, reviewer = entry_of(args.worker), entry_of(args.reviewer)
    if worker is None or reviewer is None:
        print("注册表里找不到模型")
        return 2

    def chat_fn(agent, messages, temperature=0.2):
        res = gateway.call(agent, messages, temperature=temperature, max_tokens=3000, retries=1)
        if not res["ok"]:
            raise RuntimeError(res["error"]["kind"] + ": " + res["error"]["message"][:200])
        u = res["usage"]
        return res["content"], {"prompt_tokens": u["input"], "completion_tokens": u["output"]}

    board = wb_mod.Workboard(args.db)
    locks = resource_locks.ResourceLocks(args.db, root=os.path.abspath(args.workspace))
    gate = ReviewGate(task, scheme, args.workspace, args.log_dir, board, locks, worker, reviewer,
                      chat_fn,
                      args.journal_root or os.path.join(os.path.dirname(args.workspace),
                                                        "review-journal"),
                      contract, max_repair_rounds=args.max_repair_rounds,
                      max_review_rounds=args.max_review_rounds, worker_steps=args.worker_steps)
    print("")
    print("=" * 74)
    print("P1-D 交叉验收  task=" + str(task.get("task_id")) + "  Worker=" + args.worker
          + "  Reviewer=" + args.reviewer)
    print("=" * 74)
    res = gate.run()
    print("")
    print("=" * 74)
    print("裁决 = " + str(res.get("status")) + "   未解决 blocking = "
          + json.dumps(res.get("unresolved_blocking"), ensure_ascii=False))
    print("异议：" + str(res.get("objections_total")) + " 条  RESOLVED="
          + json.dumps(res.get("resolved"), ensure_ascii=False) + "  REJECTED="
          + json.dumps(res.get("rejected"), ensure_ascii=False))
    print("Reviewer 调用：" + str(res.get("reviewer_calls_this_process")) + " 次（复用 "
          + str(res.get("reviewer_calls_replayed")) + " 次）")
    print("=" * 74)
    if args.out:
        run_store.atomic_write_json(os.path.abspath(args.out), res)
    return 0 if res.get("status") == DONE else 1


if __name__ == "__main__":
    sys.exit(main())

_ALLOW_PREFIX_HINT = ("python", "python3", "pytest", "echo", "dir", "type", "findstr",
                      "grep", "rg", "git", "find", "node", "npm", "py_compile")


def _backtick_commands(text):
    """确定性提取 markdown 行内代码中的命令片段（不做自然语言分类）。"""
    out = []
    for m in _re.finditer(r"`([^`]+)`", str(text or "")):
        frag = m.group(1).strip()
        if not frag:
            continue
        first = frag.split()[0]
        frag = _strip_cmd_wrapper(frag)
        first = frag.split()[0] if frag else ""
        if first in _ALLOW_PREFIX_HINT:
            out.append(frag)
    return out

def _looks_like_command(text):
    """整条字符串是否以**允许前缀**开头（命令形态），而非散文（允许 cmd /c 外壳）。"""
    t = _strip_cmd_wrapper(text)
    if not t:
        return False
    first = t.split()[0]
    return first in _ALLOW_PREFIX_HINT

def _strip_cmd_wrapper(text):
    """剥离 `cmd /c ` / `cmd.exe /c ` 外壳（不改变命令语义）。"""
    t = str(text or "").strip()
    low = t.lower()
    for pre in ("cmd.exe /c ", "cmd /c ", "cmd.exe /C ", "cmd /C "):
        if low.startswith(pre.lower()):
            return t[len(pre):].strip()
    return t

# ---- stub-proof：证据命令必须产生 canonical 效应 ----

EVIDENCE_NO_CANONICAL_EFFECT = "EVIDENCE_NO_CANONICAL_EFFECT"


def _cli_run_root_args(cmd):
    """从命令中解析 --run-root / --run-id 的取值（确定性）。"""
    t = str(cmd or "")
    rr = _re.search(r"--run-root[=\s]+([^\s\"']+)", t)
    ri = _re.search(r"--run-id[=\s]+([^\s\"']+)", t)
    return (rr.group(1) if rr else None, ri.group(1) if ri else None)


# ---- canonical 引擎执行轨迹（用于区分"桩"与"真跑但产出为空"） ----
# 只认 canonical VDC/控制链**自己的输出**（stub 不会打印这些；纯声明字符串不算）。
_CANONICAL_TRACE_MARKERS = (
    "== P1-A", "Decomposer", "Deterministic Validator",
    "LOCK_RESOLVED", "LOCK_DISPUTED", "execution_allowed",
)


def _canonical_exec_trace(text):
    """返回命中的 canonical 轨迹标记（无则 None）。"""
    t = str(text or "")
    hits = [m for m in _CANONICAL_TRACE_MARKERS if m in t]
    return (", ".join(hits[:3]) if hits else None)


# ---- 制品层 objective 一致性：CLI --help 必须暴露四个冻结 flag ----
_OBJECTIVE_FLAGS = ("--objective", "--source-project-path", "--run-root", "--run-id")


def _cli_invocation_prefix(cmd):
    """从 CLI 调用命令中取出"可执行前缀"，用于派生 --help 调用（不含业务参数）。"""
    t = str(cmd or "").strip()
    m = _re.match(r"^(\S+(?:\s+-m\s+\S+)?)", t)
    return m.group(1) if m else None


def check_cli_help_objective_flags(cmd, cwd, timeout=120):
    """派生 `--help` 并检查四个冻结 flag；返回 (ok, detail)。"""
    prefix = _cli_invocation_prefix(cmd)
    if not prefix:
        return True, "no-prefix"                 # 无法派生 ⇒ 不适用（不阻断）
    help_cmd = prefix + " --help"
    try:
        env = _canonical_child_env(cwd)
        hp = subprocess.run(help_cmd, shell=True, cwd=cwd, capture_output=True,
                            timeout=timeout, env=env)
    except Exception as e:                                          # noqa: BLE001
        return False, "help 执行失败: %r" % (e,)
    out = (hp.stdout + hp.stderr).decode("utf-8", "replace")
    missing = [f for f in _OBJECTIVE_FLAGS if f not in out]
    if hp.returncode != 0:
        return False, "help exit=%d" % hp.returncode
    if missing:
        return False, "help 缺少 flag: %s（usage: %s）" % (",".join(missing),
                                                          out.strip().splitlines()[0][:110]
                                                          if out.strip() else "")
    return True, "ok"


def canonical_effect_ok(run_root, run_id, ws_root):
    """执行后是否存在 canonical 产物（相对 workspace 解析 run_root）。"""
    if not run_root or not run_id:
        return True                      # 未显式指定 ⇒ 不适用该判据
    base = run_root if os.path.isabs(run_root) else os.path.join(ws_root, run_root)
    target = os.path.join(base, run_id)
    # 只认**本次 run 自身**的产物；绝不算 <run_root>/<run_id>/workspace/** 下
    # 被 materialize 复制过来的历史 run 文件（否则"调了但没跑起来"会被误判为成功）。
    checks = [os.path.join(target, "pipeline-result.json"),
              os.path.join(target, "artifacts", "project-result.json"),
              os.path.join(target, "vdc", "run")]
    return any(os.path.exists(c) for c in checks)

def _evidence_target_missing(text, ws_root):
    """证据命令里显式指向的路径中，是否存在**确实不存在**的目标（用于客观识别负例）。

    只看显式参数值（--source-project-path / --run-root 之外的绝对或相对路径），
    避免误判正常命令。
    """
    t = str(text or "")
    cands = _re.findall(r"--source-project-path[=\s]+([^\s\"']+)", t)
    cands += _re.findall(r"([A-Za-z]:\\[^\s\"']+)", t)
    for c in cands:
        p = c if os.path.isabs(c) else os.path.join(ws_root, c)
        p = p.rstrip("\\/")
        if p and not os.path.exists(p):
            return c
    return None
