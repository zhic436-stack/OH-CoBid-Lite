"""P1-A：Plan Lock -> DAG Task（只分解与验证，不执行、不分配最终 Agent）。

链路：
    LOCK_RESOLVED / execution_allowed=True
            -> Decomposer（最多 1 次模型调用）
            -> Task DAG
            -> Deterministic Validator（纯程序，机械判定）
            -> DISPATCH_READY / DISPATCH_INVALID

硬门：只要有任何一条机械校验不过，就是 DISPATCH_INVALID、dispatch_allowed=False，
      **不允许开工**。特别是「没有 AVAILABLE + role eligible + capability 满足的候选 Agent」
      —— 这一条绝不允许由模型说「应该有人能做」来绕过。

本层【不做】：不分配最终 Agent、不启动 Worker、不写资源锁、不 claim、不并行、不做历史评分。

设计来源（借设计自实现）：MetaGPT 的 Plan/Task + dependent_task_ids + 拓扑排序；
CAMEL 的 RecoveryStrategy 枚举（此处只借用「失败原因可枚举」的形状，不实现恢复）。
零新增第三方依赖。
"""

import argparse
import json
import re
import os
import sys

# 诊断输出不得因为终端/管道编码而中断 canonical 流程：只把**不可编码字符替换掉**
# （errors="replace"），不改编码、不改任何语义。
# 机械来源（r177 真实生命周期 2026-10-05 01:26:09）：`dispatch` 打印一条含 `⇒` 的计划期
# issue detail 时抛 `UnicodeEncodeError: 'gbk' codec can't encode character '\u21d2'`，
# 整轮 lifecycle 被一条日志打死（pipeline-finalization.json = EXCEPTION_PATH）。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:                                       # noqa: BLE001
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gateway
import registry
import run_store
import vdc_lite
import vdc_run

ROOT = os.path.dirname(os.path.abspath(__file__))

DISPATCH_READY = "DISPATCH_READY"
DISPATCH_INVALID = "DISPATCH_INVALID"
ABORTED = "ABORTED"

TASK_FIELDS = ("task_id", "objective", "deliverables", "dependencies",
               "required_capabilities", "required_tools", "evidence",
               "affected_resources", "plan_refs")

MIN_PLAN_REF_CHARS = 12
MAX_TASKS = 12

SYS_DECOMPOSE = (
    "你是任务分解者。下面是一份**已经锁定**的方案（协商已结束，LOCK_RESOLVED）。"
    "请把它拆成一组能被独立验收的任务，只输出 JSON 对象："
    "{\"tasks\":[{\"task_id\":\"T1\",\"objective\":\"一句话目标\","
    "\"deliverables\":[\"交付物\"],\"dependencies\":[\"T0\"],"
    "\"required_capabilities\":[\"coding\"],\"required_tools\":[],"
    "\"evidence\":[\"怎么机检验收这个任务\"],"
    "\"affected_resources\":[\"会被改动的文件或资源\"],"
    "\"plan_refs\":[\"方案里的原文片段\"]}],"
    "\"constraint_coverage\":{\"O-0001\":[\"T1\"]}}"
    "硬性要求："
    "1) task_id 唯一且形如 T1..Tn，最多 " + str(MAX_TASKS) + " 个；"
    "2) dependencies 只能引用本列表里存在的 task_id，且不得成环；"
    "3) 每个任务都必须写出 evidence —— 即一个可机检的验收方式（测试/命令/可读产物），"
    "禁止写\"人工确认\"这类无法机检的东西；"
    "4) required_capabilities 表示**执行该任务的 worker 所需的最小执行能力集合**"
    "（minimal sufficient set），只能使用给定的 worker 能力词表；"
    "不要把以下东西自动映射成 worker capability：你自己用的认知能力、拆解行为本身、"
    "任务标题里出现的词（例如标题里有\"计划/plan\"就写 planning）、"
    "或全 registry 中其他角色的能力；只写**执行**这个任务不可缺少的能力，不要多写；"
    "4b) 如果某个任务的真实需求无法用给定词表诚实表达（执行它需要词表之外的能力），"
    "**不要**低报或删掉要求继续输出任务，也不要发明词表外 token，"
    "而是只输出：{\"capability_infeasible\":{\"task_intent\":\"…\","
    "\"assignee_role\":\"worker\",\"required_capability_concept\":\"…\","
    "\"reason\":\"…\"}}，然后停止；"
    "5) plan_refs 必须逐字复制方案里的原文片段（每段至少 "
    + str(MIN_PLAN_REF_CHARS) + " 个字），用来证明任务没有越出已锁定方案的范围；"
    "6) constraint_coverage 必须为每一条给定的约束（异议编号）指派至少一个任务；"
    "7) 只分解，不要新增方案里没有的目标，也不要执行任何任务。只输出 JSON。"
)


class Aborted(Exception):
    pass


# ---------- 调用与解析 ----------

def _call(agent, messages, chat_fn, temperature=0.2):
    txt, usage = chat_fn(agent, messages, temperature=temperature)
    return txt, usage


def parse_tasks(text):
    """从模型输出里取出 {tasks:[...], constraint_coverage:{...}}。"""
    data = vdc_lite.parse_json(text)
    if isinstance(data, list):
        return data, {}
    if isinstance(data, dict):
        return data.get("tasks") or [], data.get("constraint_coverage") or {}
    return [], {}


INFEASIBLE_FIELDS = ("task_intent", "assignee_role", "required_capability_concept", "reason")


def parse_infeasibility(text):
    """2-2C：解析**结构化** capability infeasibility（不是自然语言一句"做不到"）。

    返回 None 或规范化后的 dict。缺必填字段 ⇒ 视为 None（由后续 schema 校验 fail closed）。
    """
    data = vdc_lite.parse_json(text)
    if not isinstance(data, dict):
        return None
    raw = data.get("capability_infeasible") or data.get("infeasible")
    if not isinstance(raw, dict):
        return None
    out = {k: str(raw.get(k) or "").strip() for k in INFEASIBLE_FIELDS}
    if not all(out.values()):
        return None
    out["_declared"] = True
    return out


# ---------- 机械校验（全部是纯函数，可离线测） ----------

def validate_schema(tasks):
    issues = []
    if not tasks:
        issues.append({"kind": "EMPTY", "detail": "分解结果为空"})
        return issues
    if len(tasks) > MAX_TASKS:
        issues.append({"kind": "TOO_MANY_TASKS", "detail": str(len(tasks))})
    for i, t in enumerate(tasks):
        if not isinstance(t, dict):
            issues.append({"kind": "BAD_TASK", "detail": "第 " + str(i) + " 项不是对象"})
            continue
        tid = t.get("task_id") or ("#" + str(i))
        for f in TASK_FIELDS:
            if f not in t:
                issues.append({"kind": "MISSING_FIELD", "task_id": tid, "detail": f})
        for f in ("deliverables", "dependencies", "required_capabilities",
                  "required_tools", "evidence", "affected_resources", "plan_refs"):
            if f in t and not isinstance(t[f], list):
                issues.append({"kind": "BAD_FIELD_TYPE", "task_id": tid, "detail": f})
        if not str(t.get("objective") or "").strip():
            issues.append({"kind": "EMPTY_OBJECTIVE", "task_id": tid})
        if not [x for x in (t.get("deliverables") or []) if str(x).strip()]:
            issues.append({"kind": "NO_DELIVERABLE", "task_id": tid})
        ev = [str(x).strip() for x in (t.get("evidence") or []) if str(x).strip()]
        if not ev:
            issues.append({"kind": "NO_EVIDENCE", "task_id": tid,
                           "detail": "任务必须自带可机检的验收方式"})
        else:
            for e in ev:
                if ("人工" in e or "人力" in e) and ("确认" in e or "检查" in e):
                    issues.append({"kind": "UNMACHINEABLE_EVIDENCE", "task_id": tid, "detail": e})
    return issues


def validate_ids(tasks):
    issues = []
    seen = set()
    for t in tasks:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("task_id") or "")
        if not tid:
            issues.append({"kind": "NO_TASK_ID"})
            continue
        if tid in seen:
            issues.append({"kind": "DUPLICATE_TASK_ID", "task_id": tid})
        seen.add(tid)
    return issues


def validate_dependencies(tasks):
    issues = []
    ids = {str(t.get("task_id")) for t in tasks if isinstance(t, dict)}
    for t in tasks:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("task_id") or "")
        for d in (t.get("dependencies") or []):
            d = str(d)
            if d == tid:
                issues.append({"kind": "SELF_DEPENDENCY", "task_id": tid})
            elif d not in ids:
                issues.append({"kind": "MISSING_DEPENDENCY", "task_id": tid, "detail": d})
    return issues


def topological_order(tasks):
    """返回 (order, cycle_or_None)。Kahn 算法。"""
    ids = [str(t.get("task_id")) for t in tasks if isinstance(t, dict)]
    deps = {str(t.get("task_id")): [str(x) for x in (t.get("dependencies") or [])]
            for t in tasks if isinstance(t, dict)}
    indeg = {i: 0 for i in ids}
    for i in ids:
        for d in deps.get(i, []):
            if d in indeg:
                indeg[i] += 1
    order = [i for i in ids if indeg[i] == 0]
    k = 0
    while k < len(order):
        cur = order[k]
        k += 1
        for j in ids:
            if cur in deps.get(j, []):
                indeg[j] -= 1
                if indeg[j] == 0:
                    order.append(j)
    if len(order) != len(ids):
        left = [i for i in ids if i not in order]
        return order, left
    return order, None


def validate_acyclic(tasks):
    order, cycle = topological_order(tasks)
    if cycle:
        return [{"kind": "CYCLE", "detail": "涉及: " + ",".join(cycle)}], order
    return [], order


def validate_plan_scope(tasks, scheme):
    """每个任务必须引用方案原文片段 —— 挡「无锚点的新目标」。"""
    issues = []
    scheme = scheme or ""
    for t in tasks:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("task_id") or "")
        refs = [str(x) for x in (t.get("plan_refs") or [])]
        good = [r for r in refs if len(r) >= MIN_PLAN_REF_CHARS and r in scheme]
        if not good:
            issues.append({"kind": "OUT_OF_SCOPE", "task_id": tid,
                           "detail": "plan_refs 里没有一段是方案原文（>= "
                                     + str(MIN_PLAN_REF_CHARS) + " 字）"})
    return issues


def capability_universe(doc):
    """全 registry 能力的并集（**保留**：供非 dispatch 用途使用）。

    ★ 2-2C：它**不再是** worker task 的合法 vocabulary —— 那是 role-scoped 的
      `role_capability_domain` 的职责。把 taxonomy（能力是否对某 role 合法）
      与 runtime feasibility（当前有没有 AVAILABLE Agent）彻底分开。
    """
    caps = set()
    for m in doc.get("models") or []:
        for c in (m.get("capabilities") or []):
            caps.add(str(c))
    return sorted(caps)


# ---------- 2-2C：role-scoped execution capability contract ----------

CAPABILITY_CONTRACT_VERSION = "role-scoped-execution-capabilities@1"

#: `required_capabilities(task)` 的正式定义：
#: 执行该 task 的 **assignee role** 所必须具备的**最小 execution capabilities**。
REQUIRED_CAPABILITIES_DEFINITION = (
    "required_capabilities(task) = 执行该 task 的 assignee role 所需的最小执行能力集合。"
    "它**不**表示：Planner 自己用了哪些认知能力、分解行为、task 标题里的词、"
    "全 registry 中其他 role 的能力。")


def role_capability_domain(doc, role):
    """某 role 的合法 execution capability domain（taxonomy，不是运行时状态）。

    定义：所有**允许承担该 role** 的 registry Agent 的 capabilities 并集。
    **不按 AVAILABLE 过滤** —— availability 是运行时状态，不得改变 taxonomy 语义。
    """
    caps = set()
    for m in doc.get("models") or []:
        if (m.get("role_eligibility") or {}).get(role):
            for c in (m.get("capabilities") or []):
                caps.add(str(c))
    return sorted(caps)


def worker_capability_domain(doc):
    """当前 production contract 下，worker task 的合法 capability domain。

    注意：**不得**从"当前唯一 AVAILABLE worker"反推，必须从 role contract 推导，
    否则将来新增合法 worker 会再次产生 contract drift。
    """
    return role_capability_domain(doc, "worker")


def candidate_agents(task, doc, worker_role="worker"):
    """返回能承接该任务的模型 id 列表。三层硬条件缺一不可。"""
    want_caps = {str(c) for c in (task.get("required_capabilities") or [])}
    want_tools = bool(task.get("required_tools"))
    out = []
    for m in doc.get("models") or []:
        if registry.status_of(m) != "AVAILABLE":
            continue
        roles = m.get("role_eligibility") or {}
        if not roles.get(worker_role):
            continue
        caps = {str(c) for c in (m.get("capabilities") or [])}
        if not want_caps.issubset(caps):
            continue
        if want_tools and not (m.get("supports") or {}).get("tools"):
            continue
        out.append(m.get("model_id"))
    return out


def validate_candidates(tasks, doc, worker_role="worker", level=None):
    issues, table = [], {}
    for t in tasks:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("task_id") or "")
        cands = candidate_agents(t, doc, worker_role=worker_role)
        table[tid] = cands
        if not cands:
            want = ",".join(str(c) for c in (t.get("required_capabilities") or [])) or "(无)"
            issues.append({"kind": "NO_ELIGIBLE_AGENT", "task_id": tid,
                           "detail": "没有 AVAILABLE + role(" + worker_role
                                     + ") 合格 + capability(" + want + ") 满足的候选 Agent"})
    return issues, table


def validate_capabilities_known(tasks, doc, role="worker"):
    """role-scoped 校验：task 的 required_capabilities 必须落在**该 assignee role 的 domain** 内。

    两种失败必须可区分（不得统一成"没 worker"）：
      - `UNKNOWN_CAPABILITY`   —— 全 registry 都不知道这个 token；
      - `ROLE_DOMAIN_CAPABILITY` —— token 存在，但**对目标 role 不合法**（2-2C 的核心）。
    """
    known = set(capability_universe(doc))
    domain = set(role_capability_domain(doc, role))
    issues = []
    for t in tasks:
        if not isinstance(t, dict):
            continue
        for c in (t.get("required_capabilities") or []):
            cs = str(c)
            if cs not in known:
                issues.append({"kind": "UNKNOWN_CAPABILITY",
                               "task_id": str(t.get("task_id") or ""),
                               "detail": cs + "（能力词表里没有）"})
            elif cs not in domain:
                issues.append({"kind": "ROLE_DOMAIN_CAPABILITY",
                               "task_id": str(t.get("task_id") or ""),
                               "role": role, "capability": cs,
                               "detail": cs + " 不属于 role(" + role + ") 的 execution "
                                         "capability domain（contract "
                                         + CAPABILITY_CONTRACT_VERSION + "）"})
    return issues


