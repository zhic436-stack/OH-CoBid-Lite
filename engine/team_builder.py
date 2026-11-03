"""Team Builder：模型是人才，Agent 是岗位，Team Builder 是项目经理。

三条从第一天就要守住的规则：
  1. 一次任务绝不让全部模型开会 —— 按 Level 1/2/3 分档。
  2. Critic 必须来自与 Planner【不同 family】，且 Critic 之间两两不同族。
  3. 同一轮 Critic 互相看不见对方的意见（由 vdc_lite.critique_round 保证，有单测钉住）。

另把「能跑」与「异构程度」分开：
  可调用性（availability） != 能力资格（role_eligibility） != 异构是否达标（heterogeneity_degraded）。
  人才不够就承认人才不够，不制造假的多模型团队。
"""

import registry

LEVEL_RULES = {
    1: {"critics": 1, "min_critic_families": 1, "low_cost_ok": True,
        "label": "Level 1（便宜）：Planner x1 + Critic x1，要求 Critic.family != Planner.family"},
    2: {"critics": 3, "min_critic_families": 2, "low_cost_ok": False,
        "label": "Level 2（普通复杂）：Planner x1 + 3 个 Critic，目标 >= 2 个 Critic family"},
    3: {"critics": 4, "min_critic_families": 3, "low_cost_ok": False,
        "label": "Level 3（困难/高风险）：Planner x1 + 4 个 Critic，目标 >= 3 个 Critic family"},
}

RISK_WORDS = ["生产", "上线", "部署", "删除", "迁移", "安全", "密钥", "回滚",
              "不可逆", "支付", "删库", "凭证"]

TYPE_WORDS = {
    "code": ["代码", "函数", "实现", "bug", "测试", "接口", "重构", "报错", "脚本"],
    "math": ["计算", "证明", "推导", "数值", "公式", "求解"],
    "fact": ["事实", "查证", "来源", "是否属实", "有没有"],
    "architecture": ["架构", "设计", "选型", "方案", "权衡", "取舍"],
}


def intake(task, forced_level=None, has_machine_evidence=False):
    """任务入口：类型 / 风险 / 预算档。纯规则判断，零模型调用。"""
    text = task or ""
    reasons = []

    task_type = "general"
    best = 0
    for t, words in TYPE_WORDS.items():
        n = sum(1 for w in words if w in text)
        if n > best:
            best = n
            task_type = t
    if best:
        reasons.append("命中 " + task_type + " 类型关键词 " + str(best) + " 个")

    risk_hits = [w for w in RISK_WORDS if w in text]
    high_risk = len(risk_hits) > 0
    if high_risk:
        reasons.append("命中高风险词：" + ",".join(risk_hits))

    if forced_level:
        level = int(forced_level)
        reasons.append("档位被显式指定")
    elif high_risk or len(text) > 1200:
        level = 3
    elif task_type in ("code", "math", "fact") or has_machine_evidence:
        level = 1
    else:
        level = 2

    if level < 2 and task_type == "architecture":
        level = 2
        reasons.append("架构类任务不降到最低档")

    return {"task_type": task_type, "risk": "high" if high_risk else "normal",
            "level": level, "level_label": LEVEL_RULES[level]["label"],
            "has_machine_evidence": bool(has_machine_evidence), "reasons": reasons}


def _mid(m):
    return m.get("model_id") or m.get("agent_id")


def build(doc, task, forced_level=None, has_machine_evidence=False, planner_id=None):
    info = intake(task, forced_level=forced_level, has_machine_evidence=has_machine_evidence)
    level = info["level"]
    rule = LEVEL_RULES[level]
    need = rule["critics"]
    notes = []

    planners = registry.eligible(doc, "planner", level)
    if not planners:
        return {"ok": False, "intake": info,
                "reason": "没有通过 planner 角色资格且 AVAILABLE 的模型"}

    planner = None
    if planner_id:
        planner = next((m for m in planners if _mid(m) == planner_id), None)
    if planner is None:
        pref = list(doc.get("planner_preference") or [])

        def _rank(m):
            mid = _mid(m)
            return (pref.index(mid) if mid in pref else len(pref),
                    -int(m.get("cost_tier", 2)), mid)

        planner = sorted(planners, key=_rank)[0]

    pfamily = planner.get("family", "?")
    by_family = {}
    for m in registry.eligible(doc, "critic", level):
        if _mid(m) == _mid(planner):
            continue
        fam = m.get("family", "?")
        if fam == pfamily:
            continue
        by_family.setdefault(fam, []).append(m)

    if not by_family:
        return {"ok": False, "intake": info, "planner": _mid(planner),
                "reason": ("除 Planner 的 " + pfamily
                           + " 之外没有其它通过资格且 AVAILABLE 的 Critic family"
                           + " → 拒绝假装有异构"),
                "available_families": registry.families_available(doc)}

    # 部署级 critic 族偏好（doc.critic_preference）；缺省时与历史行为完全一致。
    cpref = list(doc.get("critic_preference") or [])

    def _frank(f):
        head = by_family[f][0]
        idxs = []
        for m in by_family[f]:
            mid = m.get("model_id") or m.get("agent_id")
            if mid in cpref:
                idxs.append(cpref.index(mid))
        return (min(idxs) if idxs else len(cpref),
                -int(head.get("cost_tier", 2)), f)

    families = sorted(by_family.keys(), key=_frank)
    chosen = families[:need]
    if len(chosen) < need:
        notes.append("Critic 目标 " + str(need) + " 个，可用 family 只有 "
                     + str(len(families)) + " 个 → 降级组队")

    hetero_degraded = len(chosen) < rule["min_critic_families"]
    if hetero_degraded:
        notes.append("异构不足：拿到 " + str(len(chosen)) + " 个 Critic family，目标 >= "
                     + str(rule["min_critic_families"]) + " → 标记 heterogeneity_degraded")

    critics = [by_family[f][0] for f in chosen]
    used = set([_mid(planner)] + [_mid(c) for c in critics])
    cfams = set(chosen)

    vpool = registry.eligible(doc, "verifier", level)
    verifiers = [m for m in vpool if m.get("family") not in cfams and _mid(m) not in used]
    if not verifiers:
        verifiers = [m for m in vpool if _mid(m) not in used]
        if verifiers:
            notes.append("没有未参与本轮 Critic 的 family 可当 Verifier，退化为同族 → 独立性 weak")
    if not verifiers:
        notes.append("无合格 Verifier，异议只会落到 UNRESOLVED")

    return {
        "ok": True,
        "intake": info,
        "level": level,
        "planner": _mid(planner),
        "critics": [_mid(c) for c in critics],
        "critic_families": sorted(chosen),
        "verifiers": [_mid(v) for v in verifiers],
        "degraded": bool(notes),
        "heterogeneity_degraded": hetero_degraded,
        "notes": notes,
        "max_calls_estimate": len(critics) + len(verifiers[:2]) + 3,
    }
