"""指标采集：把一次方法执行的资源消耗汇总成**可比**的结构。

对应方案第十五、十六节：

- **Task Quality**：由 validator 自动判定，不做主观打分；
- **Communication Cost**：消息数 / 序列化字节数 / 延迟 / 失败率；
- **AI Cost**：LLM 调用次数与输入输出 token；
- **Execution Cost**：总耗时、重试、传输失败。

两个容易搞错的地方：

1. ``messages_sent`` 与 ``messages_received`` 在全网视角下是同一批消息的两次计数
   （A 发出的 = B 收到的），因此**分别报告、绝不相加**，否则通信成本会被凭空放大一倍。
2. **H4 的表述修正**（2026-09-13 决策）：原假设"Cross-check 能降低可验证错误率"与
   机制设计冲突——本机制发现异议后**仍然 Lock（不重做）**，因此准确率不会因 Cross-check 而改变。
   修正为 **"Cross-check 能降低*未被发现*的错误率"**，即提高错误的可见性。
   ``TaskMetrics.error_detected`` 与 ``undetected_error_rate`` 正是为这条修正后的假设设计的。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import mean
from typing import Iterable, Sequence

from ..baselines.base import MethodResult
from ..llm.base import LLMClient
from ..protocol.cross_check import CheckOutcome, CheckStatus, FatalErrorKind
from ..protocol.unreachable import F5_UNREACHABLE, is_unreachable_error
from ..tasks.schemas import TaskSpec
from ..tasks.validators import run_validator
from ..transport.base import Transport, TransportStats


@dataclass
class TaskMetrics:
    """单个任务 × 单个方法 × 单个 seed 的完整指标。"""

    method: str
    task_id: str
    category: str
    seed: int

    # 质量
    correct: bool = False
    error_kind: str | None = None
    quality_reason: str | None = None
    error_detected: bool | None = None

    # 独立自证（**不读 task.expected**）
    #
    # `correct` 走的是 `run_validator(..., expected)`，而评分器用的是同一个函数 ——
    # 于是「错答进入执行 = 0」是**结构性**的，不是检出能力（外部评审第 1 条）。
    #
    # 这里并行再记一路：`self_prove()` 只看答案自身与任务元数据，**完全不碰 expected**。
    # 两路都留在同一条记录里，才能把「流程保证」与「检出能力」分开量。
    self_prove_ok: bool | None = None
    self_prove_kind: str | None = None
    self_prove_reason: str | None = None

    # 通信成本
    messages_sent: int = 0
    messages_received: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    retries: int = 0
    transport_failures: int = 0
    #: 广播投递被链路丢弃的接收者次数。广播不重传，这些丢失只能靠上层协议
    #: 的超时/降级兜底——它是"链路劣化是否真的发生"的直接证据。
    broadcast_drops: int = 0
    mean_latency_ms: float | None = None

    # AI 成本
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    # 执行成本
    duration_ms: float = 0.0

    # 协议痕迹
    selected_agent: str | None = None
    decision: str | None = None
    objection_count: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["total_tokens"] = self.total_tokens
        # llm_calls 采集自 LLM 客户端的运行期用量计数器（见 aggregate_llm_usage
        # -> client.usage_summary()["calls"]），不是配置里声明的次数。这里给出同值的
        # 显式别名与来源说明，让「这个数字怎么来的」在数据文件里就能回答；原名保留，
        # 以免既有统计脚本失效。
        payload["actual_llm_calls"] = self.llm_calls
        payload["llm_calls_source"] = "runtime_log"
        return payload

    @classmethod
    def from_dict(cls, data: dict) -> "TaskMetrics":
        known = set(cls.__dataclass_fields__)
        return cls(**{key: value for key, value in data.items() if key in known})


def judge(
    task: TaskSpec,
    answer_text: str,
    *,
    execution_error: str | None = None,
    unreachable: bool = False,
) -> CheckOutcome:
    """判定一次执行的正确性。

    执行层面的失败优先归为 F3 Execution Error；**若失败原因是传输层不可达，
    则归为 F5 Unreachable（严重度 1.0，必须阻断 Lock）**，不再交给 validator
    ——此时答案文本本来就不具备可比性，而且我们不知道对端有没有异议。

    :param unreachable: 由 ``is_unreachable_error(result.error)`` 得到。
        显式传入而不是在函数内再判一次，是为了让调用方必须想过这个问题。
    """
    if execution_error is not None:
        kind = (
            F5_UNREACHABLE if unreachable else FatalErrorKind.F3_EXECUTION
        )
        return CheckOutcome(
            ok=False,
            kind=kind,
            reason=execution_error,
            verifiable=False,
        )
    return run_validator(task.validator, answer_text, task.expected, task.metadata)


def aggregate_transport_stats(stats: Iterable[TransportStats]) -> dict:
    """汇总多个节点的通信统计。"""
    collected = list(stats)
    latencies = [latency for stat in collected for latency in stat.latencies_ms]
    return {
        "messages_sent": sum(stat.messages_sent for stat in collected),
        "messages_received": sum(stat.messages_received for stat in collected),
        "bytes_sent": sum(stat.bytes_sent for stat in collected),
        "bytes_received": sum(stat.bytes_received for stat in collected),
        "retries": sum(stat.retries for stat in collected),
        "transport_failures": sum(stat.failures for stat in collected),
        "broadcast_drops": sum(stat.broadcast_drops for stat in collected),
        "mean_latency_ms": mean(latencies) if latencies else None,
    }


def aggregate_llm_usage(clients: Iterable[LLMClient]) -> dict:
    """汇总所有 Agent 的 LLM 消耗。"""
    summaries = [client.usage_summary() for client in clients]
    return {
        "llm_calls": sum(summary["calls"] for summary in summaries),
        "input_tokens": sum(summary["input_tokens"] for summary in summaries),
        "output_tokens": sum(summary["output_tokens"] for summary in summaries),
    }


def collect_metrics(
    *,
    method_name: str,
    task: TaskSpec,
    result: MethodResult,
    outcome: CheckOutcome,
    seed: int,
    duration_ms: float,
    transports: Sequence[Transport],
    llm_clients: Sequence[LLMClient],
) -> TaskMetrics:
    """把一次执行的原始数据汇总成 :class:`TaskMetrics`。"""
    transport_part = aggregate_transport_stats(transport.stats() for transport in transports)
    llm_part = aggregate_llm_usage(llm_clients)
    objections = sum(
        1 for status in result.statuses.values() if status == CheckStatus.OBJECTION
    )

    # 结果错误时，判断协作机制是否把它标了出来（修正后 H4 的直接度量）
    error_detected: bool | None = None if outcome.ok else objections > 0

    # **并行再判一次，不读 expected。** 失败也不影响主判定 ——
    # 自证规则抛异常只应记成 unprovable，不能让实验中断。
    sp_ok: bool | None = None
    sp_kind: str | None = None
    sp_reason: str | None = None
    try:
        from ..validation.self_proving import self_prove

        # ⚠️ `self_prove` 读的是 `task["metadata"]`（**嵌套**），不是顶层。
        # 2026-10-29 第一版摊平了，于是 resource 类全部落 `unprovable` ——
        # 表面上「接上了」，实际一路判不了。**是测试抓出来的。**
        sp_ok, sp_kind, sp_reason = self_prove(
            {
                "metadata": dict(task.metadata or {}),
                "category": task.category,
                "task_id": task.task_id,
                "prompt": getattr(task, "prompt", ""),
            },
            result.answer_text,
        )
    except Exception as exc:  # noqa: BLE001 - 自证器自身坏了不该中断实验
        sp_kind, sp_reason = "unprovable", f"自证器异常: {exc}"

    return TaskMetrics(
        method=method_name,
        task_id=task.task_id,
        category=task.category,
        seed=seed,
        correct=outcome.ok,
        error_kind=outcome.kind,
        quality_reason=outcome.reason,
        error_detected=error_detected,
        self_prove_ok=sp_ok,
        self_prove_kind=sp_kind,
        self_prove_reason=sp_reason,
        selected_agent=result.selected_agent,
        decision=result.decision,
        objection_count=objections,
        duration_ms=duration_ms,
        **transport_part,
        **llm_part,
    )


def summarize(metrics: Sequence[TaskMetrics]) -> dict[str, dict]:
    """按方法聚合，得到可直接对比的数字。"""
    grouped: dict[str, list[TaskMetrics]] = {}
    for item in metrics:
        grouped.setdefault(item.method, []).append(item)

    report: dict[str, dict] = {}
    for method, items in sorted(grouped.items()):
        count = len(items)
        errors = [item for item in items if not item.correct]
        undetected = [item for item in errors if item.error_detected is False]
        # 把「失败」拆成两类 —— 它们不是一件事：
        #   execution_failure：**根本没跑成**（F3 执行失败 / F5 对端不可达）
        #   answer_error    ：跑成了，但**答案错**
        #
        # 原来的 `error_rate` 把两者混在一起，所以在有执行失败时，
        # 它既不等于「模型错误率」，也不提供 `1 - task_success_rate` 之外的任何信息
        # （后者是恒等式）。拆开之后：
        #     answer_error_rate + execution_failure_rate == error_rate   （可加）
        # 且在没有执行失败的运行里 answer_error_rate == error_rate（向后兼容）。
        _EXEC_KINDS = (FatalErrorKind.F3_EXECUTION, F5_UNREACHABLE)
        exec_failures = [item for item in items if item.error_kind in _EXEC_KINDS]
        answer_errors = [item for item in errors if item.error_kind not in _EXEC_KINDS]
        # 自证那一路的汇总：**可判的**才参与一致率；`unprovable` 单列。
        # 不把「判不了」算成「判错」—— 那是两件事（见 self_proving.self_prove 的说明）。
        # **`structure_only` 不算「可判」。**
        #
        # 2026-10-29 修（外部评审离线重放实测）：原来把 structure_only 也算进可判，
        # 而它只验证「形状/编号范围」，**没有任何语义判断** ——
        # 于是 36 条 label 形式的正确答案被判成错，假杀率爆掉。
        #
        # 只把 `self_proved`（真的重算过）算作可判；structure_only 单列。
        sp_judged = [i for i in items if i.self_prove_kind == "self_proved"]
        sp_structure_only = [i for i in items if i.self_prove_kind == "structure_only"]
        sp_unprovable = [i for i in items if i.self_prove_kind == "unprovable"]
        sp_agree = sum(1 for i in sp_judged if i.self_prove_ok == i.correct)
        sp_false_kill = sum(1 for i in sp_judged if i.correct and i.self_prove_ok is False)
        sp_miss = sum(1 for i in sp_judged if (not i.correct) and i.self_prove_ok)

        report[method] = {
            "runs": count,
            "task_success_rate": sum(1 for item in items if item.correct) / count,
            # --- 独立自证（不读 expected）---
            "self_prove_judged": len(sp_judged),
            "self_prove_structure_only": len(sp_structure_only),
            "self_prove_unprovable": len(sp_unprovable),
            "self_prove_agreement": (sp_agree / len(sp_judged)) if sp_judged else None,
            "self_prove_false_kill": sp_false_kill,
            "self_prove_miss": sp_miss,
            "error_rate": mean(0.0 if item.correct else 1.0 for item in items),
            # ⚠️ 下面这个字段的名字与实现**不一致**，2026-10-25 审出来了：
            #
            #   `undetected_error_rate` 的分母是「**全部运行数**」，
            #   所以它算的是「未检出错误占全部运行的比例」；
            #   而字段名（以及 Grading 论文里的惯例）说的是「**错误中**未被检出的比例」。
            #
            # 两者的差别在错误率低时**很大**：100 次运行 5 次错、1 次没检出时，
            # 名字语义是 1/5 = 0.20，实现语义是 1/100 = 0.01。
            #
            # 已冻结果（`phase2A_baseline_v1/summary.json`）里这个字段被 L3 护栏钉住，
            # **所以这里不改它的值**，而是新增下面那个名字语义正确的字段。
            "undetected_error_rate": mean(
                1.0 if item.error_detected is False else 0.0 for item in items
            ),
            #: **未检出错误 / 总错误数** —— 与字段名相符的定义（越低越好）。
            #: 没有错误时返回 `None`（而不是 0.0）——「0 个错误里有 0 个未检出」
            #: 不是一个比例，把它报成 0.0 会让人误以为「检出力完美」。
            "undetected_error_ratio": (
                len(undetected) / len(errors) if errors else None
            ),
            #: 绝对数，便于核对上面两个比例的分母。
            "error_count": len(errors),
            "undetected_error_count": len(undetected),
            #: **跑成了但答案错**的比例。与 `execution_failure_rate` 相加恰好等于 `error_rate`。
            "answer_error_rate": len(answer_errors) / count,
            #: **根本没跑成**（F3/F5）的比例。它是运行环境的健康度，不是模型能力。
            "execution_failure_rate": len(exec_failures) / count,
            "answer_error_count": len(answer_errors),
            "execution_failure_count": len(exec_failures),
            # ---- 只看「真的跑成了」的样本 ----
            #
            # 为什么还要这一组：`task_success_rate` 的分母是**全部运行**，
            # 所以一次网络故障让 5 次跑不成，成功率就会从 0.93 掉到 0.80 ——
            # **看起来像方法变差了，其实只是环境没起来**。
            #
            # 下面这组把分母换成「执行成功的运行数」，回答的是另一个问题：
            # **「在跑成了的那些里，方法有多准」**。
            #
            # 没有执行失败时（本项目已发表的全部实验都是这种情况），
            # 它们等于对应的全量指标 —— 纯增量，不改任何已有数字。
            "executed_runs": count - len(exec_failures),
            "task_success_rate_executed": (
                sum(1 for item in items if item.correct)
                / (count - len(exec_failures))
                if count - len(exec_failures) > 0
                else None
            ),
            "mean_llm_calls_executed": (
                mean(item.llm_calls for item in items if item.error_kind not in _EXEC_KINDS)
                if (count - len(exec_failures)) > 0
                else None
            ),
            "mean_total_tokens_executed": (
                mean(item.total_tokens for item in items if item.error_kind not in _EXEC_KINDS)
                if (count - len(exec_failures)) > 0
                else None
            ),
            "mean_duration_ms_executed": (
                mean(item.duration_ms for item in items if item.error_kind not in _EXEC_KINDS)
                if (count - len(exec_failures)) > 0
                else None
            ),
            "mean_messages_sent": mean(item.messages_sent for item in items),
            "mean_bytes_sent": mean(item.bytes_sent for item in items),
            "mean_llm_calls": mean(item.llm_calls for item in items),
            "mean_total_tokens": mean(item.total_tokens for item in items),
            "mean_duration_ms": mean(item.duration_ms for item in items),
            "mean_broadcast_drops": mean(item.broadcast_drops for item in items),
            "objection_rate": mean(
                1.0 if item.objection_count > 0 else 0.0 for item in items
            ),
        }
    return report