def constraints_from_ledger(ledger):
    """只有【真被验证通过并修好】的异议才构成必须继承的约束。"""
    out = []
    for o in ledger or []:
        if o.get("status") == "RESOLVED":
            out.append({"objection_id": o.get("objection_id"),
                        "severity": o.get("severity"),
                        "claim": o.get("claim")})
    return out


def validate_constraint_coverage(constraints, tasks, coverage):
    issues = []
    ids = {str(t.get("task_id")) for t in tasks if isinstance(t, dict)}
    coverage = coverage or {}
    for c in constraints:
        oid = c["objection_id"]
        owners = [str(x) for x in (coverage.get(oid) or [])]
        live = [o for o in owners if o in ids]
        if not live:
            issues.append({"kind": "CONSTRAINT_LOST", "objection_id": oid,
                           "detail": "已解决的异议在分解里没有被指派给任何任务: "
                                     + str(c.get("claim"))[:80]})
    return issues


def validate_all(tasks, coverage, scheme, doc, ledger, worker_role="worker"):
    issues = []
    issues += validate_schema(tasks)
    issues += validate_ids(tasks)
    issues += validate_dependencies(tasks)
    acyclic_issues, order = validate_acyclic(tasks)
    issues += acyclic_issues
    issues += validate_capabilities_known(tasks, doc)
    issues += validate_plan_scope(tasks, scheme)
    cand_issues, table = validate_candidates(tasks, doc, worker_role=worker_role)
    issues += cand_issues
    constraints = constraints_from_ledger(ledger)
    issues += validate_constraint_coverage(constraints, tasks, coverage)
    # 机器可校验资源契约**只对 planner-protocol@2 生效**：
    # @1 / Phase3A 是历史冻结契约，行为语义不变。
    if planner_protocol_version() == PLANNER_PROTOCOL_V2:
        issues.extend(check_resource_intents(tasks))
        issues.extend(check_evidence_commands(tasks))
        issues.extend(check_evidence_run_root(tasks))
        # 负例声明不再阻塞：证据门按客观事实（目标不存在+非零+明确错误）识别
        issues.extend(check_evidence_objective(tasks))
        issues.extend(check_evidence_objective_flags(tasks))
        issues.extend(check_acceptance_resources(tasks))
    return {"issues": issues, "topo_order": order, "candidates": table,
            "constraints": constraints}


# ---------- 主流程 ----------

def dispatch(lock_result, doc, agents, chat_fn, planner_id, worker_role="worker",
             log=print):
    """从一份已锁定的 VDC 结果出发做分解 + 校验。返回结果字典。"""
    state = lock_result.get("state")
    allowed = lock_result.get("execution_allowed")
    if state != "LOCK_RESOLVED" or not allowed:
        return {"status": ABORTED, "dispatch_allowed": False,
                "reason": "方案未锁定或不允许执行（state=" + str(state)
                          + ", execution_allowed=" + str(allowed) + "），拒绝分解",
                "tasks": [], "validation": {"issues": []}}

    scheme = lock_result.get("final_scheme") or ""
    ledger = lock_result.get("ledger") or []
    constraints = constraints_from_ledger(ledger)
    # ★ 2-2C：注入的是 **worker role 的 capability domain**，不是全 registry 并集。
    domain = worker_capability_domain(doc)

    user = ("方案（已锁定）：" + scheme + chr(10) + chr(10)
            + "必须继承的约束（已解决的异议，逐条指派给任务）：" + chr(10)
            + (chr(10).join("- " + c["objection_id"] + " " + str(c.get("claim"))[:200]
                            for c in constraints) or "- （无）")
            + chr(10) + chr(10) + REQUIRED_CAPABILITIES_DEFINITION
            + chr(10) + chr(10) + "允许使用的 worker capability 词表（"
            + CAPABILITY_CONTRACT_VERSION + "）：" + ", ".join(domain)
            + chr(10) + "可用 required_tools 词表：tools（表示需要工具调用能力），"
                        "不需要就留空数组。")

    agent = agents[planner_id]
    log("== P1-A 1. Decomposer（最多 1 次模型调用）==")
    txt, usage = _call(agent, [{"role": "system", "content": sys_decompose()},
                               {"role": "user", "content": user}], chat_fn)
    # ★ D4：raw response 必须在**任何 parse/validation 之前**落盘 ——
    #   即使下一行 parser 立刻抛异常，模型实际返回的内容仍然可审计。
    #   raw 只用于 audit/debug/provenance，**不获得 execution authority**：
    #   可执行 plan 仍然只能由 parse → schema → capability → dispatch 校验产出。
    if _RAW_SINK is not None:
        _RAW_SINK(text=txt)
    infeasible = parse_infeasibility(txt)
    if infeasible:
        log("   [infeasible] " + json.dumps(infeasible, ensure_ascii=False)[:200])
        return {"status": DISPATCH_INVALID, "dispatch_allowed": False,
                "reason": "Planner 声明该目标无法用 worker capability domain 诚实表达"
                          "（结构化 infeasibility，未生成任何 task）",
                "gate": {"lock_state": state, "execution_allowed": allowed},
                "tasks": [], "topo_order": [], "candidates": {}, "constraints": constraints,
                "infeasibility": infeasible,
                "validation": {"issues": [{"kind": "PLANNER_CAPABILITY_INFEASIBLE",
                                           "assignee_role": infeasible.get("assignee_role"),
                                           "capability": infeasible.get(
                                               "required_capability_concept"),
                                           "detail": str(infeasible.get("reason"))[:300]}]},
                "capability_contract": {"version": CAPABILITY_CONTRACT_VERSION,
                                        "worker_capability_domain": domain},
                "cost": {"calls": 1, "usage": usage or {}}}
    tasks, coverage = parse_tasks(txt)
    tasks, _shape_log = canonicalize_task_shapes(tasks)   # 无损 shape 规范化
    log("   分解出 " + str(len(tasks)) + " 个任务")

    log("== P1-A 2. Deterministic Validator ==")
    _obj_text = str(lock_result.get("objective") or "")
    v = validate_all(tasks, coverage, scheme, doc, ledger, worker_role=worker_role)
    if planner_protocol_version() == PLANNER_PROTOCOL_V2:
        v["issues"].extend(_objective_gate_issues(tasks, _obj_text))
    for i in v["issues"]:
        log("   [问题] " + i["kind"] + " " + str(i.get("task_id") or i.get("objection_id") or "")
            + " " + str(i.get("detail") or ""))

    # ---- bounded re-plan：issues 原文回灌（≤ DSH_REPLAN_BUDGET 次），全程留 provenance ----
    _replan = []
    _budget = int(os.environ.get("DSH_REPLAN_BUDGET", "2"))
    _attempt = 0
    while v["issues"] and replan_fixable(v["issues"]) and _attempt < _budget:
        _attempt += 1
        _by_id = {}
        for _t in (tasks or []):
            _by_id[str(_t.get("task_id") or _t.get("id") or "")] = _t

        def _fix_hint(_i):
            """把被判失败任务的**具体取值**回灌：只报 kind 会让模型盲目重写整份计划。

            提示只描述"当前字段长什么样"与如何合规，不放松任何 validator 判定。
            """
            _k = str(_i.get("kind") or "")
            _t = _by_id.get(str(_i.get("task_id") or "")) or {}
            if _k == "OUT_OF_SCOPE":
                return ("当前 plan_refs=" + json.dumps((_t.get("plan_refs") or [])[:6],
                                                       ensure_ascii=False)
                        + "，全部不是方案正文里 >= 12 字的连续原文；"
                          "请改为逐字复制方案正文片段（保留反引号等 markdown 记号），不要概括。")
            if _k == ACCEPTANCE_RESOURCE_GAP:
                return ("当前 affected_resources=" + json.dumps(
                    (_t.get("affected_resources") or [])[:6], ensure_ascii=False)
                    + " deliverables=" + json.dumps((_t.get("deliverables") or [])[:6],
                                                    ensure_ascii=False)
                    + "；验收含自动化测试 ⇒ 必须把测试资源路径（如 tests/ 或 tests/test_x.py）"
                      "加入该任务的 affected_resources。")
            if _k == EVIDENCE_OBJECTIVE_TOO_SHORT:
                return ("当前 evidence=" + json.dumps((_t.get("evidence") or [])[:4],
                                                      ensure_ascii=False)
                        + "；把 --objective 换成 >= 12 字的真实目标，不要用 o / test 这类占位串。")
            if _k == EVIDENCE_SOURCE_NOT_READABLE:
                return ("当前 evidence=" + json.dumps((_t.get("evidence") or [])[:4],
                                                      ensure_ascii=False)
                        + "；正向证据的 --source-project-path 必须指向**此刻就已存在**的目录："
                          "改用隔离 workspace 自身（`--source-project-path .`），不要写 "
                          "`%TEMP%\\<name>`（负例才可以指向不存在的目录）。")
            if _k == EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED:
                return ("当前 evidence=" + json.dumps((_t.get("evidence") or [])[:4],
                                                      ensure_ascii=False)
                        + "；四 flag 证据的 --objective 不得复用交付目标/项目目标：真实目标会让嵌套 "
                          "canonical 运行跑到 VDC evidence 步就已超过 300s 墙钟（实测 +215s 仍在 "
                          "evidence 步、三次被砍断）。请改成「接线冒烟」小目标，例如 "
                          '--objective "创建一个 README.md 占位文件"（>= 12 字、真实、但引擎一两个任务即可完成）。')
            if _k == CLI_ENTRY_PATH_INCONSISTENT:
                return ("当前 deliverables=" + json.dumps((_t.get("deliverables") or [])[:6],
                                                          ensure_ascii=False)
                        + " evidence=" + json.dumps((_t.get("evidence") or [])[:2],
                                                    ensure_ascii=False)
                        + "；把 CLI 入口改成冻结闭包探测得见的路径（首选 `src/cli.py`），"
                          "并让四 flag 证据的入口与之一致（`python -m src.cli` ↔ `src/cli.py`）；"
                          "不要用 `project_runner/cli.py` 这类包内路径。")
            if _k == EVIDENCE_NEGATIVE_NOT_STRUCTURAL:
                return ("当前 evidence=" + json.dumps((_t.get("evidence") or [])[:2],
                                                      ensure_ascii=False)
                        + "；四 flag 负例必须结构性可失败：把它的 --source-project-path "
                          "改成**此刻不存在**的目录（例 `%TEMP%\\cobid_missing_src`），"
                          "不要用已存在的 source（含 `.`）再要求 nonzero。")
            if _k == EVIDENCE_POLARITY_UNSATISFIABLE:
                return ("当前 evidence=" + json.dumps((_t.get("evidence") or [])[:3],
                                                      ensure_ascii=False)
                        + "；任务目标是**剔除**这些 token，所以查找它们的证据必须写成"
                          "声明式负例（`expect_exit: nonzero`），或改用 pytest 正例断言"
                          "文件不含该 token —— 默认期望 exit 0 等于要求它存在，与目标矛盾。")
            if _k == EVIDENCE_NESTED_LIFECYCLE_FORBIDDEN:
                return ("当前 evidence=" + json.dumps((_t.get("evidence") or [])[:2],
                                                      ensure_ascii=False)
                        + "；四 flag 调用会同步跑完整轮嵌套 lifecycle（128.7s–10min），"
                          "装不进 300s 预验收墙钟。请改成：findstr 查找 canonical 组合根符号"
                          "（exit 0）+ `python -m src.cli --help`（四参数、exit 0）；"
                          "端到端四 flag 由 R7 自己的闭包探测（1200s）证明。")
            return ""

        _lines = []
        for _i in v["issues"]:
            _line = ("- " + str(_i.get("kind")) + ": " + str(_i.get("detail"))
                     + (("（task=" + str(_i.get("task_id")) + "）") if _i.get("task_id") else ""))
            _hint = _fix_hint(_i)
            if _hint:
                _line += chr(10) + "    ⇒ " + _hint
            _lines.append(_line)
        _issues_txt = chr(10).join(_lines)
        _smoke_ok = "创建一个 README.md 占位文件"
        _legal = chr(10).join([
            "合法证据范例（cmd.exe 单条命令，禁止 ; | > & $?）。**F18：四 flag 调用不得进计划证据** ——"
            "它会同步跑完整轮嵌套 canonical lifecycle（实测 128.7s–10min），装不进冻结预验收的 300s "
            "墙钟；计划证据只用快证据，端到端四 flag 由 R7 自己的闭包探测（1200s）完成：",
            '  {"command": "python -m src.cli --help"}',
            '  {"command": "findstr /c:\\"run_autonomous_project\\" src\\\\cli.py"}'
            '   <- 接线：源码必须引用 canonical 组合根符号（这是验收层的委派证明）',
            '  {"command": "python -m pytest tests/ -q"}',
            '  {"command": "python -m src.cli --objective ' + _smoke_ok + ' --source-project-path '
            '%TEMP%\\cobid_missing_src --run-root C:\\cobid-runs\\negative-1 --run-id r1", '
            '"expect_exit": "nonzero"}   <- 负例：source 必须指向**不存在**的目录（唯一合法负例形状）',
            "不得把多条语句用 ; 串起来，也不要使用 python -c 里的 ; 或多行脚本。"])
        _user = (user + chr(10) + chr(10)
                 + "【上一次分解未通过机械校验，请修正后重新输出**完整** JSON】" + chr(10)
                 + _issues_txt + chr(10) + chr(10) + _legal + chr(10) + chr(10)
                 + "【定点修复要求】只修改上面被点名的任务；**没有**被点名的任务必须逐字保持原样"
                   "（task_id / objective / deliverables / dependencies / required_capabilities / "
                   "required_tools / evidence / affected_resources / plan_refs 全部原样）。"
                   "不要删除任务、不要合并任务、不要重排依赖来规避问题。"
                   "plan_refs 必须从「方案（已锁定）：」之后的方案正文里**逐字复制**"
                   "（含反引号等 markdown 记号，>= 12 个连续字符，精确子串匹配）："
                   "不要概括、不要改写、不要凭记忆重写。")
        log("== P1-A 1b. Re-plan attempt " + str(_attempt)
            + "（issues=" + str(len(v["issues"])) + "）==")
        try:
            _txt2, _usage2 = _call(agent, [{"role": "system", "content": sys_decompose()},
                                           {"role": "user", "content": _user}], chat_fn)
        except Exception as _e:                                 # noqa: BLE001
            _replan.append({"attempt": _attempt, "error": str(_e)[:200]})
            break
        if _RAW_SINK is not None:
            _RAW_SINK(text=_txt2)
        txt = _txt2
        usage = _usage2 or usage
        _tasks2, _cov2 = parse_tasks(txt)
        _tasks2, _shape2 = canonicalize_task_shapes(_tasks2)
        v2 = validate_all(_tasks2, _cov2, scheme, doc, ledger, worker_role=worker_role)
        if planner_protocol_version() == PLANNER_PROTOCOL_V2:
            v2["issues"].extend(_objective_gate_issues(_tasks2, _obj_text))
            v2["issues"].extend(check_evidence_run_root(_tasks2))
            pass  # 同上：负例不再阻塞计划
        _replan.append({"attempt": _attempt, "issues_before": len(v["issues"]),
                        "issues_after": len(v2["issues"]),
                        "kinds": [i.get("kind") for i in v2["issues"]][:8]})
        tasks, coverage, v = _tasks2, _cov2, v2
        log("   分解出 " + str(len(tasks)) + " 个任务；剩余 issues=" + str(len(v["issues"])))
        for i in v["issues"]:
            log("   [问题] " + str(i.get("kind")) + " "
                + str(i.get("task_id") or "") + " " + str(i.get("detail") or ""))

    ok = not v["issues"]
    status = DISPATCH_READY if ok else DISPATCH_INVALID
    return {
        "status": status,
        "dispatch_allowed": ok,
        "reason": ("全部机械校验通过" if ok else
                   "存在 " + str(len(v["issues"])) + " 条机械校验失败，拒绝开工"),
        "gate": {"lock_state": state, "execution_allowed": allowed},
        "tasks": tasks,
        "topo_order": v["topo_order"],
        "candidates": v["candidates"],
        "constraints": v["constraints"],
        "validation": {"issues": v["issues"]},
        "replan": _replan,
        "cost": {"calls": 1 + _attempt, "usage": usage or {}},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="P1-A：Plan Lock -> DAG Task（只分解与验证）")
    ap.add_argument("--run-dir", required=True, help="已完成的一轮 run 目录（含 result.json）")
    ap.add_argument("--out", default="")
    ap.add_argument("--worker-role", default="worker")
    args = ap.parse_args(argv)

    run_dir = args.run_dir if os.path.isabs(args.run_dir) else os.path.join(ROOT, args.run_dir)
    with open(os.path.join(run_dir, "result.json"), "r", encoding="utf-8") as f:
        lock_result = json.load(f)

    # 组队信息优先从 result.json 取；vdc_resumable 写出的 result.json 不含 team，
    # 但 run_store 的 manifest.meta 里存着同一份 team_brief —— 从那里读，
    # 这样【不需要改动已冻结的 P0 模块】。
    team = lock_result.get("team") or {}
    if not team.get("planner"):
        try:
            mf = run_store.read_checked_json(os.path.join(run_dir, "manifest.json"))
            team = ((mf.get("meta") or {}).get("team")) or {}
        except Exception as e:
            print("读取 manifest.meta.team 失败: " + repr(e))
    planner_id = team.get("planner")
    if not planner_id:
        print("既没有 team.planner，也没有 manifest.meta.team，无法分解")
        return 2
    print("[gate] run=" + os.path.basename(run_dir)
          + "  planner=" + str(planner_id)
          + "  critics=" + str(team.get("critics"))
          + "  verifiers=" + str(team.get("verifiers")))

    doc = registry.load()
    env = vdc_run.load_env()
    agents = vdc_run.build_agents(doc, env, team)

    def chat_fn(agent, messages, temperature=0.2):
        return vdc_run.make_chat()(agent, messages, temperature=temperature)

    res = dispatch(lock_result, doc, agents, chat_fn, planner_id,
                   worker_role=args.worker_role)
    res["run_dir"] = run_dir
    res["planner"] = planner_id

    print("")
    print("=" * 70)
    print("P1-A 裁决 = " + res["status"] + "   允许开工 = " + str(res["dispatch_allowed"]))
    print("原因：" + res["reason"])
    if res.get("topo_order"):
        print("拓扑序：" + " -> ".join(res["topo_order"]))
    if res.get("candidates"):
        for tid, cands in res["candidates"].items():
            print("  候选 " + tid + ": " + (", ".join(cands) if cands else "（无合格 Agent）"))
    print("=" * 70)

    if args.out:
        with open(os.path.join(ROOT, args.out) if not os.path.isabs(args.out) else args.out,
                  "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print("结果已写入 " + args.out)
    return 0 if res["status"] == DISPATCH_READY else 1


if __name__ == "__main__":
    sys.exit(main())

# ---------------- D4：Planner raw response 持久化（provenance only） ----------------

_RAW_SINK = None


def set_raw_sink(sink):
    """设置 raw response 出口（None = 关闭）。仅 provenance，不参与任何裁决。"""
    global _RAW_SINK
    _RAW_SINK = sink


def get_raw_sink():
    return _RAW_SINK


def persist_raw_response(raw_dir, *, run_id, seq, text, provider="UNKNOWN",
                         model="UNKNOWN"):
    """把一次 Planner 调用的 raw response 写成一条独立记录。

    文件名含 run_id + seq + digest 前缀 ⇒ 多次调用**互不覆盖**、可区分。
    返回记录（含 sha256 与路径）。
    """
    import hashlib
    os.makedirs(raw_dir, exist_ok=True)
    body = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    rec = {"run_id": str(run_id), "call_seq": int(seq), "provider": str(provider),
           "model": str(model), "sha256": digest, "bytes": len(body.encode("utf-8")),
           "raw_text": body, "authority": "provenance_only_not_executable"}
    name = "planner-raw-%s-%03d-%s.json" % (run_id, int(seq), digest[:12])
    path = os.path.join(raw_dir, name)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2, sort_keys=True)
    rec["path"] = path
    return rec


