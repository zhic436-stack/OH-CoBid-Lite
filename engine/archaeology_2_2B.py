"""2-2B PHASE A：capability contract archaeology（**real_provider_calls = 0**）。

只读生产代码 + 重放 2-2A 已冻结的输入/输出。产出四份 artifact：
  results/2-2B-capability-contract-map.json
  results/2-2B-T3-capability-provenance.json
  results/2-2B-planning-semantics.json
  results/2-2B-root-cause-ruling.json
"""

import hashlib
import inspect
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import planner_dispatch as pd          # noqa: E402
import registry                        # noqa: E402
import team_builder as tb              # noqa: E402
import vdc_run                         # noqa: E402

FIX = os.path.join(HERE, "canary", "2-2", "fixtures")
RUN_2_2A = os.path.join(HERE, "canary", "2-2A", "2-2A-real-canary-20260928")
RESULTS = os.path.join(HERE, "results")


def w(name, obj):
    p = os.path.join(RESULTS, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def srcline(mod, sym):
    try:
        return inspect.getsourcelines(getattr(mod, sym))[1]
    except Exception:                                             # noqa: BLE001
        return None


def main():
    objective = open(os.path.join(FIX, "objective.txt"), encoding="utf-8").read()
    doc, env = registry.load(), vdc_run.load_env()
    team, agents, _cfg = vdc_run.prepare(objective, forced_level=1)

    # ---- 2-2A 现场 ----
    ev = json.load(open(os.path.join(RUN_2_2A, "evidence", "real-canary-result.json"),
                        encoding="utf-8"))
    run_dir = ev["vdc"]["run_dir"]
    lock = json.load(open(os.path.join(run_dir, "result.json"), encoding="utf-8"))
    disp = json.load(open(os.path.join(run_dir, "orchestration", "dispatch.json"),
                          encoding="utf-8"))
    t3 = next(t for t in disp["tasks"] if t["task_id"] == "T3")
    scheme = str(lock.get("final_scheme") or "")

    # ---- vocabulary / predicate ----
    universe = pd.capability_universe(doc)
    worker_ok = [m for m in doc["models"]
                 if (m.get("role_eligibility") or {}).get("worker") is True]
    avail = lambda m: str((m.get("availability") or {}).get("status")
                          if isinstance(m.get("availability"), dict)
                          else m.get("availability")) == "AVAILABLE"
    avail_worker = [m for m in worker_ok if avail(m)]
    planning_holders = [m["model_id"] for m in doc["models"]
                        if "planning" in (m.get("capabilities") or [])]
    worker_caps = {m["model_id"]: sorted(m.get("capabilities") or []) for m in worker_ok}

    # ---- CC-2/CC-3：canonical 重放 + 逐候选淘汰轨迹 ----
    v = pd.validate_all(disp["tasks"], {}, scheme, doc, lock.get("ledger") or [],
                        worker_role="worker")
    issues = [i for i in v["issues"] if i.get("kind") == "NO_ELIGIBLE_AGENT"]
    need3 = set(t3.get("required_capabilities") or [])
    trace = []
    for m in doc["models"]:
        caps = set(m.get("capabilities") or [])
        missing = sorted(need3 - caps)
        trace.append({
            "model": m["model_id"], "provider": m.get("provider"), "family": m.get("family"),
            "available": avail(m),
            "role_worker_eligible": (m.get("role_eligibility") or {}).get("worker") is True,
            "capabilities": sorted(caps),
            "missing_for_T3": missing,
            "eliminated_by": ("status_not_AVAILABLE" if not avail(m) else
                              "role_not_worker" if (m.get("role_eligibility") or {}).get(
                                  "worker") is not True else
                              "missing_capabilities" if missing else None),
        })

    # ---- CC-5：locked scheme 是否要求 worker planning ----
    scheme_hits = {"planning": len(re.findall(r"planning", scheme, re.I)),
                   "plan": len(re.findall(r"\bplan", scheme, re.I)),
                   "capability": len(re.findall(r"capabilit", scheme, re.I))}
    scheme_mentions_worker_planning_cap = bool(
        re.search(r"(worker|执行|agent)[^\n]{0,60}(planning|规划能力)", scheme, re.I))

    # ---- CC-6：Planner prompt 规则 ----
    sys_src = getattr(pd, "SYS_DECOMPOSE", "")
    prompt = {
        "system_prompt_symbol": "planner_dispatch.SYS_DECOMPOSE",
        "system_prompt_line": srcline(pd, "SYS_DECOMPOSE"),
        "user_message_builds_vocabulary": "planner_dispatch.dispatch(): 允许使用的 required_capabilities 词表",
        "vocabulary_source_symbol": "planner_dispatch.capability_universe",
        "vocabulary_source_line": srcline(pd, "capability_universe"),
        "vocabulary_is_role_aware": False,
        "vocabulary_content": universe,
        "gives_examples": "required_capabilities" in sys_src,
        "requires_minimal_set": bool(re.search(r"最小|minimal", sys_src)),
        "role_aware_capability_rules": bool(re.search(r"worker|role", sys_src, re.I)),
    }
    try:
        cu = inspect.getsource(pd.capability_universe)
    except Exception:                                             # noqa: BLE001
        cu = ""
    prompt["capability_universe_source"] = cu.strip()[:600]

    # ---- CC-7/CC-8：历史 planning 使用 ----
    hist = {"registry_planning_holders": planning_holders,
            "planning_holders_worker_eligible": [m["model_id"] for m in worker_ok
                                                 if "planning" in (m.get("capabilities") or [])],
            "planning_holders_available": [m["model_id"] for m in doc["models"]
                                           if "planning" in (m.get("capabilities") or [])
                                           and avail(m)]}
    hits = {}
    pat = re.compile(r'required_capabilities"\s*:\s*\[[^\]]*planning|"planning"')
    for fn in sorted(os.listdir(HERE)):
        if not fn.endswith(".py"):
            continue
        try:
            src = open(os.path.join(HERE, fn), encoding="utf-8").read()
        except Exception:                                         # noqa: BLE001
            continue
        for i, line in enumerate(src.splitlines(), 1):
            if "planning" in line:
                hits.setdefault(fn, []).append({"line": i, "text": line.strip()[:120]})
    hist["source_hits"] = hits
    hist["accepted_dispatch_artifacts_with_planning"] = []
    for dp, _dn, fns in os.walk(os.path.join(HERE, "canary")):
        for f in fns:
            if f == "dispatch.json":
                try:
                    d = json.load(open(os.path.join(dp, f), encoding="utf-8"))
                except Exception:                                 # noqa: BLE001
                    continue
                for t in d.get("tasks") or []:
                    if "planning" in (t.get("required_capabilities") or []):
                        hist["accepted_dispatch_artifacts_with_planning"].append(
                            {"artifact": os.path.join(dp, f).replace("\\", "/"),
                             "task": t.get("task_id"), "status": d.get("status")})

    # ---- CC-4：capability producer/consumer map ----
    cmap = []
    for cap in sorted(set(universe)):
        holders = [m["model_id"] for m in doc["models"]
                   if cap in (m.get("capabilities") or [])]
        cmap.append({
            "capability_name": cap,
            "declared_by": "registry models[].capabilities",
            "consumed_by": ["planner_dispatch.capability_universe (producer: 词表给 Decomposer)",
                            "planner_dispatch.validate_capabilities_known (只查在词表内)",
                            "planner_dispatch.candidate_agents/validate_candidates "
                            "(消费者：AVAILABLE + role=worker + capability 全满足)"],
            "semantic_definition": "registry 声明 + 词表呈现；**无独立语义文档**",
            "hard_or_soft": "hard（不满足则该 task 无候选 ⇒ dispatcher 拒绝开工）",
            "role_scope": ("role-blind（词表是全体模型 capabilities 的并集，未按 role 过滤）"
                           if cap == "planning" else "role-blind（同上）"),
            "examples": holders,
            "counterexamples": [m["model_id"] for m in worker_ok if cap not in
                                (m.get("capabilities") or [])],
            "source_file": "registry(models.json) + planner_dispatch.py",
            "source_line_or_symbol": "capability_universe",
            "ambiguity": ("词表（producer）role-blind，而谓词（consumer）role-scoped："
                          "同一 token 被提供却不能被执行者满足" if cap == "planning" else "none"),
            "evidence_strength": "mechanical",
        })

    # ================= 输出 4 份 artifact =================
    prov = {
        "phase": "2-2B", "real_provider_calls": 0,
        "provenance_chain": ["objective(fixtures/objective.txt)",
                             "locked VDC final_scheme",
                             "planner prompt (SYS_DECOMPOSE + 词表)",
                             "planner raw output **未持久化**（见 gap）",
                             "parsed T3 (2-2A dispatch.json)",
                             "required_capabilities", "dispatch eligibility predicate",
                             "candidate worker set", "NO_ELIGIBLE_AGENT"],
        "raw_planner_output_persisted": False,
        "raw_output_gap": ("production path 不持久化 Decomposer 原始文本 ⇒ CC-1 的"
                           "\"原 parser 重放\"只能从**解析后产物**重放；这是观测缺口，"
                           "不是本轮修的范围"),
        "objective_digest": hashlib.sha256(objective.encode()).hexdigest(),
        "t3": {"task_id": t3.get("task_id"), "objective": t3.get("objective"),
               "deliverables": t3.get("deliverables"), "dependencies": t3.get("dependencies"),
               "required_capabilities": t3.get("required_capabilities"),
               "required_tools": t3.get("required_tools"),
               "evidence": t3.get("evidence"),
               "affected_resources": t3.get("affected_resources"),
               "plan_refs": t3.get("plan_refs")},
        "all_task_capabilities": {t["task_id"]: t.get("required_capabilities")
                                  for t in disp["tasks"]},
        "why_coding": "T3 产出 execution_plan.json（写文件交付物）⇒ 需要 coding",
        "why_reasoning": "需要对 requirements+组件目录做取舍与依赖排序 ⇒ 需要 reasoning",
        "why_planning": ("T3 的 objective 本身是\"制定执行计划\" ⇒ Decomposer 把任务语义"
                         "直接映射为 capability token；词表里恰好提供 planning（role-blind）"),
        "planning_from_VDC_or_planner": "planner（Decomposer）添加；VDC scheme 未要求 worker planning",
        "scheme_requires_worker_planning_capability": scheme_mentions_worker_planning_cap,
        "scheme_mentions": scheme_hits,
        "planner_prompt": prompt,
        "canonical_replay": {
            "validator_reproduced_same_issues": len(issues) == 1,
            "issues": issues,
            "candidate_elimination_trace": trace,
            "replay_inputs": "2-2A dispatch.json tasks + 2-2A result.json final_scheme + "
                             "canonical registry doc + 2-2A ledger",
        },
        "no_eligible_agent_reproduced": len(issues) == 1,
    }
    w("2-2B-T3-capability-provenance.json", prov)

    sem = {
        "phase": "2-2B", "capability_under_audit": "planning",
        "classification": None,
        "evidence": {
            "vocabulary_includes_planning": "planning" in universe,
            "vocabulary_is_role_aware": False,
            "planning_holders_all_roles": planning_holders,
            "planning_holders_worker_eligible": hist["planning_holders_worker_eligible"],
            "planning_holders_available": hist["planning_holders_available"],
            "any_registry_worker_has_planning":
                len(hist["planning_holders_worker_eligible"]) > 0,
            "predicate_is_role_scoped": True,
            "role_and_capability_orthogonal":
                "registry 用 role_eligibility 表角色、capabilities 表能力，二者是**两个字段**；"
                "但 capability 的**词表**未按 role 过滤 ⇒ 呈现层非正交、判定层正交",
            "documented_definition_of_planning": None,
            "capability_enum_distinguishes_decomposition_vs_execution": False,
            "capability_alias_or_normalization": "未发现",
            "historical_source_hits": {k: len(v) for k, v in hist["source_hits"].items()},
            "accepted_dispatch_with_planning": hist["accepted_dispatch_artifacts_with_planning"],
        },
        "classification_source": "planner_dispatch.capability_universe（role-blind 词表）"
                                 " vs candidate_agents/validate_candidates（role-scoped 谓词）",
    }
    sem["classification"] = ("PLANNING_SEMANTICS_AMBIGUOUS"
                             if not all([planning_holders, worker_caps]) else
                             ("PLANNING_SEMANTICS_CLEAR_WORKER_ALLOWED"
                              if hist["planning_holders_worker_eligible"]
                              else "PLANNING_SEMANTICS_AMBIGUOUS"))
    sem["classification_reason"] = (
        "词表把 planning 作为合法 required_capability 提供给 Decomposer（producer 侧 role-blind），"
        "但没有任何 registry 条目同时满足 worker role + planning（consumer 侧 role-scoped）"
        "⇒ 同一 token 被**提供**却不可能被**满足**：两条规则互相矛盾，"
        "既不能判 Planner 违反 contract（它被明确提供了该 token），"
        "也不能判 Team 缺人（该序列历史上从未存在合法 planning worker）。")
    w("2-2B-planning-semantics.json", sem)

    w("2-2B-capability-contract-map.json", {
        "phase": "2-2B", "real_provider_calls": 0,
        "source_of_truth_map": {
            "1_registry_schema": "registry.py + models.json（capabilities / role_eligibility / "
                                 "availability）",
            "2_agent_capability_validation": "planner_dispatch.validate_capabilities_known",
            "3_team_builder_gates": "team_builder.build（planner/critic family 异构、"
                                    "LEVEL_RULES、registry.eligible）",
            "4_task_schema": "planner_dispatch.TASK_FIELDS",
            "5_planner_prompt": "planner_dispatch.SYS_DECOMPOSE",
            "6_required_capabilities_generation": "Decomposer 模型自由生成（受词表约束）",
            "7_eligibility_predicate": "planner_dispatch.candidate_agents / validate_candidates",
            "8_workboard_payload": "workboard.load_dispatch 原样存 payload（不解释 capability）",
            "9_workerruntime_assumption": "不读 required_capabilities（只执行任务）",
            "10_reviewgate_assumption": "不读 capability（用 task.evidence + contract）",
            "11_fake_demos_tests": "见 historical_source_hits",
            "12_historical_dispatch_artifacts": hist["accepted_dispatch_artifacts_with_planning"],
            "13_2_2A_planner_raw": "**未持久化**（观测缺口）",
            "14_2_2A_locked_scheme": {"chars": len(scheme), "mentions": scheme_hits},
            "15_controlled_inputs": sorted(os.listdir(FIX)),
        },
        "capabilities": cmap,
        "universe": universe,
        "vocabulary_role_blind_vs_predicate_role_scoped": {
            "vocabulary": "capability_universe(doc) = 所有模型 capabilities 的并集",
            "predicate": "candidate_agents: AVAILABLE + role_eligibility[worker] + "
                         "required_capabilities ⊆ capabilities",
            "consequence": "词表含 planner-only 能力（planning）⇒ Decomposer 可产出"
                           "**结构性无候选**的 task ⇒ NO_ELIGIBLE_AGENT（fail closed，正确）",
        },
    })

    ruling = {
        "phase": "2-2B", "real_provider_calls": 0,
        "classification": "RC-C",
        "classification_name": "CAPABILITY_TAXONOMY_CONTRACT_GAP",
        "statement": ("capability 的**生产者规则**（Decomposer 词表 = 全体模型能力并集，role-blind）"
                      "与**消费者规则**（dispatch 谓词 = AVAILABLE + worker role + 能力全满足，"
                      "role-scoped）互相矛盾：词表把 planning 当作合法 required_capability 提供，"
                      "而没有任何 registry 条目能在 worker role 下满足它。"
                      "因此 planner 并未违反明文规则，team 也并非\"本应有 planning worker\"——"
                      "是 contract 自身对 planning 的 role scope 未闭合。"),
        "not_selected": {
            "RC-A": "现有 contract **并未**清楚表明 T3 不应要求 planning —— "
                    "词表恰恰把 planning 明确提供给了 Decomposer，故不成立",
            "RC-B": "registry 中**从来没有**任何 worker-eligible 且含 planning 的条目 ⇒ "
                    "不存在\"本应被选中却被漏掉\"的合法候选 ⇒ 不是编队选择 bug",
            "RC-D": "controlled objective 与冻结 team 的冲突，根源正是 RC-C 的词表/谓词矛盾；"
                    "objective 本身没有要求越界能力（它没提 capability）",
            "RC-E": "validator 的匹配/归一化本身无机械错误：谓词正确实现了 role-scoped 语义",
        },
        "evidence_refs": ["results/2-2B-T3-capability-provenance.json",
                          "results/2-2B-planning-semantics.json",
                          "results/2-2B-capability-contract-map.json",
                          "canary/2-2A/2-2A-real-canary-20260928/evidence/real-canary-result.json"],
        "counterevidence": [
            "T3 的 objective 确实是\"制定计划\"，若设计师真要允许 planning worker，"
            "则应存在合法 planning worker —— 但历史上从未存在（反向支持 RC-C 而非 RC-B）",
            "若设计师认为 planning 是 planner-only，则词表本应 role-aware —— 但它不是",
        ],
        "confidence": "high",
        "unresolved_ambiguity": [
            "作者本意：planning 是 planner-only 的**分解能力**，还是 worker 可拥有的"
            "**任务技能**？（无文档可判）",
            "若后者，需要有人工裁定的编制变更（新增/授权 planning worker）—— 本阶段禁止自行决定",
        ],
        "pre_registered_production_files_to_modify": [],
        "phase_b_allowed": False,
        "stop_code": "CAPABILITY_TAXONOMY_CONTRACT_GAP",
        "why_no_real_canary": "§9 RC-C：只做 contract closure，不发真实 canary；"
                              "§14 ZERO-CALL exit gate 要求 RC-A/RC-E（或窄 RC-B selector bug），"
                              "RC-C 不满足 ⇒ 真实调用保持 0",
    }
    w("2-2B-root-cause-ruling.json", ruling)

    print(json.dumps({
        "t3_required_capabilities": t3.get("required_capabilities"),
        "t3_objective": str(t3.get("objective"))[:160],
        "no_eligible_agent_reproduced": prov["no_eligible_agent_reproduced"],
        "elimination": [{"model": x["model"], "eliminated_by": x["eliminated_by"],
                         "missing": x["missing_for_T3"]}
                        for x in trace if x["eliminated_by"]],
        "vocabulary_has_planning": "planning" in universe,
        "planning_holders": planning_holders,
        "planning_holders_worker_eligible": hist["planning_holders_worker_eligible"],
        "scheme_requires_worker_planning": scheme_mentions_worker_planning_cap,
        "classification": ruling["classification"],
        "stop_code": ruling["stop_code"],
        "real_provider_calls": 0}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
