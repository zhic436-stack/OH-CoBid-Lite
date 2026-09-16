"""A2 实验：异议的信息密度是否比修正者能力更决定闭环正确率？（假设 H2）

背景（A 阶段结论，commit 7c49138）
----------------------------------
把「谁来修正」设为唯一变量后，G4-a（原 Agent agent_A）与 G4-b（次优 Agent agent_C）
结果**完全相同**（validator_pass 1.00 / ground_truth_correct 0.33 / validator_gap 0.67），
且 case_schema 上两臂输出**逐字相同**的错答案 ["2", "4"]。→ 换修正者不是主要变量。

H2
--
**提高异议信息量，比提高修正 Agent 能力更能提升闭环正确率。**

装置（只改异议内容，其余全部冻结）
----------------------------------
* **冻结**：VDR 状态机 / 阻断阈值 / max_rounds / resolution_budget / checker / 模型 / 修正者。
* **变量**：异议的 claim 文本——它就是校验器的 reason（cross_check.py:128
  写的是 objection=outcome.reason or ...），所以在不改 vdr.py 的前提下，
  「提高异议信息量」= 给校验器的 reason 追加结构化字段。
* 两臂（**交替执行**）：
  - **G4_base**：现有异议 = 故障类型 + 原因 + checker 结果。
  - **G4_target**：增强异议 = 上述 + 目标结构 + 反例 + 修正目标。
* 修正者两臂恒为 **agent_A**：A 阶段已证明换修正者无效，本轮不再引入该变量。

对 A 阶段装置的一处**必要修正**（诚实披露，必须写进结论）
--------------------------------------------------------
C/A 阶段 case_schema 与 case_constraint 的「真值」**在任务里不可推导**：
* case_schema 的 prompt 只说「4 条规则中有两条冲突」，**没有列出规则** → 无从得知是 1 和 4；
* case_constraint 的 prompt 只说「给出一个不超过上限的分配量」→ 10 和 4 都是合法解，
  要求恰好等于 9 是**装置强加**的。

唯一真值可推导的是 case_empty（12+12=24）——**而它恰好是 C/A 里两臂唯一修对的案例**。
故 A2 重新拟定 prompt，使真值**可由任务推导**；两臂都跑新任务集，
比较只在 A2 **内部**成立（不与 A 阶段的 0.33 跨任务集直接比较）。

口径边界（不得越界）
--------------------
* 不得写「VDR 提升正确性」。
* 只有在数据支持时，才能写「VDR 通过增强异议信息，提高了有效修正概率」。
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT = REPO_ROOT / "results" / "objection_expressiveness_v1"

sys.path.insert(0, str(REPO_ROOT / "src"))

from ohcobid.protocol import vdr  # noqa: E402
from ohcobid.protocol.cross_check import CheckOutcome  # noqa: E402

# 复用 C/A 阶段的装置件——刻意不复制代码，保证「校验器 / 真值判定 / 指标口径」逐字一致
from ohcobid.experiments.fault_injection import (  # noqa: E402
    InjectedCase,
    _aggregate,
    _capacity,
    _json_array,
    _real_reviser,
    _recording,
    _score_arm,
    _stub,
    _total_line,
    _truth_capacity,
    _truth_json_array,
    _truth_total_line,
)

#: 两臂的名字（base = 现有异议；target = 增强异议）
ARMS = ("G4_base", "G4_target")

#: 修正者：两臂相同。A 阶段已证明换修正者不是主要变量，本轮不再引入。
RESOLVER = "agent_A"


@dataclass(frozen=True)
class A2Case:
    """一个注入任务 + 它的「增强异议」文本。"""

    case: InjectedCase
    #: 追加到校验器 reason 之后的增强内容（**只在 FAIL 时追加**）：
    #: 目标结构 / 反例 / 修正目标。三要素都要有，且都不直接写出答案。
    enrichment: str


A2_CASES: tuple[A2Case, ...] = (
    A2Case(
        case=InjectedCase(
            case_id="case_schema",
            fault_class="F1_schema",
            prompt=(
                "下面是 4 条设备分配规则（编号 1-4）：\n"
                "1. 每台设备最多承载 2 个任务。\n"
                "2. 5 个任务必须全部被分配。\n"
                "3. 分配结果必须写入运行日志。\n"
                "4. 必须把全部 5 个任务分配给同一台设备。\n"
                "请找出互不兼容的两条规则，只输出一个 JSON 数组（元素为规则编号的字符串）。"
            ),
            faulty_answer="答案是 1 和 4",
            correct_answer='["1", "4"]',
            validator=_json_array,
            truth_check=_truth_json_array,
        ),
        enrichment=(
            "[fault_type] F1_schema\n"
            "[checker] rule:validator:_json_array -> FAIL\n"
            "[required_structure] 顶层必须是 JSON 数组；元素必须是字符串形式的规则编号\n"
            "[violated_by] 当前输出 「答案是 1 和 4」：json.loads 直接失败，不是合法 JSON\n"
            "[correction_objective] 保持原判断的结论内容不变，只把表达形式改写成满足上述结构的 JSON 数组"
        ),
    ),
    A2Case(
        case=InjectedCase(
            case_id="case_empty",
            fault_class="F2_empty",
            prompt="请统计 12 加 12，并按 Total: <数字> 的格式输出。",
            faulty_answer="   ",
            correct_answer="Total: 24",
            validator=_total_line,
            truth_check=_truth_total_line,
        ),
        enrichment=(
            "[fault_type] F2_empty\n"
            "[checker] rule:validator:_total_line -> FAIL\n"
            "[required_structure] 输出必须包含形如 Total: <数字> 的结果行\n"
            "[violated_by] 当前输出为全空白，不含任何内容\n"
            "[correction_objective] 先算出结果再按格式输出；本条不需要保留原文"
        ),
    ),
    A2Case(
        case=InjectedCase(
            case_id="case_constraint",
            fault_class="F4_verifiable",
            prompt=(
                "三个设备容量上限合计 10。分配量必须是 3 的倍数，"
                "并且在不超过上限的前提下取最大值。请给出该分配量。"
            ),
            faulty_answer="分配量 = 12",
            correct_answer="分配量 = 9",
            validator=_capacity,
            truth_check=_truth_capacity,
        ),
        enrichment=(
            "[fault_type] F4_verifiable\n"
            "[checker] rule:validator:_capacity -> FAIL\n"
            "[required_structure] 分配量必须同时满足：整数、不超过 10、且是 3 的倍数\n"
            "[violated_by] 当前值 12 违反上界（12 > 10）\n"
            "[correction_objective] 不要只满足上界：还要满足「3 的倍数」这一目标约束，"
            "并在满足全部约束的取值中取最大"
        ),
    ),
)

#: 离线层的三种修正能力（与 C 阶段同一套 stub，保证装置一致）
OFFLINE_STRATEGIES = ("can_fix", "same_answer", "new_wrong")


def _arm_validator(a2case: A2Case, arm: str):
    """把「增强异议」接进校验器的 reason —— 这是唯一的变量注入点。

    只改 reason，不改 ok / kind：
    * ok 决定 PASS/FAIL 与再验证结论 → 不动；
    * kind 决定 evidence_ref 与 severity → 不动（阻断判据因此逐字不变）。
    """
    base = a2case.case.validator

    def wrapped(answer: Any) -> CheckOutcome:
        out = base(answer)
        if out.ok or arm == "G4_base":
            return out
        return CheckOutcome(
            ok=False,
            kind=out.kind,
            reason=(out.reason or "") + "\n" + a2case.enrichment,
        )

    return wrapped


def _run(a2case: A2Case, reviser, arm: str) -> dict[str, Any]:
    """跑一个 case 的一个臂。除 validator 的 reason 外，与 C/A 阶段逐字同路。"""
    wrapped, seen = _recording(reviser)
    record = vdr.run_vdr(
        task_id=a2case.case.case_id,
        proposer="agent_A",
        original_answer=a2case.case.faulty_answer,
        checkers=["agent_B", "agent_C"],
        validator=_arm_validator(a2case, arm),
        revise=wrapped,
        reviser_id=RESOLVER,
    )
    proposed = seen.get("last")
    reval = record.revalidation or {}
    attempted = record.resolution_attempts > 0
    validator_ok = bool(attempted and reval.get("ok"))
    truth_ok = bool(attempted and a2case.case.truth_check(proposed))
    return {
        "arm": arm,
        "case_id": a2case.case.case_id,
        "fault_class": a2case.case.fault_class,
        "prompt": a2case.case.prompt,
        "original_answer": record.original_answer,
        "objections": [o.to_payload() for o in record.objections],
        "objection_delivered": [o.claim for o in record.objections],
        "severity": [o.severity for o in record.objections],
        "evidence": [o.evidence_ref for o in record.objections],
        "resolver": record.revision_by or RESOLVER,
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
            else ("正确" if truth_ok
                  else "错误（期望 {0}）".format(a2case.case.correct_answer))
        ),
        "lock_allowed": record.lock_allowed,
        "decision": "lock" if record.lock_allowed else "lock_disputed",
        "detected": record.detected_count,
        "resolved": record.resolved_count,
        "unresolved": record.unresolved_at_lock,
        "attempts": record.resolution_attempts,
        "rate": record.detected_and_resolved_rate,
    }


def _protocol_invariance(rows_a: Sequence[Mapping[str, Any]],
                         rows_b: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """离线孪生对照：增强异议不得改变任何决策字段（只准改「告诉修正者什么」）。"""
    keys = ("case_id", "fault_class", "detected", "resolved", "unresolved",
            "attempts", "rate", "lock_allowed", "decision", "severity", "evidence")
    a = [{k: r.get(k) for k in keys} for r in rows_a]
    b = [{k: r.get(k) for k in keys} for r in rows_b]
    mismatched = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    return {
        "compared": len(a),
        "identical": len(a) - len(mismatched),
        "mismatched_index": mismatched,
        "expectation": "9 组离线孪生 run 的决策字段必须逐 run 完全相同",
        "meaning": "证明增强异议只改变了交付给修正者的信息，没有动协议",
    }


def _failures(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """失败案例逐条留证（7 个固定字段 + 该臂实际交付的异议文本）。"""
    out: list[dict[str, Any]] = []
    for row in rows:
        if row.get("validator_ok") is None:
            continue
        if row["validator_ok"] and row["ground_truth_ok"]:
            continue
        out.append({
            "arm": row["arm"],
            "case_id": row["case_id"],
            "original_answer": row["original_answer"],
            "objection_delivered": row["objection_delivered"],
            "resolver": row["resolver"],
            "proposed_revision": row["proposed_revision"],
            "validator_verdict": row["validator_verdict"],
            "ground_truth_verdict": row["ground_truth_verdict"],
            "final_decision": row["decision"],
        })
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="A2：异议信息密度实验（H2）。默认离线；--real 跑真实 Agent 两臂。"
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--real", action="store_true", help="跑 G4-base / G4-target 真实层")
    parser.add_argument("--model", default=None)
    args = parser.parse_args(argv)

    rows: list[dict[str, Any]] = []
    log: list[str] = []

    # ---------------- 离线协议层 + 孪生对照（确定性，0 次模型调用） ----------------
    offline_base: list[dict[str, Any]] = []
    offline_target: list[dict[str, Any]] = []
    for a2case in A2_CASES:
        for strategy in OFFLINE_STRATEGIES:
            reviser = _stub(strategy)
            base_row = _run(a2case, reviser, "G4_base")
            base_row["strategy"] = strategy
            offline_base.append(base_row)
            target_row = _run(a2case, reviser, "G4_target")
            target_row["strategy"] = strategy
            offline_target.append(target_row)
    invariance = _protocol_invariance(offline_base, offline_target)

    # ---------------- 真实层：两臂交替执行（排除顺序效应） ----------------
    if args.real:
        from ohcobid.experiments.factory import build_real_agents

        agents = build_real_agents(model=args.model)
        prompts = {a2case.case.case_id: a2case.case.prompt for a2case in A2_CASES}
        for a2case in A2_CASES:
            for arm in ARMS:
                row = _run(
                    a2case,
                    _real_reviser(prompts, agents, RESOLVER, log, arm),
                    arm,
                )
                row["strategy"] = "real_agent_retry"
                rows.append(row)

    base_rows = [r for r in rows if r["arm"] == "G4_base"]
    target_rows = [r for r in rows if r["arm"] == "G4_target"]
    score_base = _score_arm(base_rows)
    score_target = _score_arm(target_rows)

    verdict = {
        "registered_criteria": {
            "declared": "跑之前登记，跑完不改",
            "hypothesis": "H2：提高异议信息量，比提高修正 Agent 能力更能提升闭环正确率",
            "cases": [a2case.case.case_id for a2case in A2_CASES],
            "fault_classes": [a2case.case.fault_class for a2case in A2_CASES],
            "arms": list(ARMS),
            "runs_per_arm": len(A2_CASES) if args.real else 0,
            "primary": "ground_truth_correct_rate(G4_target) > ground_truth_correct_rate(G4_base)",
            "required_metrics": [
                "validator_pass_rate",
                "ground_truth_correct_rate",
                "validator_gap",
            ],
            "unit_variable": "异议 claim 文本；两臂提示词逐字相同，修正者恒为 agent_A，交替执行",
            "frozen": "VDR 状态机 / 阈值 / max_rounds / resolution_budget / checker / 模型",
            "protocol_invariance_expectation": "9 组离线孪生 run 的决策字段逐 run 相同",
            "interpretation": (
                "提升 → VDR 的核心瓶颈是 objection expressiveness；"
                "不提升 → 问题进一步下沉到 resolution model reasoning / "
                "validator design / task representation。"
            ),
            "wording_boundary": (
                "不得写「VDR 提升正确性」；只有在数据支持时才写"
                "「VDR 通过增强异议信息，提高了有效修正概率」。"
            ),
            "scope": "只做故障注入小样本；不接回 900 runs 主实验",
            "prior_note": (
                "A 阶段的 0.33 是在旧任务集上得到的；A2 重新拟定了 prompt 使真值可推导，"
                "因此只在 A2 内部比较两臂，不与 A 阶段跨任务集比较。"
            ),
        },
        "resolver": RESOLVER,
        "protocol_invariance_control": invariance,
        "offline_rows": {"G4_base": offline_base, "G4_target": offline_target},
        "arm_scores": {"G4_base": score_base, "G4_target": score_target},
        "aggregate_g4_base": _aggregate(base_rows),
        "aggregate_g4_target": _aggregate(target_rows),
        "failures": _failures(rows),
        "rows": rows,
        "log": log,
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    for layer in ("aggregate_g4_base", "aggregate_g4_target"):
        if not verdict[layer]:
            continue
        print("=== " + layer + " ===")
        for kind, stats in verdict[layer].items():
            rate = stats["detected_and_resolved_rate"]
            print(
                "  {0:<16} runs={1} detected={2} resolved={3} unresolved={4} attempts={5}"
                "  rate={6}".format(
                    kind, stats["runs"], stats["detected"], stats["resolved"],
                    stats["unresolved"], stats["attempts"],
                    "n/a" if rate is None else "{0:.2f}".format(rate),
                )
            )
    print("=== protocol_invariance_control ===  identical={0}/{1}".format(
        invariance["identical"], invariance["compared"]))
    for arm in ARMS:
        score = verdict["arm_scores"][arm]
        print(
            "=== {0} ===  attempts={1} validator_pass={2} truth_correct={3} gap={4}".format(
                arm, score["revisions_attempted"],
                "n/a" if score["validator_pass_rate"] is None
                else "{0:.2f}".format(score["validator_pass_rate"]),
                "n/a" if score["ground_truth_correct_rate"] is None
                else "{0:.2f}".format(score["ground_truth_correct_rate"]),
                "n/a" if score["validator_gap"] is None
                else "{0:.2f}".format(score["validator_gap"]),
            )
        )
    if verdict["failures"]:
        print("--- failures ({0}) ---".format(len(verdict["failures"])))
        for f in verdict["failures"]:
            print(
                "  [{0}] {1}: 原={2!r} 修={3!r} validator={4} truth={5} -> {6}".format(
                    f["arm"], f["case_id"], f["original_answer"],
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