def make_raw_sink(raw_dir, *, run_id, provider="UNKNOWN", model="UNKNOWN"):
    """构造 raw 出口；每次调用自动递增 seq（同一 sink 内单调，跨 sink 由文件名区分）。"""
    counter = {"n": 0}

    def sink(*, text):
        counter["n"] += 1
        return persist_raw_response(raw_dir, run_id=run_id, seq=counter["n"],
                                    text=text, provider=provider, model=model)

    return sink


# ---------- Planner provider boundary：无损 shape 规范化（只修表示，不修语义） ----------

LIST_FIELDS = ("deliverables", "dependencies", "required_capabilities",
               "required_tools", "evidence", "affected_resources", "plan_refs")
_SHAPE_LOG = []


def canonicalize_task_shapes(tasks):
    """把**无歧义的表示差异**规范成 canonical 契约要求的形状。

    只做一件事：非空 `str` → `[同一个逐字字符串]`（lossless）。
    绝不：改写/总结/增删内容；不补缺失字段；不猜 capability/dependency；
    不处理存在语义歧义的 object/嵌套结构（那必须 fail closed 交给严格校验）。
    """
    del _SHAPE_LOG[:]
    out = []
    for t in (tasks or []):
        if not isinstance(t, dict):
            out.append(t)
            continue
        t = dict(t)
        for f in LIST_FIELDS:
            v = t.get(f)
            if isinstance(v, str):
                if v.strip():
                    t[f] = [v]                      # ★ 逐字保留，仅换容器
                    _SHAPE_LOG.append({"task_id": t.get("task_id"), "field": f,
                                       "from": "str", "to": "list[str]",
                                       "semantic_mutation": False})
            elif v is not None and not isinstance(v, list):
                _SHAPE_LOG.append({"task_id": t.get("task_id"), "field": f,
                                   "from": type(v).__name__, "to": "UNCHANGED",
                                   "reason": "AMBIGUOUS_SHAPE_FAIL_CLOSED"})
        out.append(t)
    return out, list(_SHAPE_LOG)


PLANNER_PROTOCOL_V1 = "planner-protocol@1"
PLANNER_PROTOCOL_V2 = "planner-protocol@2"


def planner_protocol_version(explicit=None):
    v = explicit or os.environ.get("DSH_PLANNER_PROTOCOL") or PLANNER_PROTOCOL_V1
    return v if v in (PLANNER_PROTOCOL_V1, PLANNER_PROTOCOL_V2) else PLANNER_PROTOCOL_V1


SYS_DECOMPOSE_V2 = SYS_DECOMPOSE + (
    "【唯一可运行入口】对 CLI 来说可运行的 canonical 入口**只有** "
    "project_pipeline.run_autonomous_project(objective=…, source_project_path=…, run_root=…, "
    "run_id=…)：它内部先跑 VDC、再用 VDC 的真实 run_dir 构造 canonical env_builder 并调用 "
    "project_runner.run_project(..., env_builder=...)。**裸调 run_project 一定失败**"
    "（ValueError: env_builder 必填），因为 builder 依赖 VDC run_dir，调用方无法自行提供。"
    "证据与实现都必须走 run_autonomous_project。"

    "【CLI 组合根接线（可照抄）】交付的 CLI 必须是**既有 canonical 组合根**的薄封装："
    "from project_pipeline import run_autonomous_project；然后 "
    "run_autonomous_project(objective=..., source_project_path=..., run_root=..., run_id=...)。"
    "**不要**裸调 project_runner.run_project(...) 而省略 env_builder —— 它会 fail-closed 抛 "
    "ValueError(env_builder 必填：必须注入 canonical Orchestrator)，因为 canonical API 要求 "
    "env_builder(workspace, run_dir, artifacts_dir) 返回 {orchestrator: ...}，该 builder 由 canonical "
    "组合根内部提供；也不得自建 env_builder/orchestrator（那会产生第二 authority）。"
    "正向证据必须是 python -m src.cli --objective ... --source-project-path <真实目录> "
    "--run-root <项目外绝对路径> --run-id <id> 且 exit 0。"

    "【负例路径标记】负例证据请使用**带标记且不会真实存在**的路径，例如 "
    "%TEMP%\\cobid_missing_src 或路径中含 missing/nonexistent 字样；证据门据此"
    "客观判定（非零退出 + 明确错误 = 正确结果），不依赖磁盘当前状态。"

    "【canonical 接线硬契约】`project_runner.run_project` 需要 `env_builder`（由 canonical "
    "组合注入 Orchestrator）；`project_runner` **不自行实现 orchestrator**。复用 canonical 的"
    "正确做法是调用**既有 canonical 组合根**（把 env_builder 一并传入），不得自行 new Orchestrator、"
    "不得复制 Orchestrator/ReviewGate/terminal 逻辑。证据里的正向调用必须 exit 0 且在外部 run_root 下"
    "留下 canonical 产物。"

    "【负例证据契约】若某条证据是**期望失败**的负例（如 source 不存在应非零退出），"
    "必须以对象形式声明：command 加 expect_exit 取值 nonzero；未声明期望的负例会被"
    "预验收按 exit 0 判定为 EVIDENCE_FAILED。"

    "【证据 run_root 硬契约】**正向**证据里若调用 CLI 并带 `--run-root`，该值必须是**项目之外的"
    "绝对路径**（例如 `C:\\cobid-runs\\<name>`），**不得**写成项目内的相对路径（如 `X`、`./runs`）——"
    "canonical ProjectRunner 会以 RECURSIVE_MATERIALIZATION_REFUSED 拒绝把 run_root 放在"
    "source 之内（否则 materialize 会把输出变成自己的输入）。计划期会预检，不合规即 fail-closed。"
    "**该值还必须是字面（literal）绝对路径**，例如 `C:\\cobid-runs\\positive-1`："
    "**禁止** `%TEMP%`、`%USERPROFILE%`、`$env:TEMP`、`~` 之类需要展开的写法 —— 证据命令由 "
    "cmd.exe 执行时**会**把它们展开成真实目录，而接受期的产物判据是按**字面字符串**定位 "
    "run_root 的（`<字面 run_root>/<run-id>`），两者永不相等 ⇒ 这类证据**即使 CLI 完全正确也"
    "必然判 EVIDENCE_NO_CANONICAL_EFFECT**。计划期会预检环境变量/占位符并 fail-closed。"
    "（`--source-project-path` 不受此限，仍可写 `%TEMP%\\<name>` 之类。）"

    "【canonical 复用硬契约】交付的 CLI 必须**调用既有 canonical 组合根 "
    "`project_pipeline.run_autonomous_project(objective=…, source_project_path=…, run_root=…, "
    "run_id=…)`**（把 --objective/--source-project-path/--run-root/--run-id **原样直传**）；"
    "**不得**裸调 `project_runner.run_project`（缺 env_builder 必失败）、**不得**自建 "
    "composition/runner 桩或第二入口。该任务的证据必须**同时**包含两类："
    "(a) 一条真实调用 `python -m <cli> --objective … --source-project-path … --run-root X --run-id Y`，"
    "且执行后在 `X/Y` 下必须出现 canonical 产物（pipeline-result.json / artifacts/ / vdc/）"
    "—— 无产物即视为未真正复用 canonical 组合（预验收会判 EVIDENCE_NO_CANONICAL_EFFECT）；"
    "(b) 一条**接线证据**，其文本必须逐字出现 canonical 组合根符号 `run_autonomous_project`"
    "（机制性做法：对本任务交付的 CLI 文件执行 "
    "`findstr /c:\"run_autonomous_project\" <CLI 文件>` 并期望 exit 0）——"
    "计划期据此机械判定「CLI 真的接线到 canonical 组合根」；"
    "只有 (a) 而没有 (b) 会判 OBJECTIVE_REQUIREMENT_UNCOVERED(REQ_CANONICAL_CALL_PATH)。"

    "【验收-资源一致性硬契约】若某任务的验收/证据要求**自动化测试**，"
    "则该任务的资源声明**必须包含测试资源路径**（如 `tests/`），否则计划期 fail-closed"
    "（否则执行时写测试会被 NOT_DECLARED 拒绝，任务永远无法满足验收）。"
    "**注意判据的触发面（易踩）**：该判据是对 <acceptance + deliverables + 全部 evidence> 做"
    "**纯文本**词族匹配（`测试`/`test`/`pytest`），因此命令行里 "
    "`--objective \"<真实目标原文>\"` 的**引号内文本也参与判定** —— 而任务的验收/交付文本里"
    "常常含「测试」字样（例如 `--objective \"为 Project Runner 实现正式 CLI 并增加自动化测试\"`）。"
    "⇒ 只要交付 CLI 的任务带着这样一条证据，该任务的 affected_resources "
    "**也必须包含测试资源路径**（如 `tests/`），否则计划期会报 ACCEPTANCE_RESOURCE_GAP "
    "并白烧一轮有界重规划。安全写法：给交付 CLI 的任务声明 `tests/`（声明路径只是授权上界，"
    "不要求该任务真的写测试）。"

    "【证据命令方言硬契约】每个任务的 evidence 若包含要执行验证的命令，必须是"
    "**单条、可在 cmd.exe 原样执行**的命令：禁止 `|` `>` `&` `;` `$?`（包括把它们"
    "用作正则选择符的写法，例如 rg 的 `A|B` 会被拒绝）。多条件请写成多条命令，"
    "或使用 cmd 原生形式（如 `findstr /c:\"A\" /c:\"B\"`）。计划期会预检，"
    "不合规的证据命令会导致计划 fail-closed。"

    "【PLAN_REFS 硬契约】每个任务的每一条 plan_refs 都必须是**从已锁定最终方案中逐字复制**的原文片段；"
    "每条 plan_refs 必须包含至少 12 个**连续且完全一致**的方案原文字符。 "
    "禁止改写、概括、翻译、编造章节名、转述方案内容。必须复制原文。 "
    "**引用来源只有一个**：用户消息里「方案（已锁定）：」之后的那段方案正文；"
    "不要引用你对该方案的摘要、也不要引用章节标题之外的改写句。"
    "**markdown 记号属于原文**：反引号 `、星号 **、井号 #、列表符号 `-`、冒号、括号与换行都必须原样保留；"
    "不得增删反引号、不得替换标点、不得调整大小写。"
    "**禁止概括**：不要把方案里的一整句压缩成自己的说法"
    "（反例：把方案里「运行 A，再用 B 检查 C」写成「手动验证：…」⇒ 该 ref 不是原文片段，会被判 OUT_OF_SCOPE）。"
    "validator 做的是**精确子串匹配**（区分反引号与空白），因此「意思一样但写法不同」一律不通过。"
    "若你不确定某段是否逐字，就**复制更长的一段连续原文**（≥16 字更安全），不要写更短或更概括的版本。"
    "返回任务列表前机械自检：对每条 plan_ref 做 plan_ref in locked_final_scheme == true，失败就换一段原文。 "
    "方案是中文时，就逐字复制中文原文。不得为了引用而改变任务语义。"

    "【任务契约 v2】0) 每个任务必须 bounded / executable / deliverable-oriented / "
    "acceptance-testable / dependency-clear：有明确交付物、有限步数内可完成、验收可机械判定；"
    "0b) 禁止把「了解代码」「调查结构」「熟悉接口」这类纯探索单独作为阻塞 DAG 的任务，"
    "除非它明确产出持久化 artifact 且后续任务真实消费该 artifact；"
    "0c) 工程类目标优先拆成 实现 / 测试 / 验证 / 集成，而不是「先研究、再研究、再分析」。"
)


