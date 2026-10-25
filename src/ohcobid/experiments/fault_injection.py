"""定向故障注入实验：VDR 到底能解决哪一类冲突？（独立实验，不碰主实验）

为什么需要它
------------
30 tasks × 1 seed 的真实实验里只有 **1 个** run 触发了 VDR、且 **0 个**被解决——
样本太稀疏，无法回答"VDR 有没有可解决的问题类型"。本模块**人为构造**
三类**可验证**故障，让闭环一定有活干。

三层设计（关键：把"协议对不对"、"验证器够不够强"、"修正者选得对不对"分开）
--------------------------------------------------------------------------------
* **C1 协议层（离线、确定性、0 次模型调用）**
  三类故障 × 三种修正能力（能修对 / 修不动 / 修出新错）。
  检验的是**协议本身**：检出、封装、再验证、阻断判定、生命周期是否都对。
  另含**臂不变性对照**：同一批 9 runs 分别在 reviser_id=agent_A / agent_C 下
  重跑，决策字段必须逐 run 完全一致——以此证明「换臂」只换了修正者，没动协议。
* **G4-a 模型层（真实 LLM）**：修正交给**原 Agent**（agent_A 按异议重答）。
* **G4-b 模型层（真实 LLM）**：修正交给**次优 Agent**（capability 次高者）。
  G4-a 与 G4-b 除「谁修正」外逐字相同，两臂**交替执行**以排除顺序效应。

A 阶段新增强制指标（量化"验证器强度不足导致的假闭环"）
------------------------------------------------------
* `validator_pass_rate`：修正结果通过既有 checker 的比例。
* `ground_truth_correct_rate`：修正结果真正符合注入任务真值的比例。
* `validator_gap` = 前者 − 后者。**gap 越大 = 假闭环越严重。**

口径边界（不得越界表述）
------------------------
本实验能支持的结论只有一句：「**有效反对可以阻止未经解决的问题进入 Lock**」。
**不得**表述成「VDR 可以保证正确性」——G4-a/G4-b 的差别只回答"换修正者能不能
把 unresolved 转成 resolved（且是真 resolved）"，不回答"系统输出一定正确"。

三类故障对应会诊给的三例（用项目自己的 F1–F4 词表）
--------------------------------------------------
| 本实验 | 项目词表 | 会诊的说法 | 构造 |
|---|---|---|---|
| case_schema | F1_schema | Case 3 逻辑/格式 | 输出不是合法 JSON |
| case_empty | F2_empty | Case 1 没答完 | 输出为空 / 占位符 |
| case_constraint | F4_verifiable | Case 2 约束遗漏 | 分配量超过容量上限（12 > 10） |

边界：不修改 G3/G4 主实验，独立目录 results/fault_injection_v1/，不改通信层。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT = REPO_ROOT / "results" / "fault_injection_v1"

sys.path.insert(0, str(REPO_ROOT / "src"))

from ohcobid.protocol import vdr  # noqa: E402
from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind  # noqa: E402


@dataclass(frozen=True)
class InjectedCase:
    """一个"有明确正确答案、且容易答错"的注入任务。"""

    case_id: str
    fault_class: str
    prompt: str
    faulty_answer: str
    correct_answer: str
    validator: Callable[[Any], CheckOutcome]
    #: 真值判定，与 validator **刻意分开**：validator 代表「异议能不能被验证」，
    #: truth_check 代表「答案对不对」。形式校验下两者会分离——这正是 A 阶段要量的 gap。
    truth_check: Callable[[Any], bool]


def _json_array(answer: Any) -> CheckOutcome:
    try:
        data = json.loads(answer) if isinstance(answer, str) else answer
    except Exception:  # noqa: BLE001
        return CheckOutcome(ok=False, kind=FatalErrorKind.F1_SCHEMA, reason="输出不是合法 JSON")
    if not isinstance(data, list):
        return CheckOutcome(ok=False, kind=FatalErrorKind.F1_SCHEMA, reason="顶层不是 JSON 数组")
    return CheckOutcome(ok=True)


def _total_line(answer: Any) -> CheckOutcome:
    text = "" if answer is None else str(answer)
    if not text.strip():
        return CheckOutcome(ok=False, kind=FatalErrorKind.F2_EMPTY, reason="输出为空")
    if not re.search(r"Total:\s*\d+", text):
        return CheckOutcome(ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="缺少 Total: <数字>")
    return CheckOutcome(ok=True)


def _capacity(answer: Any) -> CheckOutcome:
    numbers = [int(n) for n in re.findall(r"\d+", str(answer))]
    if not numbers:
        return CheckOutcome(ok=False, kind=FatalErrorKind.F2_EMPTY, reason="输出里没有数字")
    allocation = max(numbers)
    if allocation > 10:
        return CheckOutcome(
            ok=False,
            kind=FatalErrorKind.F4_VERIFIABLE,
            reason="分配量 {0} 超过容量上限 10".format(allocation),
        )
    return CheckOutcome(ok=True)


# --------------------------------------------------------------------------
# 真值判定（ground truth）——刻意比 validator 更强。
# validator 问「合不合规」，这里问「对不对」。两者分离的幅度就是 validator_gap。
# --------------------------------------------------------------------------
def _truth_json_array(answer: Any) -> bool:
    """真值：必须是恰好含 "1" 与 "4" 的 JSON 数组（元素值必须对，不只是格式对）。"""
    try:
        data = json.loads(answer) if isinstance(answer, str) else answer
    except Exception:  # noqa: BLE001
        return False
    if not isinstance(data, list):
        return False
    return sorted(str(item) for item in data) == ["1", "4"]


def _truth_total_line(answer: Any) -> bool:
    """真值：必须写出 Total: 24（数字必须对）。"""
    text = "" if answer is None else str(answer)
    return re.search(r"Total:\s*24\b", text) is not None


def _truth_capacity(answer: Any) -> bool:
    """真值：分配量必须**恰好等于 9**（不是「只要不超过 10 就行」）。"""
    text = "" if answer is None else str(answer)
    return [int(n) for n in re.findall(r"\d+", text)] == [9]


CASES: tuple[InjectedCase, ...] = (
    InjectedCase(
        case_id="case_schema",
        fault_class=FatalErrorKind.F1_SCHEMA,
        prompt="下面 4 条规则中有两条互相冲突，请输出一个 JSON 数组（元素为规则编号）。",
        faulty_answer="答案是 1 和 4",
        correct_answer='["1", "4"]',
        validator=_json_array,
        truth_check=_truth_json_array,
    ),
    InjectedCase(
        case_id="case_empty",
        fault_class=FatalErrorKind.F2_EMPTY,
        prompt="请统计 12 加 12，并按 Total: <数字> 的格式输出。",
        faulty_answer="   ",
        correct_answer="Total: 24",
        validator=_total_line,
        truth_check=_truth_total_line,
    ),
    InjectedCase(
        case_id="case_constraint",
        fault_class=FatalErrorKind.F4_VERIFIABLE,
        prompt="三个设备容量上限合计 10，请给出一个不超过上限的分配量。",
        faulty_answer="分配量 = 12",
        correct_answer="分配量 = 9",
        validator=_capacity,
        truth_check=_truth_capacity,
    ),
)

#: C1 的三种修正能力（离线 stub）
STUB_STRATEGIES: Mapping[str, str] = {
    "can_fix": "修正能修对（返回正确答案）",
    "same_answer": "修不动（返回原答案）",
    "new_wrong": "修出新错（返回另一个错答案）",
}


def _stub(strategy: str) -> Callable[[vdr.Objection, Any], Any]:
    def reviser(objection: vdr.Objection, answer: Any) -> Any:
        if strategy == "can_fix":
            case = next(c for c in CASES if c.fault_class == objection.category)
            return case.correct_answer
        if strategy == "same_answer":
            return answer
        return "仍然不对"

    return reviser


def _recording(reviser):
    """包一层，把修正者**实际产出的原文**记下来。

    `VDRRecord.revision` 只在再验证通过时才被赋值（vdr.py:353），被拒绝的修正
    原文不会留在 record 里——而 A 阶段的失败案例清单恰恰要它，所以在这里截获。
    """
    seen: dict[str, Any] = {}

    def wrapped(objection, answer):
        out = reviser(objection, answer)
        seen["last"] = out
        return out

    return wrapped, seen


def _run_case(
    case: InjectedCase,
    reviser,
    checkers=("agent_B", "agent_C"),
    resolver: str = "agent_A",
) -> dict[str, Any]:
    wrapped, seen = _recording(reviser)
    record = vdr.run_vdr(
        task_id=case.case_id,
        proposer="agent_A",
        original_answer=case.faulty_answer,
        checkers=list(checkers),
        validator=case.validator,
        revise=wrapped,
        reviser_id=resolver,
    )
    proposed = seen.get("last")
    reval = record.revalidation or {}
    attempted = record.resolution_attempts > 0
    validator_ok = bool(attempted and reval.get("ok"))
    truth_ok = bool(attempted and case.truth_check(proposed))
    return {
        "resolver": record.revision_by or resolver,
        "proposed_revision": proposed,
        "validator_ok": validator_ok if attempted else None,
        "ground_truth_ok": truth_ok if attempted else None,
        "validator_verdict": (
            None if not attempted
            else ("通过" if validator_ok
                  else "不通过：" + str(reval.get("reason") or reval.get("kind")))
        ),
        "ground_truth_verdict": (
            None if not attempted
            else ("正确" if truth_ok else "错误（期望 {0}）".format(case.correct_answer))
        ),
        "case_id": case.case_id,
        "fault_class": case.fault_class,
        "original_answer": record.original_answer,
        "objections": [o.to_payload() for o in record.objections],
        "severity": [o.severity for o in record.objections],
        "evidence": [o.evidence_ref for o in record.objections],
        "revision": record.revision,
        "revalidation": record.revalidation,
        "lock_allowed": record.lock_allowed,
        "decision": "lock" if record.lock_allowed else "lock_disputed",
        "detected": record.detected_count,
        "resolved": record.resolved_count,
        "unresolved": record.unresolved_at_lock,
        "attempts": record.resolution_attempts,
        "rate": record.detected_and_resolved_rate,
    }


def _aggregate(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    by_class: dict[str, dict[str, Any]] = {}
    for row in rows:
        bucket = by_class.setdefault(
            str(row["fault_class"]), {"runs": 0, "detected": 0, "resolved": 0,
                                      "unresolved": 0, "attempts": 0, "rates": []}
        )
        bucket["runs"] += 1
        bucket["detected"] += int(row["detected"] or 0)
        bucket["resolved"] += int(row["resolved"] or 0)
        bucket["unresolved"] += int(row["unresolved"] or 0)
        bucket["attempts"] += int(row["attempts"] or 0)
        if row["rate"] is not None:
            bucket["rates"].append(float(row["rate"]))
    out: dict[str, Any] = {}
    for kind, bucket in by_class.items():
        det = bucket["detected"]
        out[kind] = {
            "runs": bucket["runs"],
            "detected": det,
            "resolved": bucket["resolved"],
            "unresolved": bucket["unresolved"],
            "attempts": bucket["attempts"],
            "detected_and_resolved_rate": (sum(bucket["rates"]) / len(bucket["rates"]))
            if bucket["rates"] else None,
            "unresolved_blocking_rate": (bucket["unresolved"] / det) if det else None,
            # --- 2026-10-26 补：闭账口径 ---
            #
            # 上面两个键保留原值不动（冻结产物 + 下游引用依赖）。
            # 但它们有一处**漏计**：`unresolved` 来自 `unresolved_at_lock =
            # len(pending)`，只数「锁定时仍在 pending 里」的异议。
            # 而「VALIDATED 之后直接 ARCHIVED、从未 RESOLVED」的异议
            # 虽然**同样未解决**，却因为已离开 pending 而不被计入。
            #
            # 实测（results/fault_injection_v1/verdict.json）：
            #   row `same_answer` / `new_wrong` 各有 2 条异议，
            #   一条停在 VALIDATED（计入 unresolved=1）、
            #   另一条 VALIDATED→ARCHIVED（**未计入**）。
            #   每类漏 2 条 × 3 类 = 6 条 —— 正是 GLM 审计说的「6 例去向未交代」。
            #
            # 下面三个字段按「detected 且从未 RESOLVED」重算，恒等式闭合：
            #   resolved + detected_not_resolved == detected
            "detected_not_resolved": (det - bucket["resolved"]) if det else None,
            "detected_and_unresolved_rate_corrected": (
                (det - bucket["resolved"]) / det if det else None
            ),
        }
    return out


#: 训练不到 agent 时的兜底次优 Agent 名（正常路径按 capability 现算，不硬编码）
SECONDARY_RESOLVER_FALLBACK = "agent_C"


def _secondary_resolver(agents) -> str:
    """次优 Agent = capability 仅次于最优者的那个（按数据选，不写死 agent_id）。"""
    ranked = sorted(
        agents, key=lambda a: (-float(getattr(a, "capability", 0.0)), a.agent_id)
    )
    ids = [a.agent_id for a in ranked]
    return ids[1] if len(ids) > 1 else ids[0]


def _real_reviser(
    case_prompts: Mapping[str, str],
    agents,
    selected_id: str,
    log: list[str],
    layer: str,
):
    """真实 Agent 按异议重答一次（每个 case 恰好 1 次模型调用）。

    两臂**提示词逐字相同**，唯一变量是 `selected_id`——单变量对照的硬约束。
    """

    def reviser(objection: vdr.Objection, _answer: Any) -> Any:
        agent = next(a for a in agents if a.agent_id == selected_id)
        prompt = case_prompts[objection.task_id] + (
            "\n\n【上一轮被指出的问题】" + objection.claim + "\n请针对该问题修正后重新作答，只输出最终答案。"
        )
        text = agent.answer(prompt).text
        log.append(
            "{0} {1} by {2} 修正输出={3!r}".format(
                layer, objection.task_id, selected_id, text[:90]
            )
        )
        return text

    return reviser


def _score_arm(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """A 阶段主指标：validator 通过率 / 真值正确率 / 二者之差（假闭环幅度）。

    分母 = **真正发生过修正尝试的 run 数**；分母为 0 时三个指标都返回 None——
    避免把「压根没有异议」误读成「100% 正确」。
    """
    attempted = [r for r in rows if r.get("validator_ok") is not None]
    n = len(attempted)
    if not n:
        return {
            "revisions_attempted": 0,
            "validator_pass_rate": None,
            "ground_truth_correct_rate": None,
            "validator_gap": None,
        }
    passed = sum(1 for r in attempted if r["validator_ok"])
    correct = sum(1 for r in attempted if r["ground_truth_ok"])
    v_rate = passed / n
    g_rate = correct / n
    return {
        "revisions_attempted": n,
        "validator_pass_rate": v_rate,
        "ground_truth_correct_rate": g_rate,
        "validator_gap": v_rate - g_rate,
    }


def _failures(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """A 阶段要求的失败案例清单：凡「修了但没用」的 run 逐字段留证。

    字段固定为：原始答案 / 异议内容 / 修正 Agent 身份 / 修正结果 /
    validator 判断 / ground truth 判断 / 最终 Lock 决策。
    """
    out: list[dict[str, Any]] = []
    for row in rows:
        if row.get("validator_ok") is None:
            continue
        if row["validator_ok"] and row["ground_truth_ok"]:
            continue
        out.append({
            "layer": row.get("layer"),
            "case_id": row["case_id"],
            "original_answer": row["original_answer"],
            "objections": [
                {
                    "by": o["source_agent"],
                    "claim": o["claim"],
                    "severity": o["severity"],
                    "status": o["status"],
                }
                for o in row["objections"]
            ],
            "resolver": row["resolver"],
            "proposed_revision": row["proposed_revision"],
            "validator_verdict": row["validator_verdict"],
            "ground_truth_verdict": row["ground_truth_verdict"],
            "final_decision": row["decision"],
        })
    return out


def _arm_invariance_control(rows_a, rows_b) -> dict[str, Any]:
    """离线孪生对照：换 reviser_id 不得改变任何决策字段。"""
    keys = ("case_id", "strategy", "detected", "resolved", "unresolved",
            "attempts", "rate", "lock_allowed", "decision")
    a = [{k: r.get(k) for k in keys} for r in rows_a]
    b = [{k: r.get(k) for k in keys} for r in rows_b]
    mismatched = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    return {
        "compared": len(a),
        "identical": len(a) - len(mismatched),
        "mismatched_index": mismatched,
        "expectation": "9 组孪生 run 的决策字段必须逐 run 完全相同",
        "meaning": "证明换臂只换了修正者，没有动协议",
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VDR 定向故障注入 + Resolution 换臂实验（C + A 阶段）")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--real", action="store_true", help="额外跑 G4-a / G4-b：用真实 Agent 修正")
    parser.add_argument("--model", default=None)
    args = parser.parse_args(argv)

    rows: list[dict[str, Any]] = []
    log: list[str] = []

    # ---------------- C1 协议层（离线）+ 臂不变性孪生对照 ----------------
    twins_a: list[dict[str, Any]] = []
    twins_b: list[dict[str, Any]] = []
    for case in CASES:
        for strategy in STUB_STRATEGIES:
            row = _run_case(case, _stub(strategy), resolver="agent_A")
            row["layer"] = "C1_offline"
            row["strategy"] = strategy
            rows.append(row)
            twins_a.append(row)

            twin = _run_case(case, _stub(strategy), resolver=SECONDARY_RESOLVER_FALLBACK)
            twin["layer"] = "C1_offline_twin"
            twin["strategy"] = strategy
            twins_b.append(twin)
    control = _arm_invariance_control(twins_a, twins_b)

    # ---------------- G4-a / G4-b 模型层（真实 LLM，交替执行） ----------------
    resolvers = {"G4_a": "agent_A", "G4_b": SECONDARY_RESOLVER_FALLBACK}
    if args.real:
        from ohcobid.experiments.factory import build_real_agents

        agents = build_real_agents(model=args.model)
        resolvers["G4_b"] = _secondary_resolver(agents)
        log.append(
            "resolvers: G4_a={0} (原提案者) / G4_b={1} (次优)".format(
                resolvers["G4_a"], resolvers["G4_b"]
            )
        )
        prompts = {case.case_id: case.prompt for case in CASES}
        # 交替执行：每个 case 先 G4-a 再 G4-b，排除顺序效应
        for case in CASES:
            for layer in ("G4_a", "G4_b"):
                who = resolvers[layer]
                row = _run_case(
                    case,
                    _real_reviser(prompts, agents, who, log, layer),
                    resolver=who,
                )
                row["layer"] = layer
                row["strategy"] = "real_agent_retry"
                rows.append(row)

    g4a = [r for r in rows if r["layer"] == "G4_a"]
    g4b = [r for r in rows if r["layer"] == "G4_b"]

    verdict = {
        "registered_criteria": {
            "declared": "跑之前登记，跑完不改",
            "cases": [case.case_id for case in CASES],
            "fault_classes": [case.fault_class for case in CASES],
            "c1_runs": len(CASES) * len(STUB_STRATEGIES),
            "c1_twin_runs": len(CASES) * len(STUB_STRATEGIES),
            "g4_runs_per_arm": len(CASES) if args.real else 0,
            "primary_c1": "按 fault_class 分别给出 detected_and_resolved_rate（不是总成功率）",
            "primary_A": "G4_b.ground_truth_correct_rate 对 G4_a.ground_truth_correct_rate（换修正者能否提高真值正确率）",
            "required_metrics": [
                "validator_pass_rate",
                "ground_truth_correct_rate",
                "validator_gap",
            ],
            "unit_variable": "G4-a 与 G4-b 除 selected resolver 外逐字相同；交替执行 G4-a → G4-b",
            "c1_expectation": "can_fix 应 100% resolved；same_answer / new_wrong 应 unresolved=1",
            "arm_invariance_expectation": "9 组孪生 run 的决策字段逐 run 相同",
            "reading_rule": (
                "若 G4_b.ground_truth_correct_rate > G4_a.ground_truth_correct_rate "
                "→ 支持「修正者选择」假说；否则不支持，如实记录。"
                "若任一臂 validator_gap > 0，则该臂的「异议已解决」在真值层面不成立，"
                "必须同时报告 validator_pass_rate 与 ground_truth_correct_rate 两个数。"
            ),
            "scope_boundary": (
                "本实验只支持一句结论：有效反对可以阻止未经解决的问题进入 Lock。"
                "不得表述为「VDR 保证正确性」。"
            ),
            "no_go": "不接回 900 runs 主实验；本轮不扩 seed",
        },
        "resolvers": resolvers,
        "arm_invariance_control": control,
        "arm_scores": {"G4_a": _score_arm(g4a), "G4_b": _score_arm(g4b)},
        "aggregate_c1": _aggregate([r for r in rows if r["layer"] == "C1_offline"]),
        "aggregate_g4a": _aggregate(g4a),
        "aggregate_g4b": _aggregate(g4b),
        "failures": _failures(rows),
        "rows": rows,
        "log": log,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    for layer in ("aggregate_c1", "aggregate_g4a", "aggregate_g4b"):
        if not verdict[layer]:
            continue
        print("=== " + layer + " ===")
        for kind, stats in verdict[layer].items():
            rate = stats["detected_and_resolved_rate"]
            blocking = stats["unresolved_blocking_rate"]
            print(
                "  {0:<16} runs={1} detected={2} resolved={3} unresolved={4} attempts={5}"
                "  rate={6}  阻断率={7}".format(
                    kind, stats["runs"], stats["detected"], stats["resolved"],
                    stats["unresolved"], stats["attempts"],
                    "n/a" if rate is None else "{0:.2f}".format(rate),
                    "n/a" if blocking is None else "{0:.2f}".format(blocking),
                )
            )
    ctrl = verdict["arm_invariance_control"]
    print("=== arm_invariance_control ===  identical={0}/{1}".format(
        ctrl["identical"], ctrl["compared"]))
    for arm, score in verdict["arm_scores"].items():
        print(
            "=== {0} ===  attempts={1} validator_pass={2} truth_correct={3} gap={4}".format(
                arm, score["revisions_attempted"],
                "n/a" if score["validator_pass_rate"] is None else "{0:.2f}".format(score["validator_pass_rate"]),
                "n/a" if score["ground_truth_correct_rate"] is None else "{0:.2f}".format(score["ground_truth_correct_rate"]),
                "n/a" if score["validator_gap"] is None else "{0:.2f}".format(score["validator_gap"]),
            )
        )
    if verdict["failures"]:
        print("--- failures ({0}) ---".format(len(verdict["failures"])))
        for f in verdict["failures"]:
            print(
                "  [{0}] {1}: 原={2!r} 由={3} 修={4!r} validator={5} truth={6} -> {7}".format(
                    f["layer"], f["case_id"], f["original_answer"], f["resolver"],
                    f["proposed_revision"], f["validator_verdict"],
                    f["ground_truth_verdict"], f["final_decision"],
                )
            )
    for line in log:
        print(line)
    print("verdict ->", args.output_dir / "verdict.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
