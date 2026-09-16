"""A3 实验：验证器强度消融（H3）

H3
--
**VDR 闭环质量的主要瓶颈来自 validator 强度，而不是修正者或异议格式。**

A3 的任务是**验证**这个假设，不是宣布它。两种可能的裁决：
* **情况 A**：加强 validator 后 validator_gap 掉到 ~0，且错误答案**不再能进入 Lock**（变成 lock_disputed）
  → 主要缺口确实在验证强度。
* **情况 B**：gap 仍然存在 → 问题还在更上游（task representation / ground truth 不完整 / resolution 信息不足）。

装置（严格单变量：只换 validator）
----------------------------------
* **不变**：task 文本 / 同一个 Agent / VDR 状态机 / 阻断阈值 / max_rounds / resolution_budget /
  **异议生成方式**。
* **变**：再验证（re-validation）的门槛。
  - `base` 臂：现有形式/约束 validator（与 C/A/A2 逐字相同）。
  - `truth` 臂：在原 validator 之上加**真值复校**——原 validator 通过后，再核对是否等于预登记期望值。

**异议文本在两臂之间逐字相同**：truth validator 先调用原 validator，原 validator 不通过时
**原样返回它的 CheckOutcome**（连 reason 都不动）。所以只有「原 validator 说通过、真值说不对」
这一种情况下两臂才有差别——那正好只发生在**再验证**那一步。异议生成因此没有被改动。

2×2 设计（把 H1 验证器强度 与 H2 任务/真值完备性 拆开）
------------------------------------------------------
| 任务集 | 说明 |
|---|---|
| `ill_posed` | C/A 阶段那套：case_schema 没列规则、case_constraint 有多个合法解 → 真值**不可推导**。C/A 在这里测到 gap = 0.67。 |
| `well_posed` | A2 重拟的那套：真值可由任务推导。 |

四格 = 2 任务集 × 2 validator。**well_posed 两格是阴性对照**：真值本来就对，加强 validator 不应有变化。

口径边界
--------
* 不说「VDR 可以保证正确性」。
* 可以说：「在当前任务和验证设定下，VDR 的错误闭环主要受验证器能力限制。」
* 真值 validator **不是免费的**：它要求「可机检的期望值」存在。这条成本边界必须与结果一起报。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT = REPO_ROOT / "results" / "validator_strength_v1"

sys.path.insert(0, str(REPO_ROOT / "src"))

from ohcobid.protocol import vdr  # noqa: E402
from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind  # noqa: E402

# 复用前几阶段的装置件——不复制代码，保证「校验器/真值判定/异议生成/指标口径」逐字一致
from ohcobid.experiments.fault_injection import (  # noqa: E402
    CASES as ILL_POSED_CASES,
    InjectedCase,
    _recording,
    _real_reviser,
    _score_arm,
)
from ohcobid.experiments.objection_expressiveness import A2_CASES  # noqa: E402

#: validator 两臂
VALIDATOR_ARMS = ("base", "truth")

#: 任务集两套
TASK_SETS = ("ill_posed", "well_posed")

#: 修正者：两臂相同（A 阶段已排除「换修正者」这个变量）
RESOLVER = "agent_A"


def _cases(task_set: str) -> tuple[InjectedCase, ...]:
    if task_set == "ill_posed":
        return tuple(ILL_POSED_CASES)
    return tuple(a2case.case for a2case in A2_CASES)


def _truth_validator(case: InjectedCase):
    """在原 validator 之上加真值复校。

    **关键**：原 validator 不通过时，原样返回它的 outcome（含 reason），
    所以两臂交付的异议文本逐字相同；差别只出现在「原 validator 通过、真值不通过」——
    也就是再验证那一步。
    """
    base = case.validator

    def wrapped(answer: Any) -> CheckOutcome:
        out = base(answer)
        if not out.ok:
            return out  # ← 与 base 臂逐字相同（异议生成因此没被改动）
        if case.truth_check(answer):
            return out  # ← 与 base 臂逐字相同
        return CheckOutcome(
            ok=False,
            kind=FatalErrorKind.F4_VERIFIABLE,
            reason=(
                "真值复校不通过：输出满足形式/约束校验，但不等于预登记期望值（{0}）"
                .format(case.correct_answer)
            ),
        )

    return wrapped


def _validator_for(case: InjectedCase, arm: str):
    return case.validator if arm == "base" else _truth_validator(case)


def _run(case: InjectedCase, reviser, *, task_set: str, arm: str) -> dict[str, Any]:
    wrapped, seen = _recording(reviser)
    record = vdr.run_vdr(
        task_id=case.case_id,
        proposer="agent_A",
        original_answer=case.faulty_answer,
        checkers=["agent_B", "agent_C"],
        validator=_validator_for(case, arm),
        revise=wrapped,
        reviser_id=RESOLVER,
    )
    proposed = seen.get("last")
    reval = record.revalidation or {}
    attempted = record.resolution_attempts > 0
    validator_ok = bool(attempted and reval.get("ok"))
    truth_ok = bool(attempted and case.truth_check(proposed))
    return {
        "task_set": task_set,
        "validator_arm": arm,
        "case_id": case.case_id,
        "fault_class": case.fault_class,
        "original_answer": record.original_answer,
        "objection_delivered": [o.claim for o in record.objections],
        "objections": [o.to_payload() for o in record.objections],
        "resolution": proposed,
        "resolver": record.revision_by or RESOLVER,
        "validator_ok": validator_ok if attempted else None,
        "ground_truth_ok": truth_ok if attempted else None,
        "validator_verdict": (
            None if not attempted
            else ("通过" if validator_ok else "不通过：" + str(reval.get("reason") or reval.get("kind")))
        ),
        "ground_truth_verdict": (
            None if not attempted
            else ("正确" if truth_ok else "错误（期望 {0}）".format(case.correct_answer))
        ),
        "lock_allowed": record.lock_allowed,
        "lock_decision": "lock" if record.lock_allowed else "lock_disputed",
        "detected": record.detected_count,
        "resolved": record.resolved_count,
        "unresolved": record.unresolved_at_lock,
        "attempts": record.resolution_attempts,
        "rate": record.detected_and_resolved_rate,
    }


def _cell_key(task_set: str, arm: str) -> str:
    return task_set + "/" + arm


def _lock_counts(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        key = str(row["lock_decision"])
        out[key] = out.get(key, 0) + 1
    return out


def _objection_identity(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """两臂交付的异议必须逐字相同——这是「异议生成方式不变」的自证。"""
    index = {(r["task_set"], r["case_id"], r["validator_arm"]): r for r in rows}
    checked = 0
    identical = 0
    mismatches: list[str] = []
    for task_set in TASK_SETS:
        for case in _cases(task_set):
            a = index.get((task_set, case.case_id, "base"))
            b = index.get((task_set, case.case_id, "truth"))
            if not a or not b:
                continue
            checked += 1
            if a["objection_delivered"] == b["objection_delivered"]:
                identical += 1
            else:
                mismatches.append(task_set + "/" + case.case_id)
    return {
        "compared": checked,
        "identical": identical,
        "mismatched": mismatches,
        "expectation": "两臂交付的异议逐字相同（truth validator 在原 validator 不通过时原样透传）",
    }


def _failures(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """逐案例 trace：原答案 / objection / resolution / validator 结果 / ground truth 结果 / 最终 lock。"""
    out: list[dict[str, Any]] = []
    for row in rows:
        if row.get("validator_ok") is None:
            continue
        if row["validator_ok"] and row["ground_truth_ok"]:
            continue
        out.append({
            "task_set": row["task_set"],
            "validator_arm": row["validator_arm"],
            "case_id": row["case_id"],
            "original_answer": row["original_answer"],
            "objection_delivered": row["objection_delivered"],
            "resolution": row["resolution"],
            "resolver": row["resolver"],
            "validator_verdict": row["validator_verdict"],
            "ground_truth_verdict": row["ground_truth_verdict"],
            "final_lock": row["lock_decision"],
        })
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="A3：验证器强度消融（H3）。默认只做配置检查；--real 跑四格真实层。"
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--real", action="store_true")
    parser.add_argument("--model", default=None)
    args = parser.parse_args(argv)

    rows: list[dict[str, Any]] = []
    log: list[str] = []

    if args.real:
        from ohcobid.experiments.factory import build_real_agents

        agents = build_real_agents(model=args.model)
        # 注意：prompt 必须按 (task_set, case_id) 索引。曾用 {case_id: prompt} 的扁平字典，
        # 结果 well_posed 覆盖了 ill_posed，四格实际都跑成 well_posed（四格全 1.00 的假象）。
        prompts_by_set = {
            task_set: {case.case_id: case.prompt for case in _cases(task_set)}
            for task_set in TASK_SETS
        }
        # 防线：两套任务集必须至少有一条 prompt 确实不同，否则这次实验没有意义
        # （case_empty 在两套里本来就相同——它的真值一直可推导，等于两套任务集共用的对照）
        prompt_diff = {
            case_id: (
                prompts_by_set["ill_posed"][case_id]
                != prompts_by_set["well_posed"][case_id]
            )
            for case_id in prompts_by_set["ill_posed"]
        }
        assert any(prompt_diff.values()), "两套任务集的 prompt 完全相同，实验无意义"
        log.append("prompt_diff=" + json.dumps(prompt_diff, ensure_ascii=False))
        # 交替执行四格：每个 case 依次 ill/base → ill/truth → well/base → well/truth
        for case in ILL_POSED_CASES:
            for task_set in TASK_SETS:
                for arm in VALIDATOR_ARMS:
                    same_id = next((c for c in _cases(task_set) if c.case_id == case.case_id), None)
                    if same_id is None:
                        continue
                    row = _run(
                        same_id,
                        _real_reviser(
                            prompts_by_set[task_set], agents, RESOLVER, log,
                            _cell_key(task_set, arm),
                        ),
                        task_set=task_set,
                        arm=arm,
                    )
                    rows.append(row)

    cells: dict[str, Any] = {}
    for task_set in TASK_SETS:
        for arm in VALIDATOR_ARMS:
            cell_rows = [
                r for r in rows
                if r["task_set"] == task_set and r["validator_arm"] == arm
            ]
            score = _score_arm(cell_rows)
            score["lock_counts"] = _lock_counts(cell_rows)
            score["blocked_from_lock"] = score["lock_counts"].get("lock_disputed", 0)
            cells[_cell_key(task_set, arm)] = score

    verdict = {
        "registered_criteria": {
            "declared": "跑之前登记，跑完不改",
            "hypothesis": "H3：VDR 闭环质量的主要瓶颈来自 validator 强度，而不是修正者或异议格式",
            "note": "A3 负责**验证** H3，不是宣布它。",
            "design": "2（任务集）× 2（validator）",
            "task_sets": list(TASK_SETS),
            "validator_arms": list(VALIDATOR_ARMS),
            "runs_per_cell": len(ILL_POSED_CASES) if args.real else 0,
            "unit_variable": "只有再验证门槛被替换；task / Agent / VDR 状态机 / 异议生成方式全不变",
            "required_metrics": [
                "validator_pass_rate",
                "ground_truth_correct_rate",
                "validator_gap",
                "lock_decision（lock / lock_disputed）",
            ],
            "primary": (
                "ill_posed/truth 是否把 validator_gap 从 ill_posed/base 的 0.67 压到 ~0，"
                "且错误答案不再进入 Lock（变成 lock_disputed）"
            ),
            "negative_control": "well_posed 两格：真值本就对，加强 validator 不应有变化",
            "case_A": "gap → ~0 且错误答案被阻止进入 Lock → 主要缺口确实在验证强度",
            "case_B": "gap 仍存在 → 问题还在更上游（task representation / ground truth 不完整 / resolution 信息不足）",
            "wording_boundary": (
                "可说「在当前任务和验证设定下，VDR 的错误闭环主要受验证器能力限制」；"
                "不得说「VDR 可以保证正确性」。"
            ),
            "cost_mandate": (
                "必须同时报告 validator 成本：是否增加模型调用、是否需要 ground truth、是否可泛化。"
            ),
            "scope": "不接回 900 runs 主实验",
        },
        "cells": cells,
        "task_set_prompt_diff": prompt_diff if args.real else {},
        "objection_identity_check": _objection_identity(rows),
        "validator_cost": {
            "model_calls_added_by_validator": 0,
            "basis": (
                "两种 validator 都是纯规则函数（无网络、无模型）；本实验里唯一的模型调用来自 reviser，"
                "次数 = resolution attempts。"
            ),
            "reviser_model_calls_by_cell": {
                key: value["revisions_attempted"] for key, value in cells.items()
            },
            "local_compute": "纯 CPU 判断，耗时相对模型调用可忽略",
            "precondition": (
                "真值复校要求存在**可机检的期望值**：单元测试 / 类型检查 / 编译器 / 形式规约 / 参考答案。"
                "没有它，truth 臂根本无法构造——这不是实现细节，是前提条件。"
            ),
            "generalization": (
                "只对「有可机检 ground truth 的可验证任务」可用；对开放式、主观、无参考答案的任务不可用。"
                "本实验给定了 correct_answer，真实系统不会自带。"
            ),
            "what_it_does_not_buy": (
                "真值 validator **不提高修正者的正确率**（ground_truth_correct_rate 不变）；"
                "它把「假通过」变成「明确拒绝」。买到的是**诚实**（不允许未解决的问题进入 Lock），"
                "不是**正确**。"
            ),
        },
        "failures": _failures(rows),
        "rows": rows,
        "log": log,
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    for key, score in cells.items():
        print(
            "=== {0} ===  attempts={1} validator_pass={2} truth_correct={3} gap={4} locks={5}".format(
                key, score["revisions_attempted"],
                "n/a" if score["validator_pass_rate"] is None
                else "{0:.2f}".format(score["validator_pass_rate"]),
                "n/a" if score["ground_truth_correct_rate"] is None
                else "{0:.2f}".format(score["ground_truth_correct_rate"]),
                "n/a" if score["validator_gap"] is None
                else "{0:.2f}".format(score["validator_gap"]),
                score["lock_counts"],
            )
        )
    ident = verdict["objection_identity_check"]
    print("=== objection_identity_check ===  identical={0}/{1}".format(
        ident["identical"], ident["compared"]))
    if verdict["failures"]:
        print("--- failures ({0}) ---".format(len(verdict["failures"])))
        for f in verdict["failures"]:
            print(
                "  [{0}/{1}] {2}: 原={3!r} resolution={4!r} validator={5} truth={6} -> {7}".format(
                    f["task_set"], f["validator_arm"], f["case_id"], f["original_answer"],
                    f["resolution"], f["validator_verdict"], f["ground_truth_verdict"],
                    f["final_lock"],
                )
            )
    for line in log:
        print(line)
    print("verdict ->", args.output_dir / "verdict.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