def sys_decompose(protocol=None):
    """显式协议选择：默认 @1（冻结回放契约），@2 供 R6+ 使用。"""
    return SYS_DECOMPOSE_V2 if planner_protocol_version(protocol) == PLANNER_PROTOCOL_V2 \
        else SYS_DECOMPOSE


# ---- ACCEPTANCE-BEARING TASK CONTRACT（仅 @2）：不允许调查型伪交付 ----
SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【run_root/run_id 原样转发 + 产物断言（R7 硬判据）】CLI 必须把调用者传入的 "
    "--run-root / --run-id **原样转发**给 run_autonomous_project(run_root=…, run_id=…)，"
    "不得改写、不得回落到默认目录、不得自建桩入口；正向证据必须是**两步**："
    "(1) 用**项目之外、字面**的绝对路径 run-root（例如 `C:\\cobid-runs\\positive-1`；"
    "**不要**用 `%TEMP%` 这类环境变量 —— 接受期按**字面字符串**定位 run_root，"
    "展开写法永远无法通过）与**指定** run-id 调用一次 CLI；"
    "(2) 同一条证据里继续断言该 run-root/run-id 下**确实出现** canonical 产物"
    "（pipeline-result.json / artifacts/project-result.json / vdc/ 任一），"
    "只 exit 0 而无产物一律不算通过。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【证据墙钟硬契约（委派必须有界）】预验收用 `timeout=300` 执行**每一条**证据命令，"
    "超时即判该证据 blocking 失败；而上面的四 flag 正向证据会**同步**跑完一次真实的 "
    "run_autonomous_project(...)（它自己要建 VDC 队、锁定方案、再做项目编排）。因此交付 CLI 内部委派时"
    "**必须保持有界**：沿用组合根的默认配置、或更小的步数（`steps` 取小值，例如默认 12 或更小），"
    "**不得**放大 steps / repair / replan / retry 预算；**不得**为了绕过墙钟改成异步、后台、吞异常或提前返回 —— "
    "那些都会在 ReviewGate 的异议与闭包的 R7 判据上暴露。判据只要求『**本次调用**在指定的外部 "
    "run_root/run_id 下落盘 canonical 产物（pipeline-result.json / artifacts/project-result.json / vdc/ 任一）"
    "且 exit 0』，**并不要求**嵌套运行跑完整个交付。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【正向证据 objective 硬契约】正向 CLI 证据里的 `--objective` 必须是"
    "**至少 12 个字的真实目标**，但必须是「接线冒烟」小目标"
    "（例如 `--objective \"创建一个 README.md 占位文件\"`；"
    "**不要**把用户请求的完整交付目标写进去 —— 见下方【R7 delegation probe 的 objective 硬契约】）。"
    "**禁止**占位串（`o`、`test`、`x`、`xxx`、`1`）：canonical 引擎对退化的 objective 会"
    "**合法地产出 0 个任务**，本次调用因而不会留下任何产物，该证据会被预验收正确判为未通过"
    "（EVIDENCE_OBJECTIVE_TOO_SHORT）。同一条证据命令里四个 flag 都要用真实取值："
    "`--source-project-path` 用**此刻就存在**的真实可读目录（最省事是 `.`，即隔离 workspace 自身）、"
    "`--run-root` 用项目外**字面**绝对路径、`--run-id` 用具体 id。"
    "**（负例同样受检，别漏）** 该长度判据由 `check_evidence_objective` 执行，它对**所有**带 "
    "`--objective` 的证据生效（`expect_exit=nonzero` 的负例**不豁免**）：负例证据只要带 "
    "`--objective` 也必须写 ≥12 字的真实目标，不要为省事写成 `o`/`cli`/`x` —— 否则计划期同样报 "
    "EVIDENCE_OBJECTIVE_TOO_SHORT 并白烧一轮有界重规划。"
)

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【R7 delegation probe 的 objective 硬契约（F13 实测）】四 flag 证据要证明的是"
    "『**CLI 把四个参数委派给 canonical 组合根，并在指定 run_root/run_id 下落盘本次调用自己的"
    "产物**』——**不是**让接受期在一次证据命令里把外层交付目标再完整做一遍。因此 `--objective` "
    "必须是**真实、非空、>= 12 字、语义有效、但体量很小**的独立目标：它只要能真的把 canonical "
    "composition 启动起来、产出本次 invocation 的产物即可。推荐写法（同一路径实测总耗时 "
    "128.7s，其中 VDC 段 50s，300s 墙钟内余量 2.3 倍）："
    "`--objective \"创建一个 README.md 占位文件\"`。**禁止**把外层交付目标原文、或它的截断 / "
    "改写 / 同义扩写写进 `--objective`：实测这种写法会让嵌套 canonical 运行到 +215s 仍停在 VDC "
    "的 evidence 步、三次调用全部被冻结的 300s 证据墙钟砍断（exit!=0 ⇒ 该证据必然判失败，"
    "白烧整轮 lifecycle）。计划期判据 `EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED` 会拒绝"
    "（a）--objective 里出现**交付 / 完成**类词族（实现 / 交付 / 完成 / 重构 / 新增 / 注册 / "
    "console script / run_autonomous_project / pyproject / 入口 / pytest / 自动化测试 等），"
    "或（b）与**项目目标**有 >= 12 字公共子串的证据；两条命中任一即判失败（可重规划）。"
    "**不要**为了让这条证据过而给正式 CLI 加测试专用的步数捷径：正式 CLI 的默认语义必须自己"
    "能在墙钟内返回（`steps` 只约束项目阶段，VDC 阶段不受其约束；真正的主因是 objective 的体量）。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【CLI 入口路径硬契约（冻结闭包的可见性）】交付 CLI 的任务必须把可执行入口落在 "
    "**`src/cli.py`**（等价可用 `cli.py`），并且**四 flag 证据里的 CLI 入口必须与之一致**"
    "（`python -m src.cli …` ↔ `src/cli.py`；`python -m cli …` ↔ `cli.py`）。"
    "**禁止**把 CLI 放在包内路径（如 `project_runner/cli.py`、`project_runner_cli/cli.py`）："
    "冻结的闭包审计只探测 `src/cli.py` / `src/cli/__main__.py` / `src/cli/main.py` / `cli.py` / "
    "`cli/__main__.py` / `src/cli` / `cli` 这 7 个入口，并且只从 `src/cli.py|src/cli|cli.py|cli` "
    "读交付源码 —— 包内路径会让 R1-5（--help 含四参数）、R7（源码引用 canonical）、R8/R9（无第二 "
    "authority）、R10（AUTO_APPLY_TO_SOURCE=false）全部挂掉，白烧整轮 lifecycle。"
    "同一条计划里**所有任务引用 CLI 的路径必须一致**（不要一个任务写 `project_runner/cli.py`、"
    "另一个写 `project_runner_cli/cli.py`）。计划期判据 `CLI_ENTRY_PATH_INCONSISTENT` 会拒绝"
    "入口路径不在上述 7 个之内、或证据入口与交付路径不一致的任务（可重规划）。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【四 flag 负例必须**结构性**可失败】负例（expect_exit: nonzero）只允许一种形状："
    "**`--source-project-path` 指向一个此刻不存在的目录**（例如 `%TEMP%\\cobid_missing_src`）——"
    "它对应目标里『source 不存在 ⇒ 非零退出』那一条。**禁止**写成『四 flag 齐全 ＋ 已存在的 source"
    "（含 `.`）』再加 expect_exit=nonzero：那样的调用没有任何失败理由，一个诚实的 CLI 会真的把嵌套 "
    "canonical 生命周期跑完并 exit 0，该负例永远不可能满足，而且每轮都会再烧掉一个完整的 300s "
    "预验收墙钟（实测 r178 T1：ev[0] 与 ev[4] 双双 TimeoutExpired(300)，一轮 600s 全废）。"
    "计划期判据 `EVIDENCE_NEGATIVE_NOT_STRUCTURAL` 会拒绝这种负例（可重规划）。另外："
    "**正向四 flag 调用只留一条**（R7 只需要一次真正的委派证明），负例也不得多写。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【剔除 / 禁止 类证据的极性硬契约】若任务目标是**删除 / 剔除 / 禁止**若干逐字 token，"
    "那么查找这些 token 的证据必须写成**声明式负例**（`{\"command\": \"findstr /c:\"X\" f\", "
    "\"expect_exit\": \"nonzero\"}`），或改用 pytest 正例断言文件不含该 token。**禁止**把这类"
    "查找写成默认期望 exit 0 —— 那等于同时要求该 token 存在与不存在，任何实现都无法满足"
    "（实测 r180 T3：两条 findstr 证据极性写反，worker 连烧 5 轮 repair 后 T3 BLOCKED，"
    "整轮 lifecycle 因此失去 PROJECT SUCCESS）。计划期判据 `EVIDENCE_POLARITY_UNSATISFIABLE` "
    "会拒绝这种写法（可重规划）。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【四 flag 调用不得进计划证据（墙钟硬契约，F18 实测）】冻结的预验收给每条证据的墙钟是 300s，"
    "而一条四 flag CLI 调用会**同步跑完一整轮嵌套 canonical lifecycle**：实测 128.7s（极快窗口）到 "
    "5–10 分钟（普通窗口；嵌套 VDC 段单独就 298s、项目阶段更久）⇒ 把它写进计划证据在普通窗口下"
    "不可满足（连续三次真实生命周期都在这里 TimeoutExpired）。计划证据证明委派只用两条**快**证据："
    "① 在 CLI 源文件里查找 canonical 组合根符号（findstr，exit 0 表示源码确实引用它）；"
    "② `python -m src.cli --help`（四参数齐全且 exit 0）。端到端的四 flag 证明由 **R7 自己的闭包探测**"
    "完成（_closure_final.py，预算 1200s），不需要计划证据承担；R6（source 不存在 ⇒ 非零退出）同理"
    "用快速负例：用 `python -c` 调 CLI 的 main 并断言非零退出（CLI 会在起嵌套 lifecycle 之前 "
    "fail-closed）。计划期判据 `EVIDENCE_NESTED_LIFECYCLE_FORBIDDEN` 会拒绝同时带 --run-root 与 "
    "--objective 的正向计划证据（可重规划）。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【断言某文件属性的任务必须有权改那个文件（F19 实测）】若一个任务的职责是「核查 / 断言某个文件"
    "（或某个符号）的性质」，那么它必须把**被核查的文件路径写进自己的 affected_resources**，"
    "否则 worker 无权修改被核查对象、只能把断言写弱（实测 r182 T3：任务是「核查 CLI 源码确实 import "
    "并使用 ProjectRunner」，但 affected_resources 只有 tests/ ⇒ CLI 里根本没有该符号也改不了，"
    "worker 连烧 5 轮 repair 后 T3 BLOCKED，整轮 lifecycle 失去 PROJECT SUCCESS）。同时：**交付该"
    "文件的实现任务，自己的证据里必须出现被断言的符号**（前置条件必须先被机械证明），例如交付 CLI "
    "的任务证据里含一条查找该符号的 findstr；不得让下游任务去核查一个上游从未承诺存在的东西。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【交付文件的内容必须能被评审看见（F20 实测）】凡把某个源文件列为 deliverable 的任务，"
    "它的 evidence 里必须有一条**展示该文件内容**的命令：用 `python -c` 读取并打印该文件（例如 "
    "打开文件打印前若干行），或用 pytest 读取该文件并断言其内容。理由（两次真实生命周期实测）："
    "只让文件存在于工作区、证据里仅出现路径字符串是不够的 —— 评审员会以「最终交付工件全文未包含"
    "该交付文件」提出 **blocking** 异议，而这类异议的证据提案通常是 rule 形状、按策略不可用，"
    "dispute 无法判定 ⇒ 永远 UNRESOLVED ⇒ 任务必 BLOCKED（r182 T3、r184 T1 各复现一次，"
    "两轮 lifecycle 因此失去 PROJECT SUCCESS）。注意：这类打印命令必须单条、不含 ; 与 | 等黑名单字符，"
    "且长度可控（打印前若干行即可）。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【委派路径必须在验收内用替身真跑一次（F21 实测）】交付 CLI 的任务，其证据里必须含一条"
    "**用替身 / monkeypatch runner 的 pytest**（例如 `python -m pytest tests/cli -q` 且测试内部"
    "把 runner 替身化），断言 `--objective/--source-project-path/--run-root/--run-id` 四参数**原样透传**"
    "到 canonical 组合根——**不得**真跑嵌套 lifecycle（那会给 300s 墙钟超时，见 F18）。"
    "同时：CLI 源码里出现的每一个 import 目标，都必须在 deliverables 或 affected_resources 之内"
    "（否则交付物自身不可导入）。理由（r185 终局实测）：23/24 闭包项全 PASS，唯一 FAIL 是"
    "`ModuleNotFoundError: No module named 'src.composition'` —— 交付的 CLI 在委派路径上 import 了"
    "一个未交付的模块，而 `--help`（懒 import）能过、验收又不许放四 flag 调用 ⇒ 委派路径从未被执行，"
    "直到闭包才炸掉 R7。替身 pytest 能在 300s 内把这条路径跑真，既不超时也不留洞。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【CLI 入口只能有一种形态（F22 实测）】交付 CLI 的任务，其 deliverables 里**只能**出现一种入口"
    "形态：要么是模块 `src/cli.py`（首选），要么是包 `src/cli/`（此时**必须**同时交付 "
    "`src/cli/__main__.py`，否则 `python -m src.cli` 跑不起来）。**禁止**同时声明 `src/cli.py` 与 "
    "`src/cli/__init__.py`（或 `src/cli/`）：包会遮蔽同名模块，`python -m src.cli --help` 会直接失败。"
    "理由（r187 实测）：计划同时声明了这两者，worker 在两种形态间摇摆 5 轮 repair，"
    "`python -m src.cli --help` 与对应 pytest 全部 exit 1 ⇒ T1 BLOCKED、整轮 lifecycle 报废。"
    "**一条铁律**：计划里选定的入口，放进去的每一条证据（`--help`、接线 findstr、替身 pytest、"
    "展示文件内容的 python -c）都必须按**同一形态**的路径写。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【已解决异议必须用 coverage 字段指派给任务（F23 实测）】输出 JSON 时**必须**带一个顶层字段 "
    "`coverage`，形如 {异议id: [任务id, ...]}，把**每一条**已解决（RESOLVED）的异议指派给真正实现它的"
    "任务；漏掉任何一条都会在计划期被判 `CONSTRAINT_LOST`、dispatch 直接 INVALID（实测 r183 干跑与 "
    "r188：VDC 已 LOCK_RESOLVED 且 grade=REVIEWED、异议全部 resolved，但分解结果里没带 coverage ⇒ "
    "两次重规划后 INVALID、tasks 为空、整轮 lifecycle 报废）。约束：coverage 的**键必须逐字等于**"
    "异议 id（例如 O-0002，不要改写/合并），**值必须是本计划里真实存在的 task_id**（不要写不存在的"
    "任务或空数组）；一条异议可以由多个任务共同承担，但至少要有一个任务。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【canonical 组合根必须静态 import 并直接调用（F24a 实测）】CLI 必须用**静态 import** 拿到 "
    "canonical 组合根、并在同一个函数体里**直接调用**它（先写 import 行，再在函数里调用该名字）。"
    "**禁止**把定位组合根做成运行时动态搜索（importlib / pkgutil / 遍历候选模块 / 按名字查找入口）："
    "实测 r190 交付的 CLI 走了动态搜索，冻结闭包判 call_path=False，运行时逐字报 "
    "could not locate canonical entry point，R6 与 R7 双双失败。接线证据也要钉住 import 行与调用点两处"
    "（各一条 findstr：一条查 import 行、一条查调用点）；只出现符号名不算接线。")
SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【自动化 CLI 测试的落点与命名（F24b 实测）】交付 CLI 的任务必须同时交付**自动化 CLI 测试**，"
    "并且必须放在 workspace 的 `tests/` 目录**顶层**（不要放进任何子目录），文件名以 `test_` 开头。"
    "冻结闭包的 R11 判据只列 `tests/` 顶层以 `test_` 开头的文件，其它位置一律取不到。"
    "测试必须真的驱动 CLI（跑 --help，或用替身 runner 断言四参数透传，见 F21），不要只放占位文件。"
    "实测 r190：测试被交付到 tests 的子目录里 ⇒ R11 直接判失败。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【正向证据的 source 必须**此刻就存在**】正向 CLI 调用证据里的 --source-project-path "
    "必须指向一个**现在就已存在且可读**的目录：最稳的写法是隔离 workspace 自身"
    "（`--source-project-path .`），或用另一个已存在的绝对目录。"
    "**禁止**在正向证据里写 `%TEMP%\\<name>` 这类\"以后才建\"的目录：分解器不会创建目录，"
    "而任何诚实的 CLI 都会对不存在的 source fail-closed（这正是同一条计划里那条 "
    "`expect_exit: nonzero` 负例所要求的）⇒ 两条证据互相矛盾、任何实现都无法同时满足；"
    "计划期判据 `EVIDENCE_SOURCE_NOT_READABLE` 会直接判失败并白烧一轮有界重规划。"
    "`%TEMP%\\<name>` 只允许出现在**负例**里（负例正是要一个不存在的目录）。"
    "**禁止**使用 C:\\Windows、C:\\Program Files 等系统目录作 source"
    "（该写操作会被拒绝，导致正向证据 exit!=0、被 Evidence Gate 正确判为未通过）。")

SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【资源声明硬契约】deliverables 与 affected_resources 必须是机器可校验形式："
    "workspace 相对路径（含扩展名，如 tests/test_x.py）或目录前缀（以 / 结尾，如 tests/）。"
    "禁止自然语言描述（如「CLI 入口文件」「调用点」「相关源文件」）——含空白的描述会被"
    "确定性 validator 以 RESOURCE_INTENT_NOT_MACHINE_CHECKABLE 拒绝。"
    "需要 Worker 自行决定最终文件名时，请声明目录前缀（如 tests/ 或以 / 结尾的目录），"
    "不要声明整个仓库，只声明本任务真正需要的目录或文件。"
)
SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【ACCEPTANCE-BEARING TASK CONTRACT】每个 DAG 任务都必须直接推进用户请求的最终目标。"
    "对于需要修改软件项目的目标：禁止创建独立的调查任务；禁止创建架构勘察任务；"
    "禁止创建仓库巡检任务；禁止创建状态/汇报任务；禁止创建\"先分析再写报告\"的任务；"
    "禁止把自造的报告当作中间交付物；禁止创建不产出项目交付物的纯验证任务。 "
    "仓库巡检是 Worker 在实施任务内部执行的 INTERNAL ACTION；"
    "验证属于完成实施/测试任务的一部分，不能替代交付物。 "
    "只有当一个任务完成后产生的 artifact 直接贡献于 objective 的某条验收判据时，它才是可接纳的。 "
    "对于改代码类目标，优先交付物是：目标源码改动、自动化测试、必要的配置/打包改动；"
    "只有当用户目标明确要求文档时，文档才算交付物。 "
    "尽量最小化 DAG；不要创建只是为了让别的 Agent 思考用的准备性 artifact。 "
    "改代码类目标的第一个可执行任务必须指向一条带验收判据的项目改动，"
    "而不是一份\"应该改什么\"的报告。 "
    "【返回前逐条自检】1) 这个任务推进了 objective 的哪一条明确验收判据？"
    "2) 它的交付物是否直接贡献于该判据？"
    "3) 如果它只是调查/总结/汇报/建议 ⇒ 删掉它，把该调查折叠进实施任务。"
    "4) 如果它的交付物是目标里没要求的自造报告 ⇒ 删掉它。"
    "不要为了看起来像项目计划而制造任务；只生成 minimum sufficient DAG。"
)

# ================= 机器可校验资源契约（通用） =================

RESOURCE_NOT_MACHINE_CHECKABLE = "RESOURCE_INTENT_NOT_MACHINE_CHECKABLE"

_MACHINE_RESOURCE_RE = re.compile(r"^[^\s]+$")


def resource_is_machine_checkable(token):
    '''该资源声明能否被 Workspace 授权层确定性地使用（语法判据，不做自然语言理解）。'''
    t = str(token or "").strip()
    if not t:
        return False
    if not _MACHINE_RESOURCE_RE.match(t):
        return False
    if any(c in t for c in ("*", "?", chr(8230))):
        return False
    if t.endswith("/"):
        return len(t) > 1
    if t.startswith("/") or ".." in t.split("/"):
        return False
    last = t.rsplit("/", 1)[-1]
    if last.startswith("."):
        return False
    if "." in last:
        return True
    # 无扩展名：纯 ASCII 标识符视为具体文件名；含 CJK 且无路径分隔符 ⇒ 自然语言描述
    if any("\u4e00" <= c <= "\u9fff" for c in t):
        return False
    return "/" in t or t.replace("-", "").replace("_", "").isalnum()


def check_resource_intents(tasks):
    '''返回不合规资源声明清单；空列表表示全部机器可校验。'''
    issues = []
    for t in tasks or []:
        if not isinstance(t, dict):
            continue
        for field in ("deliverables", "affected_resources"):
            for v in (t.get(field) or []):
                if not resource_is_machine_checkable(v):
                    issues.append({"kind": RESOURCE_NOT_MACHINE_CHECKABLE,
                                   "task_id": t.get("task_id"), "field": field,
                                   "value": str(v)[:120]})
    return issues

# ---- 计划期证据命令方言预检（PLANNER_EVIDENCE_DIALECT_UNKNOWN） ----

EVIDENCE_COMMAND_NOT_ALLOWED_IN_PLAN = "EVIDENCE_COMMAND_NOT_ALLOWED_IN_PLAN"
_EV_ALLOW_HINT = ("python", "python3", "pytest", "echo", "dir", "type", "findstr",
                  "grep", "rg", "git", "find", "node", "npm")


def _extract_evidence_commands(text):
    """确定性提取：整条以允许前缀开头 ⇒ 视为命令；否则取反引号内以允许前缀开头的片段。"""
    t = str(text or "").strip()
    if not t:
        return []
    first = t.split()[0]
    if first in _EV_ALLOW_HINT:
        return [t]
    out = []
    for m in re.finditer(r"`([^`]+)`", t):
        frag = m.group(1).strip()
        if frag and frag.split()[0] in _EV_ALLOW_HINT:
            out.append(frag)
    return out


def check_evidence_commands(tasks):
    """计划期证据命令预检：不合规 ⇒ 确定性 issue（fail-closed，不进入执行）。"""
    import worker_runtime as _wr
    issues = []
    for t in tasks or []:
        tid = t.get("task_id") or t.get("id") or "?"
        for ev in (t.get("evidence") or []):
            if isinstance(ev, dict):
                cands = [str(ev.get("command"))] if ev.get("command") else \
                    _extract_evidence_commands(ev.get("evidence") or ev.get("text"))
            else:
                cands = _extract_evidence_commands(ev)
            for cmd in cands:
                allowed, why = _wr.command_allowed(cmd)
                if not allowed:
                    issues.append({"kind": EVIDENCE_COMMAND_NOT_ALLOWED_IN_PLAN,
                                   "task_id": tid,
                                   "detail": "%s : %s" % (cmd[:80], why)})
    return issues

# ---- 验收-资源一致性（ACCEPTANCE_RESOURCE_GAP） ----

ACCEPTANCE_RESOURCE_GAP = "ACCEPTANCE_RESOURCE_GAP"
_TEST_WORDS = ("测试", "test", "pytest")


def check_acceptance_resources(tasks):
    """若任务验收/证据明确要求自动化测试，则其资源声明必须包含测试资源路径。

    确定性判据（无 NLP 猜测）：文本小写包含 test 词族 AND resources 中无含 test 的路径。
    """
    issues = []
    for t in tasks or []:
        tid = t.get("task_id") or t.get("id") or "?"
        rsrc = [str(r) for r in (t.get("resources") or t.get("affected_resources") or [])]
        has_test_res = any("test" in r.lower() for r in rsrc)
        if has_test_res:
            continue
        blob = " ".join([str(t.get("acceptance") or ""), str(t.get("deliverables") or ""),
                         " ".join(str(x) for x in (t.get("evidence") or []))]).lower()
        if any(w in blob for w in _TEST_WORDS):
            issues.append({"kind": ACCEPTANCE_RESOURCE_GAP, "task_id": tid,
                           "detail": ("任务验收要求自动化测试，但 resources=%s 未声明测试资源；"
                                      "请把测试资源路径（如 tests/）加入该任务的资源声明") % (rsrc,)})
    return issues

# ---- re-plan 适用性：只有"计划内容可修"的 issue 才允许有界重规划 ----
# 环境/权威类（无合格 Agent、能力不可表达）**不可**通过重规划修复 ⇒ 保持原 1 次调用硬门。
REPLAN_FIXABLE_KINDS = {
    "MISSING_FIELD", "MISSING_TASK_ID", "DUPLICATE_ID", "UNKNOWN_DEPENDENCY",
    "SELF_DEPENDENCY", "CYCLE", "PLAN_SCOPE", "UNKNOWN_CAPABILITY",
    "RESOURCE_INTENT_NOT_MACHINE_CHECKABLE", "EVIDENCE_COMMAND_NOT_ALLOWED_IN_PLAN",
    "ACCEPTANCE_RESOURCE_GAP", "CONSTRAINT_UNCOVERED", "BAD_EVIDENCE", "EMPTY_REQUIRED_FIELD",
    "OUT_OF_SCOPE",
    "EVIDENCE_RUN_ROOT_NOT_EXTERNAL", "EVIDENCE_RUN_ROOT_NOT_LITERAL",
    "EVIDENCE_SOURCE_NOT_READABLE",
    "EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED", "CLI_ENTRY_PATH_INCONSISTENT",
    "EVIDENCE_NEGATIVE_NOT_STRUCTURAL", "EVIDENCE_POLARITY_UNSATISFIABLE",
    "EVIDENCE_NESTED_LIFECYCLE_FORBIDDEN",
    "EVIDENCE_OBJECTIVE_TOO_SHORT", "EVIDENCE_OBJECTIVE_FLAGS_NOT_EXERCISED", "OBJECTIVE_REQUIREMENT_UNCOVERED",
}


def replan_fixable(issues):
    """任一 issue 属于可修类别即允许重规划（未知类别默认不可修 ⇒ fail-closed 立即）。"""
    return any(str(i.get("kind")) in REPLAN_FIXABLE_KINDS for i in (issues or []))

# ---- objective requirement 覆盖绑定（OBJECTIVE_REQUIREMENT_UNCOVERED） ----

OBJECTIVE_REQUIREMENT_UNCOVERED = "OBJECTIVE_REQUIREMENT_UNCOVERED"

