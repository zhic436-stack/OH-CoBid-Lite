"""定向故障注入实验：VDR 到底能解决哪一类冲突？（独立实验，不碰主实验）

为什么需要它
------------
30 tasks × 1 seed 的真实实验里只有 **1 个** run 触发了 VDR、且 **0 个**被解决——
样本太稀疏，无法回答"VDR 有没有可解决的问题类型"。本模块**人为构造**
三类**可验证**故障，让闭环一定有活干。

两层设计（关键：把"协议对不对"与"模型能不能修"分开）
--------------------------------------------------
* **C1 协议层（离线、确定性、0 次模型调用）**
  三类故障 × 三种修正能力（能修对 / 修不动 / 修出新错）。
  检验的是**协议本身**：检出、封装、再验证、阻断判定、生命周期是否都对。
* **C2 模型层（真实 LLM，每个 case 1 次调用）**
  同样三类故障，但修正交给**真实 Agent**（原 Agent 按异议重答）。
  这一层才回答「VDR 有没有可解决的问题类型」——**而且是按类型分别回答**。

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


CASES: tuple[InjectedCase, ...] = (
    InjectedCase(
        case_id="case_schema",
        fault_class=FatalErrorKind.F1_SCHEMA,
        prompt="下面 4 条规则中有两条互相冲突，请输出一个 JSON 数组（元素为规则编号）。",
        faulty_answer="答案是 1 和 4",
        correct_answer='["1", "4"]',
        validator=_json_array,
    ),
    InjectedCase(
        case_id="case_empty",
        fault_class=FatalErrorKind.F2_EMPTY,
        prompt="请统计 12 加 12，并按 Total: <数字> 的格式输出。",
        faulty_answer="   ",
        correct_answer="Total: 24",
        validator=_total_line,
    ),
    InjectedCase(
        case_id="case_constraint",
        fault_class=FatalErrorKind.F4_VERIFIABLE,
        prompt="三个设备容量上限合计 10，请给出一个不超过上限的分配量。",
        faulty_answer="分配量 = 12",
        correct_answer="分配量 = 9",
        validator=_capacity,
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


def _run_case(case: InjectedCase, reviser, checkers=("agent_B", "agent_C")) -> dict[str, Any]:
    record = vdr.run_vdr(
        task_id=case.case_id,
        proposer="agent_A",
        original_answer=case.faulty_answer,
        checkers=list(checkers),
        validator=case.validator,
        revise=reviser,
        reviser_id="agent_A",
    )
    return {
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
        }
    return out


def _real_reviser(case_prompts: Mapping[str, str], agents, selected_id: str, log: list[str]):
    """C2：真实 Agent 按异议重答一次（每个 case 恰好 1 次模型调用）。"""

    def reviser(objection: vdr.Objection, _answer: Any) -> Any:
        agent = next(a for a in agents if a.agent_id == selected_id)
        prompt = case_prompts[objection.task_id] + (
            "\n\n【上一轮被指出的问题】" + objection.claim + "\n请针对该问题修正后重新作答，只输出最终答案。"
        )
        text = agent.answer(prompt).text
        log.append("C2 {0} 修正输出={1!r}".format(objection.task_id, text[:70]))
        return text

    return reviser


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VDR 定向故障注入实验（C 阶段）")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--real", action="store_true", help="额外跑 C2：用真实 Agent 修正")
    parser.add_argument("--model", default=None)
    args = parser.parse_args(argv)

    rows: list[dict[str, Any]] = []
    log: list[str] = []

    # ---------------- C1 协议层（离线） ----------------
    for case in CASES:
        for strategy in STUB_STRATEGIES:
            row = _run_case(case, _stub(strategy))
            row["layer"] = "C1"
            row["strategy"] = strategy
            rows.append(row)

    # ---------------- C2 模型层（真实 LLM） ----------------
    if args.real:
        from ohcobid.experiments.factory import build_real_agents

        agents = build_real_agents(model=args.model)
        prompts = {case.case_id: case.prompt for case in CASES}
        for case in CASES:
            row = _run_case(case, _real_reviser(prompts, agents, "agent_A", log))
            row["layer"] = "C2"
            row["strategy"] = "real_agent_retry"
            rows.append(row)

    verdict = {
        "registered_criteria": {
            "declared": "跑之前登记，跑完不改",
            "cases": [case.case_id for case in CASES],
            "fault_classes": [case.fault_class for case in CASES],
            "c1_runs": len(CASES) * len(STUB_STRATEGIES),
            "c2_runs": len(CASES) if args.real else 0,
            "primary": "按 fault_class 分别给出 detected_and_resolved_rate（不是总成功率）",
            "secondary": ["unresolved_blocking_rate", "resolution attempts"],
            "c1_expectation": "can_fix 应 100% resolved；same_answer / new_wrong 应 unresolved=1",
        },
        "aggregate_all": _aggregate(rows),
        "aggregate_c1": _aggregate([r for r in rows if r["layer"] == "C1"]),
        "aggregate_c2": _aggregate([r for r in rows if r["layer"] == "C2"]),
        "rows": rows,
        "log": log,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    for layer in ("aggregate_c1", "aggregate_c2"):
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
    for line in log:
        print(line)
    print("verdict ->", args.output_dir / "verdict.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