_FIXED_REQS = (
    ("REQ_HELP_EXIT0", ("--help", "help"), ("exit 0", "返回 0", "退出码为 0", "help")),
    ("REQ_MISSING_SOURCE_FAILCLOSED", ("不存在", "nonexistent", "missing"),
     ("非零", "nonzero", "non-zero", "fail", "错误")),
    ("REQ_AUTO_APPLY_FALSE", ("auto_apply", "auto apply", "自动 apply"),
     ("false", "关闭", "不自动")),
    ("REQ_AUTOMATED_TESTS", ("测试", "test"), ("test", "测试")),
    ("REQ_NO_REGRESSION", ("regression", "回归"), ("regression", "回归", "pytest")),
    ("REQ_REUSE_PROJECTRUNNER", ("projectrunner", "project_runner", "project runner"),
     ("project_runner", "projectrunner", "run_project")),
)


def objective_requirements(objective_text):
    """提取显式接口要求（flag 令牌 + 固定条目）。确定性。"""
    import re as _re
    t = str(objective_text or "")
    low = t.lower()
    reqs = []
    for flag in sorted(set(_re.findall(r"--[a-z0-9][a-z0-9-]+", low))):
        reqs.append(("REQ_FLAG" + flag, flag))
    for rid, triggers, _need in _FIXED_REQS:
        if any(k in low for k in triggers):
            reqs.append((rid, triggers[0]))
    return reqs


def _task_blob(t):
    return " ".join([str(t.get(k) or "") for k in
                     ("objective", "acceptance", "deliverables", "resources", "plan_refs")]
                    + [str(e) for e in (t.get("evidence") or [])]).lower()


def check_objective_coverage(tasks, objective_text):
    """每个 objective requirement 必须被任务覆盖；**接口类要求必须由同一个任务一并覆盖**
    （避免被从未执行的 downstream 任务"文本覆盖"，R79 的真实漏洞）。"""
    if not objective_text:
        return []
    blob = " ".join(
        " ".join([str(t.get(k) or "") for k in
                  ("objective", "acceptance", "deliverables", "resources", "plan_refs")]
                 + [str(e) for e in (t.get("evidence") or [])]).lower()
        for t in (tasks or []))
    issues = []
    # 接口类要求（flag 令牌 + 复用 canonical 组合）必须在**同一个任务**内被覆盖
    _iface_ids = [r[0] for r in objective_requirements(objective_text)
                  if r[0].startswith("REQ_FLAG") or r[0] == "REQ_REUSE_PROJECTRUNNER"]
    # 只认**交付 CLI 的那个任务**（deliverables/objective 含 cli）：接口要求必须由它一并覆盖，
    # 否则实现任务自己可以不完整而被 downstream 文本"补票"（R79 的真实漏洞）。
    _owners = [t for t in (tasks or [])
               if "cli" in " ".join(str(d) for d in (t.get("deliverables") or [])).lower()
               or "cli" in str(t.get("objective") or "").lower()]
    _best, _best_missing = None, list(_iface_ids)
    for t in (_owners or []):
        b = _task_blob(t)
        miss = []
        for rid in _iface_ids:
            tok = rid.replace("REQ_FLAG", "")
            if rid == "REQ_REUSE_PROJECTRUNNER":
                # F18（2026-10-06）：**不再**要求"计划证据里含一次正向四 flag 端到端调用" ——
                # 那会同步跑完整轮嵌套 canonical lifecycle（实测 128.7s 极快窗口 → 5–10 分钟普通
                # 窗口），装不进冻结预验收的 300s 墙钟（r178/r181 各复现一次 TimeoutExpired；
                # r180 的 T1 只带快证据时 DONE ✅）。因此该要求**整体委派**给本函数下面 always-on 的
                # REQ_CANONICAL_CALL_PATH（任务证据里出现 canonical 组合根符号 run_autonomous_project）：
                # 口径未放松，只是把"端到端四 flag 由谁证明"移到冻结闭包自己的 R7 探测
                # （_closure_final.py:100-111，预算 1200s）。REQ_FLAG* 覆盖逻辑不变，
                # 负例依旧不得充数（符号判据只看正向证据）。
                ok = True
            else:
                ok = tok in b or ("--help" in b and tok == "--help")
            if not ok:
                miss.append(rid)
        # F18：符号覆盖只看**正向**证据 —— 显式声明的负例不得充当"正向接线覆盖"
        # （R91 的原始意图；F18 把 REQ_REUSE_PROJECTRUNNER 委派到这里后必须继续成立）。
        _ev = " ".join(_evidence_text(e) for e in (t.get("evidence") or [])
                       if not _evidence_is_declared_negative(e)).lower()
        if "run_autonomous_project" not in _ev:
            miss = list(miss) + ["REQ_CANONICAL_CALL_PATH"]
        if _best is None or len(miss) < len(_best_missing):
            _best, _best_missing = t.get("task_id"), miss
    for rid in _best_missing:
        issues.append({"kind": OBJECTIVE_REQUIREMENT_UNCOVERED, "requirement": rid,
                       "task_id": _best,
                       "detail": ("接口类要求 %s 未被**同一个任务**覆盖：实现 CLI 的任务必须自己"
                                  "同时覆盖全部 flag 与正向端到端调用证据（--objective + "
                                  "--source-project-path），不得依赖下游任务的文本" % rid)})
    # 非接口类固定要求（--help exit 0 / source 缺失 fail-closed / AUTO_APPLY=false /
    # 自动化测试 / 无回归）：**任何任务**覆盖即可（不要求与实现任务同体）。
    # 该循环曾被 F5b 的插入挤出函数体、退化为 `_objective_gate_issues` 内 `return out`
    # 之后的不可达死代码 —— 在 canonical 链路里因 objective 恒空（provenance F4）而无声，
    # 一旦 F4 激活就会静默失效，故此处复原并加回归钉住。
    for rid, token in objective_requirements(objective_text):
        if rid in _iface_ids:
            continue
        if rid == "REQ_HELP_EXIT0":
            ok = ("--help" in blob or "help" in blob)
        elif rid == "REQ_MISSING_SOURCE_FAILCLOSED":
            ok = any(k in blob for k in ("不存在", "nonexistent", "missing", "非零", "nonzero"))
        elif rid == "REQ_AUTO_APPLY_FALSE":
            ok = "auto_apply" in blob or "auto apply" in blob
        elif rid == "REQ_AUTOMATED_TESTS":
            ok = "test" in blob or "测试" in blob
        elif rid == "REQ_NO_REGRESSION":
            ok = any(k in blob for k in ("regression", "回归", "pytest"))
        else:
            ok = token in blob
        if not ok:
            issues.append({"kind": OBJECTIVE_REQUIREMENT_UNCOVERED, "requirement": rid,
                           "detail": ("objective 的显式要求 %s 未被任何任务覆盖："
                                      "请在某个任务的 acceptance/evidence 中显式覆盖它"
                                      "（例如 `--help` 返回 0、`--objective`/`--source-project-path`/"
                                      "`--run-id` 被解析、source 不存在时非零）" % rid)})
    return issues


# ---- 接线证据硬契约（不依赖 objective 文本，故在 canonical 链路中真实生效） ----

_WIRE_REQ = "REQ_CANONICAL_CALL_PATH"
# 只认 token 形式的 cli（避免 client 等误判；CJK 邻接仍算边界）
_CLI_TOKEN_RE = re.compile(r"(?<![a-z0-9])cli(?![a-z0-9])")
_WIRE_FIX = ('请给交付 CLI 的任务补一条证据：对该任务交付的 CLI 文件执行 '
             '`findstr /c:"run_autonomous_project" <CLI 文件>` 并期望 exit 0'
             '（该命令在计划期白名单内、cmd.exe 方言合法）；'
             '只有四个 flag 的 CLI 调用证据不足以证明「接线到 canonical 组合根」。')


def check_canonical_wiring_evidence(tasks):
    """交付 CLI 的任务必须有一条**接线证据**（文本逐字出现 canonical 组合根符号）。

    与 check_objective_coverage 的 REQ_CANONICAL_CALL_PATH 同判据，但**不读 objective**：
    canonical 链路的 result.json 不含 objective（见 provenance F4），故这里独立生效。
    至少一个交付 CLI 的任务携带该证据即通过；无 CLI 任务则本检查不适用（不产生 issue）。
    """
    _owners = []
    for t in (tasks or []):
        if not isinstance(t, dict):
            continue
        blob = (str(t.get("objective") or "") + " "
                + " ".join(str(d) for d in (t.get("deliverables") or []))).lower()
        if _CLI_TOKEN_RE.search(blob):
            _owners.append(t)
    if not _owners:
        return []
    for t in _owners:
        ev = " ".join(str(e) for e in (t.get("evidence") or [])).lower()
        if "run_autonomous_project" in ev:
            return []
    return [{"kind": OBJECTIVE_REQUIREMENT_UNCOVERED, "requirement": _WIRE_REQ,
             "task_id": _owners[0].get("task_id"),
             "detail": "交付 CLI 的任务缺少**接线证据**（" + _WIRE_REQ + "）：" + _WIRE_FIX}]


def _objective_gate_issues(tasks, objective_text):
    """@2 计划期统一入口：objective 覆盖 + 接线证据 + 正向 source 可读（按 kind/requirement/task_id 去重）。

    check_evidence_source_readable 与 objective 无关（同 check_canonical_wiring_evidence）：
    F4 使 canonical result.json 不带 objective ⇒ _obj_text 常为空，故该判据必须独立生效。
    """
    out = list(check_objective_coverage(tasks, objective_text))
    seen = {(i.get("kind"), i.get("requirement"), i.get("task_id")) for i in out}
    for i in (list(check_canonical_wiring_evidence(tasks))
              + list(check_evidence_source_readable(tasks))
              + list(check_evidence_objective_wallclock(tasks, objective_text))
              + list(check_cli_entry_consistency(tasks))
              + list(check_negative_evidence_structural(tasks))
              + list(check_removal_evidence_polarity(tasks))
              + list(check_nested_lifecycle_evidence(tasks))):
        i.setdefault("requirement", i.get("kind"))
        if (i.get("kind"), i.get("requirement"), i.get("task_id")) not in seen:
            out.append(i)
    return out


def _all_evidence(tasks):
    """计划中全部任务的 evidence 文本（用于 objective 覆盖判据）。"""
    out = []
    for t in (tasks or []):
        for e in (t.get("evidence") or []):
            out.append(e if isinstance(e, str) else json.dumps(e, ensure_ascii=False))
    return out

EVIDENCE_RUN_ROOT_NOT_EXTERNAL = "EVIDENCE_RUN_ROOT_NOT_EXTERNAL"
EVIDENCE_RUN_ROOT_NOT_LITERAL = "EVIDENCE_RUN_ROOT_NOT_LITERAL"

# 需要"展开"才能得到真实路径的写法。证据命令是由 `subprocess.run(..., shell=True)`
# （Windows 上即 cmd.exe）执行的 ⇒ cmd.exe **会**把 `%TEMP%` 展开成真实目录，产物落在
# 展开后的路径；而接受期判据 `canonical_effect_ok(run_root, run_id, ws_root)`
# （`review_gate.py`，冻结）是按**字面字符串** `os.path.join(ws_root, run_root)` 定位的
# ⇒ 含展开写法的 run_root **即使 CLI 完全正确也必然判 EVIDENCE_NO_CANONICAL_EFFECT**。
# 机械证明：test_phase4b_r7_satisfiability.py::test_env_var_run_root_can_never_satisfy_r7
_RUN_ROOT_EXPANDABLE = ("%", "$env:", "${", "~")


def _evidence_is_declared_negative(ev):
    """该条证据是否**显式声明**为负例（期望失败）。

    负例不要求产出 canonical 产物（`expect_exit: nonzero` ⇒ 判据只查退出码），
    因此"产物路径必须字面"这条约束只对**正向**证据成立（见 check_evidence_run_root）。
    """
    if isinstance(ev, dict):
        exp = str(ev.get("expect_exit") or ev.get("expect") or "").strip().lower()
        if exp in ("nonzero", "non-zero", "fail", "failure"):
            return True
    low = (ev if isinstance(ev, str) else json.dumps(ev, ensure_ascii=False)).lower()
    return any(m in low for m in _NEG_MARKERS)


def check_evidence_run_root(tasks):
    """计划期：**正向**证据命令中的 --run-root 必须是**字面**（literal）**外部绝对路径**。

    两条硬要求（都不放松接受期 R7，只把"永远不可能通过"的计划挡在计划期），
    且都只作用于**正向**证据 —— 因为这两条的存在理由只有一个：接受期
    `canonical_effect_ok(run_root, run_id, ws_root)` 按**字面字符串**定位本轮产物，
    而它只在证据期望 exit 0 时才被查询。**显式声明的负例**（`expect_exit: nonzero`）
    只判退出码、不定位产物，故 run_root 写法对判据无影响，不在此约束（否则会为一条
    无害的负例白烧一轮有界重规划）：
    1. 绝对路径、且不在 source 内（否则 canonical ProjectRunner 以
       RECURSIVE_MATERIALIZATION_REFUSED 拒绝）⇒ EVIDENCE_RUN_ROOT_NOT_EXTERNAL；
    2. 不含需要展开的环境变量/占位符（`%TEMP%`、`%USERPROFILE%`、`$env:TEMP`、`~`）
       ⇒ EVIDENCE_RUN_ROOT_NOT_LITERAL（展开后产物路径 ≠ 判据查询的字面路径）。
    两类都属可重规划修复类别（REPLAN_FIXABLE_KINDS）。
    """
    import re as _re
    issues = []
    for t in tasks or []:
        tid = t.get("task_id") or t.get("id") or "?"
        for ev in (t.get("evidence") or []):
            if _evidence_is_declared_negative(ev):
                continue
            text = ev if isinstance(ev, str) else json.dumps(ev, ensure_ascii=False)
            for m in _re.finditer(r"--run-root[=\s]+([^\s\"']+)", text):
                val = m.group(1)
                if any(k in val for k in _RUN_ROOT_EXPANDABLE):
                    issues.append({"kind": EVIDENCE_RUN_ROOT_NOT_LITERAL, "task_id": tid,
                                   "detail": ("证据命令的 --run-root=%s 含需要展开的环境变量/占位符："
                                              "证据由 cmd.exe（shell=True）执行时会被展开，而接受期判据"
                                              "按**字面字符串**定位 run_root ⇒ 该证据永远无法通过"
                                              "（必判 EVIDENCE_NO_CANONICAL_EFFECT）。请改写成**字面绝对"
                                              "路径**，例如 C:\\cobid-runs\\positive-1（CLI 会自行创建）；"
                                              "不要用 %%TEMP%%、$env:TEMP、~ 这类写法。" % val)})
                    continue
                is_abs = bool(_re.match(r"^[A-Za-z]:[\\/]|^/", val))
                if not is_abs:
                    issues.append({"kind": EVIDENCE_RUN_ROOT_NOT_EXTERNAL, "task_id": tid,
                                   "detail": ("证据命令的 --run-root=%s 不是项目之外的绝对路径；"
                                              "canonical ProjectRunner 会以 "
                                              "RECURSIVE_MATERIALIZATION_REFUSED 拒绝（run_root 在 source 内）。"
                                              "请改用字面绝对路径，例如 C:\\cobid-runs\\positive-1。" % val)})
    return issues

EVIDENCE_SOURCE_NOT_READABLE = "EVIDENCE_SOURCE_NOT_READABLE"

# 证据命令里 --source-project-path 的取值（支持 --flag v / --flag=v / "v" / 'v'）。
_SOURCE_PATH_RE = r"--source-project-path(?:=|\s+)(?:\"([^\"]+)\"|'([^']+)'|([^\s\"']+))"


def _evidence_text(ev):
    r"""证据项的**命令原文**（dict 证据取 command/evidence/text 字段，不做 JSON 转义）。

    为什么不能直接 `json.dumps(ev)`：它会把内层引号转义成 `\"`，而 `--objective`/`--source-project-path`
    的取值正则的兜底分支 `[^\s\"']+` 会把那个反斜杠当成取值的一部分 ——
    实测 `--objective "x"`（dict 形态）被解析成 `val='\'`，两个取值判据整体空转
    （EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED 与 EVIDENCE_SOURCE_NOT_READABLE 都会漏判）。
    """
    if isinstance(ev, dict):
        parts = [ev.get(k) for k in ("command", "evidence", "text")]
        txt = " ".join(p for p in parts if isinstance(p, str))
        return txt if txt else json.dumps(ev, ensure_ascii=False)
    return str(ev)


def _positive_evidence_source_values(tasks):
    """**正向**证据里 --source-project-path 的取值（显式负例豁免，理由同 check_evidence_run_root）。"""
    import re as _re
    out = []
    for t in (tasks or []):
        if not isinstance(t, dict):
            continue
        tid = t.get("task_id") or t.get("id") or "?"
        for ev in (t.get("evidence") or []):
            if _evidence_is_declared_negative(ev):
                continue
            text = _evidence_text(ev)
            if "--source-project-path" not in text:
                continue
            m = _re.search(_SOURCE_PATH_RE, text)
            if m:
                out.append((tid, m.group(1) or m.group(2) or m.group(3) or ""))
    return out


def check_evidence_source_readable(tasks):
    r"""计划期：**正向**证据的 --source-project-path 必须是**此刻就已存在且可读**的目录。

    存在理由（不是"更严格的偏好"，而是可满足性）：正向证据期望 exit 0，而任何诚实的 CLI 都会
    对"source 不存在"fail-closed —— 这正是同一条计划里那条 `expect_exit: nonzero` 负例所要求的
    （r157 的 REQ_MISSING_SOURCE_FAILCLOSED，r175 T1 的负例同形）。因此若正向证据指向一个不存在
    的目录，两条证据**互相矛盾、任何实现都无法同时满足**；分解器本身不会创建目录，故"计划里写一个
    将来才存在的 source"必然不可满足（r175 真实生命周期已机械复现：同一条错误输出、exit 3，一条判
    passed=false、另一条判 passed=true）。

    只作用于**正向**证据：显式声明的负例正是要一个不存在的目录（`.`, `%TEMP%\<name>` 均可用）。
    `.`（隔离 workspace 自身）恒定通过 —— 接受期证据以 cwd=workspace 执行。
    含 `%TEMP%` 等展开写法者，展开后不存在即报 EVIDENCE_SOURCE_NOT_READABLE（可重规划修复）。
    """
    issues = []
    for tid, val in _positive_evidence_source_values(tasks):
        if val in (".", "./", ".\\"):
            continue
        resolved = os.path.expanduser(os.path.expandvars(val))
        if os.path.isdir(resolved):
            continue
        issues.append({"kind": EVIDENCE_SOURCE_NOT_READABLE, "task_id": tid,
                       "detail": ("正向证据的 --source-project-path=%s 展开后（%s）不是已存在的目录；"
                                  "分解器不会创建目录，而同一条计划里的负例要求『source 不存在 ⇒ "
                                  "非零退出』⇒ 该正向证据不可满足。请改用隔离 workspace 自身"
                                  "（`--source-project-path .`）或另一个**已存在**的绝对目录。"
                                  "（`%%TEMP%%\\<name>` 只允许出现在负例里。）" % (val, resolved))})
    return issues


EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED = "EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED"
_MIN_OBJECTIVE_OVERLAP_CHARS = 12

# 「让嵌套运行把外层那件事再做一遍」的词族：出现在四 flag 证据的 --objective 里即判失败。
# 注意**故意不含** cli / 组合根 / 接线 / 测试 这类"提到交付物"的中性词：合法的 delegation probe
# 可以、也常常需要提到它们（HUMAN 裁决：probe objective 语义上可以是"验证CLI调用canonical链路"）。
_DELIVERY_SCOPE_WORDS = ("实现", "交付", "完成", "重构", "新增", "增加", "注册",
                         "console script", "console-script", "console_script",
                         "run_autonomous_project", "pyproject", "entry point", "入口",
                         "pytest", "自动化测试", "回归")

# 证据命令里 --objective 的取值（支持 --objective v / --objective=v / "v" / 'v'）。
_OBJECTIVE_VALUE_RE = r"--objective(?:=|\s+)(?:\"([^\"]+)\"|'([^']+)'|([^\s\"']+))"


def _evidence_objective_values(tasks):
    """四 flag 证据里 --objective 的取值（跳过显式负例：负例在 source 不存在时立刻非零退出）。"""
    import re as _re
    out = []
    for t in (tasks or []):
        if not isinstance(t, dict):
            continue
        tid = t.get("task_id") or t.get("id") or "?"
        for ev in (t.get("evidence") or []):
            if _evidence_is_declared_negative(ev):
                continue
            text = _evidence_text(ev)
            if ("--run-root" not in text) or ("--objective" not in text):
                continue
            m = _re.search(_OBJECTIVE_VALUE_RE, text)
            if m:
                out.append((tid, (m.group(1) or m.group(2) or m.group(3) or "").strip()))
    return out


def _norm_goal_text(s):
    return "".join(ch for ch in str(s or "") if not ch.isspace()).lower()


def _lcs_len(a, b):
    """朴素 DP 求最长公共子串长度；两个目标串各几十字，代价可忽略，且不依赖正则。"""
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    best = 0
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        ai = a[i - 1]
        for j in range(1, len(b) + 1):
            if ai == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best


def check_evidence_objective_wallclock(tasks, objective_text=""):
    """计划期：四 flag 证据的 --objective 必须与冻结的 300s 证据墙钟**相容**（"接线冒烟"）。

    存在理由（F13，r175 真实生命周期机械复现）：四 flag 正向证据会**同步**跑完一次真实
    run_autonomous_project(...)，而冻结的预验收墙钟是 300s（review_gate.py:188-189）。
    实测：--objective 写成完整交付目标时，嵌套 VDC 到 +215s 仍停在 evidence 步，三次调用全部被
    300s 砍断（worker run_command exit=1 timed_out=True）⇒ 证据必然判失败；换成「接线冒烟」小目标
    （一个 README 占位文件）后同一路径总耗时 128.7s（VDC 段 50s）⇒ 可满足。
    因此 objective 的**体量/范围**是嵌套运行可满足性的主导变量。

    判据（两条命中任一即失败，均可重规划修复）：
      (a) --objective 里出现**交付 / 完成**类词族（_DELIVERY_SCOPE_WORDS：实现 / 交付 / 完成 /
          重构 / 新增 / 注册 / console script / run_autonomous_project / pyproject / 入口 /
          pytest / 自动化测试 等）—— 引擎按 objective 分解，出现这些词即意味着"让嵌套运行把外层
          那件事再做一遍"；反过来，只说"创建一个占位文件 / 验证委派链路"这类小而自洽的探针不受影响；
      (b) --objective 与**项目目标**（objective_text；计划期常常为空）有 >= 12 字的归一化公共子串
          —— 抓住"把项目目标原文或改写抄进证据"的写法。**(b) 故意不与任务 objective 比对**：
          任务目标天然含 CLI / canonical 组合根等字样，比对会误伤合法的 delegation probe。

    局限（明示，避免过度自信）：计划期常常拿不到项目目标原文（F4 使 canonical result.json 不带
    objective ⇒ objective_text 常为空），改写成完全同义、无词族、无公共子串的长句仍不可判定。
    真正的兜底是基础提示词里的【R7 delegation probe 的 objective 硬契约】+ 重规划范例。
    显式声明的负例豁免：负例在 source 不存在时立刻非零退出，不会起嵌套生命周期。
    """
    issues = []
    # (b) 只比对**项目目标**（计划期常常拿不到 ⇒ objective_text 为空时该条自动失效）。
    # 见 docstring：不与任务 objective 做文本重叠，否则会误伤合法的 delegation probe。
    g0 = _norm_goal_text(objective_text)
    goals = [("<project-objective>", g0)] if len(g0) >= _MIN_OBJECTIVE_OVERLAP_CHARS else []
    for tid, val in _evidence_objective_values(tasks):
        low = str(val).lower()
        hit_word = None
        for _w in _DELIVERY_SCOPE_WORDS:
            if _w in low:
                hit_word = _w
                break
        hit_goal = None
        v = _norm_goal_text(val)
        if len(v) >= _MIN_OBJECTIVE_OVERLAP_CHARS:
            for gtid, g in goals:
                if _lcs_len(v, g) >= _MIN_OBJECTIVE_OVERLAP_CHARS:
                    hit_goal = gtid
                    break
        if not (hit_word or hit_goal):
            continue
        if hit_word:
            why = ("提到交付物本体『" + str(hit_word) + "』")
        else:
            why = ("与 " + str(hit_goal) + " 的目标有 >= "
                   + str(_MIN_OBJECTIVE_OVERLAP_CHARS) + " 字公共子串")
        issues.append({"kind": EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED, "task_id": tid,
                       "detail": ("四 flag 证据的 --objective=%s %s ⇒ 该证据会同步跑完一次**完整交付**的 "
                                  "canonical 生命周期，在冻结的 300s 预验收墙钟内不可能返回"
                                  "（实测复用交付目标时 +215s 仍停在 VDC evidence 步、三次调用全被砍断）。"
                                  "请改成「接线冒烟」小目标，例如 "
                                  '--objective "创建一个 README.md 占位文件"。' % (str(val)[:80], why))})
    return issues


CLI_ENTRY_PATH_INCONSISTENT = "CLI_ENTRY_PATH_INCONSISTENT"

# 冻结闭包 _closure_final.py:56-61 只探测这 7 个入口，:75 只从 src/cli.py|src/cli|cli.py|cli
# 读交付源码 ⇒ 计划必须把 CLI 落在这里（否则 R1-5/R7源码/R8/R9/R10 全挂）。
_CLI_PROBE_PATHS = ("src/cli.py", "src/cli/__main__.py", "src/cli/main.py",
                    "cli.py", "cli/__main__.py", "src/cli", "cli")

# 证据命令里的 CLI 入口：`python -m <mod>` 或 `python <path>.py`
_CLI_M_RE = r"python[0-9.]*\s+(?:-u\s+)?-m\s+([A-Za-z_][\w.]*)"
_CLI_SCRIPT_RE = r"python[0-9.]*\s+(?:-u\s+)?([\w./\\-]+\.py)"


def _norm_path(p):
    return str(p or "").replace("\\", "/").strip().strip("/")


def _module_path_candidates(mod):
    """`src.cli` -> ['src/cli.py', 'src/cli', 'src/cli/__main__.py']；`cli` -> ['cli.py', 'cli', ...]。"""
    base = _norm_path(str(mod or "").replace(".", "/"))
    if not base:
        return []
    return [base + ".py", base, base + "/__main__.py"]


def _is_test_path(p):
    """路径里任一目录段以 test 开头 ⇒ 视为测试路径（`tests/test_cli.py` 不是 CLI 入口）。"""
    return any(seg.startswith("test") for seg in _norm_path(p).split("/") if seg)


def check_cli_entry_consistency(tasks):
    """计划期：交付 CLI 的任务必须声明**闭包可探测的入口路径**，且四 flag 证据入口必须与之一致。

    存在理由（F14，r176 真实生命周期机械复现）：计划把 CLI 交付物放在 `project_runner/cli.py`，
    而四 flag 证据命令写的是 `python -m src.cli` ⇒ 预验收逐字
    `CLI_HELP_MISSING_OBJECTIVE_FLAGS: help exit=1 | ModuleNotFoundError: No module named 'src'`，
    证据 exit=1，T1 BLOCKED；修复轮回灌了该失败但 `src/cli.py` 始终没被创建 ⇒ **计划级缺陷、
    产品侧无法自解**（worker 不能改证据命令）。另一面：冻结闭包审计
    （`_closure_final.py:56-61` 探测 7 个入口、`:75` 只从 `src/cli.py|src/cli|cli.py|cli`
    读交付源码）决定了 CLI 不能放在包内路径 —— 本判据只是把这两条**已经存在**的硬约束提前到计划期。

    判据（可重规划修复）：
      (a) 若任务声明了任何 `*cli.py`（或以 `cli` 结尾）的交付路径，它必须落在
          `_CLI_PROBE_PATHS` 之内（否则闭包看不见）；
      (b) 若任务带四 flag 证据且声明了闭包可见入口，证据里的 `-m <mod>` / `<path>.py`
          必须映射到同一个入口。
    """
    import re as _re
    issues = []
    for t in (tasks or []):
        if not isinstance(t, dict):
            continue
        tid = t.get("task_id") or t.get("id") or "?"
        declared = [_norm_path(x) for x in (list(t.get("deliverables") or [])
                                            + list(t.get("affected_resources") or []))]
        cli_declared = [p for p in declared if p in _CLI_PROBE_PATHS]
        declared_cli_like = [p for p in declared
                             if not _is_test_path(p)
                             and (p.endswith("cli.py") or p.endswith("/cli") or p == "cli")]
        entries = []
        for ev in (t.get("evidence") or []):
            if _evidence_is_declared_negative(ev):
                continue
            text = _evidence_text(ev)
            if ("--run-root" not in text) or ("--objective" not in text):
                continue
            m1 = _re.search(_CLI_M_RE, text)
            if m1:
                entries.append(("m", m1.group(1)))
            m2 = _re.search(_CLI_SCRIPT_RE, text)
            if m2:
                entries.append(("p", m2.group(1)))
        if not entries and not declared_cli_like:
            continue
        if declared_cli_like and not cli_declared:
            issues.append({"kind": CLI_ENTRY_PATH_INCONSISTENT, "task_id": tid,
                           "detail": ("任务声明的 CLI 交付路径 %s 不在冻结闭包探测的 7 个入口内"
                                      "（%s）⇒ R1-5（--help 含四参数）/R7（源码引用 canonical）/"
                                      "R8/R9（无第二 authority）/R10 都会挂。请把 CLI 入口改成 "
                                      "`src/cli.py`（首选）或 `cli.py`，并让四 flag 证据的入口一致。"
                                      % (json.dumps(declared_cli_like[:3], ensure_ascii=False),
                                         "/".join(_CLI_PROBE_PATHS)))})
            continue
        if entries and cli_declared:
            ok = False
            for kind, val in entries:
                cands = _module_path_candidates(val) if kind == "m" else [_norm_path(val)]
                if any(c in cli_declared for c in cands):
                    ok = True
                    break
            if not ok:
                issues.append({"kind": CLI_ENTRY_PATH_INCONSISTENT, "task_id": tid,
                               "detail": ("四 flag 证据里的 CLI 入口 %s 与任务声明的交付入口 %s 不一致："
                                          "证据会调用一个不存在的模块/文件（预验收必然 EVIDENCE_FAILED / "
                                          "CLI_HELP_MISSING_OBJECTIVE_FLAGS）。请让两者一致："
                                          "`python -m src.cli` ↔ `src/cli.py`。"
                                          % (json.dumps([v for _k, v in entries][:2], ensure_ascii=False),
                                             json.dumps(cli_declared[:3], ensure_ascii=False)))})
    return issues


EVIDENCE_NEGATIVE_NOT_STRUCTURAL = "EVIDENCE_NEGATIVE_NOT_STRUCTURAL"


def _negative_evidence_source_values(tasks):
    """**显式负例**里 --source-project-path 的取值（只在"四 flag 齐全"的形状上取值）。"""
    import re as _re
    out = []
    for t in (tasks or []):
        if not isinstance(t, dict):
            continue
        tid = t.get("task_id") or t.get("id") or "?"
        for ev in (t.get("evidence") or []):
            if not _evidence_is_declared_negative(ev):
                continue
            text = _evidence_text(ev)
            for flag in ("--objective", "--source-project-path", "--run-root", "--run-id"):
                if flag not in text:
                    break
            else:
                m = _re.search(_SOURCE_PATH_RE, text)
                if m:
                    out.append((tid, m.group(1) or m.group(2) or m.group(3) or ""))
    return out


def check_negative_evidence_structural(tasks):
    r"""计划期：四 flag **负例**必须**结构性**可失败 —— 唯一合法形状是 source 指向不存在的目录。

    存在理由（F16，r178 真实生命周期机械复现）：T1 的第 5 条证据是
    `python -m src.cli --objective "…" --source-project-path . --run-root C:\cobid-runs\negative-2
    --run-id r3` 且 `expect_exit: nonzero` —— 四 flag 齐全、source 是**已存在**的隔离 workspace，
    没有任何结构性失败点：一个诚实的 CLI 会真的把嵌套 canonical 生命周期跑完并 exit 0 ⇒ 该负例
    **永远不可能满足**，而且每轮把两个完整的 300s 预验收墙钟烧掉（实测 ev[0] 与 ev[4] 双双
    TimeoutExpired(300)，一轮 600s 全废）。

    负例只允许一种形状：`--source-project-path` 指向**不存在**的目录（对应目标里
    『source 不存在 ⇒ 非零退出』那一条）。缺 flag 的负例（如只给 --objective）本身就是结构性
    失败，不受本判据约束（这是刻意留出的合法空间）。
    """
    issues = []
    for tid, val in _negative_evidence_source_values(tasks):
        if val not in (".", "./", ".\\"):
            resolved = os.path.expanduser(os.path.expandvars(val))
            if not os.path.isdir(resolved):
                continue
            shown = "%s（展开后 %s）" % (val, resolved)
        else:
            shown = "%s（隔离 workspace 自身，必定存在）" % val
        issues.append({"kind": EVIDENCE_NEGATIVE_NOT_STRUCTURAL, "task_id": tid,
                       "detail": ("四 flag 负例（expect_exit=nonzero）的 --source-project-path=" + shown
                                  + " ⇒ 没有任何结构性失败点：一个诚实的 CLI 会真的跑完一整轮嵌套 "
                                    "canonical 生命周期并 exit 0，该负例永远不可能满足，还会再烧掉"
                                    "一个完整的 300s 预验收墙钟。请把负例改成 source 指向**不存在**的"
                                    "目录（例 `%TEMP%\\cobid_missing_src`）。")})
    return issues


EVIDENCE_POLARITY_UNSATISFIABLE = "EVIDENCE_POLARITY_UNSATISFIABLE"

# 任务目标里的"删除 / 禁止"语义词（只用于收窄判据的适用范围）
_REMOVAL_WORDS = ("剔除", "移除", "删除", "去掉", "不得出现", "禁止出现", "不再出现",
                  "must not contain", "remove ", "no longer contain")

# 查找类证据的逐字 token（findstr /c:"X"；rg|grep -e "X" / 'X'）
_FIND_TOKEN_RE = r"""(?:findstr|find|rg|grep)\b[^\n]*?(?:/c:"([^"]+)"|-e\s+"([^"]+)"|-e\s+'([^']+)')"""


def _evidence_expects_zero(ev):
    """证据是否声明（或默认）期望 exit 0（findstr 找不到即返回 1）。"""
    if isinstance(ev, dict):
        exp = str(ev.get("expect_exit") or "").strip().lower()
        return exp in ("", "zero", "0", "success", "ok")
    return True


def check_removal_evidence_polarity(tasks):
    r"""计划期：**删除 / 禁止**类任务的查找证据必须声明 `expect_exit: nonzero`。

    存在理由（F17，r180 真实生命周期机械复现）：T3 的目标是「改写 cli.py 以**剔除**
    Orchestrator / ReviewGate / terminal authority / TerminalAuthority 等逐字 token」，它的两条
    证据却是 `findstr /c:"Orchestrator" src\cli.py`（默认期望 exit 0 = 要求该 token **存在**）——
    与任务目标直接矛盾：token 在 ⇒ 目标未达成；token 不在 ⇒ findstr 返回 1 ⇒ 证据判失败。
    两条路都不可满足，worker 连烧 5 轮 repair 后 T3 BLOCKED（repair_attempt=5），整轮 lifecycle
    因此拿不到 PROJECT SUCCESS。同一条计划里本来就有一条正确表达（pytest 正例断言不含该 token）。

    刻意收窄（避免误伤）：只在同时满足三条时触发 ——
      (1) 任务 objective/acceptance 含删除/禁止语义词；
      (2) 证据是查找类命令，且被搜索的 token **本身出现在任务目标文本里**；
      (3) 该证据期望 exit 0（含默认）。
    因此"查找应当保留的 token"（如 T1 的 `findstr run_autonomous_project src\cli.py`）不受影响。
    """
    import re as _re
    issues = []
    for t in (tasks or []):
        if not isinstance(t, dict):
            continue
        tid = t.get("task_id") or t.get("id") or "?"
        goal = (" ".join([str(t.get("objective") or ""), str(t.get("acceptance") or "")])).lower()
        if not any(w in goal for w in _REMOVAL_WORDS):
            continue
        for ev in (t.get("evidence") or []):
            text = _evidence_text(ev)
            if not _re.search(r"\b(findstr|find|rg|grep)\b", text, _re.I):
                continue
            m = _re.search(_FIND_TOKEN_RE, text, _re.I)
            token = ""
            if m:
                token = (m.group(1) or m.group(2) or m.group(3) or "").strip()
            if not token or token.lower() not in goal:
                continue
            if not _evidence_expects_zero(ev):
                continue
            issues.append({"kind": EVIDENCE_POLARITY_UNSATISFIABLE, "task_id": tid,
                           "detail": ("任务目标是**剔除** `" + token + "`，但证据 " + text[:120]
                                      + " 默认期望 exit 0（= 该 token 必须存在）⇒ 与目标直接矛盾、"
                                        "任何实现都无法同时满足：token 在 ⇒ 目标未达成；token 不在 ⇒ "
                                        "查找返回 1 ⇒ 证据失败。请改成声明式负例"
                                        "（`expect_exit: nonzero`），或改用 pytest 正例断言文件不含该 token。")})
    return issues


EVIDENCE_NESTED_LIFECYCLE_FORBIDDEN = "EVIDENCE_NESTED_LIFECYCLE_FORBIDDEN"


def check_nested_lifecycle_evidence(tasks):
    r"""计划期：**正向计划证据不得包含四 flag 调用**（它会同步跑完整轮嵌套 canonical lifecycle）。

    存在理由（F18，r181 真实生命周期机械复现）：T1 的计划证据逐字为
    `python -m src.cli --objective <小探针> --source-project-path . --run-root C:\cobid-runs\positive-1
     --run-id r1`（expect_exit zero），预验收逐字 `TimeoutExpired(..., 300)`；同一路径实测 128.7s
    （极快窗口、steps=1）→ 5–10 分钟（普通窗口：嵌套 VDC 段 298s、项目阶段更久）。冻结预验收给每条
    证据的墙钟只有 300s ⇒ 四 flag 调用**结构性**装不进去。委派在计划/验收层用快证据证明
    （源码引用 canonical 符号 + --help），端到端四 flag 由 R7 自己的闭包探测（1200s）完成。

    显式声明的负例豁免：F16 已强制负例的 source 必须不存在 ⇒ CLI 会在起嵌套 lifecycle 之前
    fail-closed，负例是**快**的。
    """
    issues = []
    for t in (tasks or []):
        if not isinstance(t, dict):
            continue
        tid = t.get("task_id") or t.get("id") or "?"
        for ev in (t.get("evidence") or []):
            if _evidence_is_declared_negative(ev):
                continue
            text = _evidence_text(ev)
            if ("--run-root" not in text) or ("--objective" not in text):
                continue
            issues.append({"kind": EVIDENCE_NESTED_LIFECYCLE_FORBIDDEN, "task_id": tid,
                           "detail": ("计划证据 " + text[:130] + " 是四 flag CLI 调用 ⇒ 接受期会同步跑完"
                                      "一整轮嵌套 canonical lifecycle（实测 128.7s–10min），而冻结的"
                                      "预验收墙钟只有 300s ⇒ 普通窗口下必然 TimeoutExpired（r178/r181 已"
                                      "各复现一次）。请改成两条快证据：findstr 查找 canonical 组合根符号"
                                      "（exit 0）+ `python -m src.cli --help`（四参数、exit 0）；"
                                      "端到端四 flag 证明由 R7 自己的闭包探测（1200s）完成。")})
    return issues


EVIDENCE_NEGATIVE_NOT_DECLARED = "EVIDENCE_NEGATIVE_NOT_DECLARED"

_NEG_MARKERS = ("definitely_missing", "nonexistent", "not_exist", "notexist",
                "no_such", "missing_src", "不存在", "missing_path")


def check_negative_evidence_declared(tasks):
    """负例证据（期望失败）必须以对象形式声明 expect_exit=nonzero，否则计划期判不通过。

    理由：objective 明确要求"source 不存在时非零退出"；这类证据的**正确判定**是非零退出，
    写成普通字符串会被预验收按 exit 0 判为 EVIDENCE_FAILED（R84/R88 反复出现）。
    """
    issues = []
    for t in tasks or []:
        tid = t.get("task_id") or t.get("id") or "?"
        for ev in (t.get("evidence") or []):
            if isinstance(ev, dict):
                continue
            text = str(ev)
            low = text.lower()
            if any(m in low for m in _NEG_MARKERS):
                issues.append({"kind": EVIDENCE_NEGATIVE_NOT_DECLARED, "task_id": tid,
                               "detail": ("负例证据必须声明期望退出码：把 %s 改为对象形式"
                                          " {command: 同一命令, expect_exit: nonzero}"
                                          "（该命令的**正确结果**是非零退出 + 明确错误信息）"
                                          % text[:110])})
    return issues

EVIDENCE_OBJECTIVE_TOO_SHORT = "EVIDENCE_OBJECTIVE_TOO_SHORT"
_MIN_EVIDENCE_OBJECTIVE_CHARS = 12


def check_evidence_objective(tasks):
    """正向 CLI 证据的 objective 不得退化：否则 canonical 引擎合法产出 0 任务 ⇒ 无本次调用产物。

    （R110 实测：`--objective o` ⇒ 引擎分解出 0 个任务 ⇒ 无 lock/result ⇒ R7 证据不可成立。）
    纯字符串切分实现（不依赖正则转义），确定性。
    """
    issues = []
    for t in tasks or []:
        tid = t.get("task_id") or t.get("id") or "?"
        for ev in (t.get("evidence") or []):
            text = ev if isinstance(ev, str) else json.dumps(ev, ensure_ascii=False)
            if ("--run-root" not in text) or ("--objective" not in text):
                continue
            tail = text.split("--objective", 1)[1]
            val = tail.split("--", 1)[0].strip().strip('"').strip("'").strip()
            if len(val) < _MIN_EVIDENCE_OBJECTIVE_CHARS:
                issues.append({"kind": EVIDENCE_OBJECTIVE_TOO_SHORT, "task_id": tid,
                               "detail": ("正向 CLI 证据的 --objective=%r 过短（< %d 字）：canonical 引擎会"
                                          "合法产出 0 任务、因而没有本次调用自身的产物。请传入真实 objective。"
                                          % (val, _MIN_EVIDENCE_OBJECTIVE_CHARS))})
    return issues

EVIDENCE_OBJECTIVE_FLAGS_NOT_EXERCISED = "EVIDENCE_OBJECTIVE_FLAGS_NOT_EXERCISED"

_OBJECTIVE_FLAGS = ("--objective", "--source-project-path", "--run-root", "--run-id")


def check_evidence_objective_flags(tasks):
    """至少一条证据命令必须**同时**以四个精确 flag 调用交付 CLI（制品层一致性的计划期前提）。"""
    issues = []
    for t in tasks or []:
        tid = t.get("task_id") or t.get("id") or "?"
        evs = [ev if isinstance(ev, str) else json.dumps(ev, ensure_ascii=False)
               for ev in (t.get("evidence") or [])]
        if not any("--run-root" in e for e in evs):
            continue                        # 非 CLI 正向证据任务，不适用
        if not any(all(f in e for f in _OBJECTIVE_FLAGS) for e in evs):
            missing_examples = [
                [f for f in _OBJECTIVE_FLAGS if f not in e] for e in evs if "--run-root" in e]
            issues.append({"kind": EVIDENCE_OBJECTIVE_FLAGS_NOT_EXERCISED, "task_id": tid,
                           "detail": ("必须有一条证据命令**同时**使用四个精确 flag："
                                      + " ".join(_OBJECTIVE_FLAGS)
                                      + "（缺失情况：%s）。否则交付 CLI 可能改名换参而仍被判通过。"
                                      % json.dumps(missing_examples[:2], ensure_ascii=False))})
    return issues
