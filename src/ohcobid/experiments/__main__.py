"""命令行入口：跑一次完整的对照实验。

用法（在项目根目录下）：

    PYTHONPATH=src python -m ohcobid.experiments --seeds 0 --name e2e

四组正式方法：**G0** Single / **G1** Independent / **G2** Debate / **G3** OH-CoBid Lite，
外加两个消融变体。

**两阶段校准**：默认先在训练任务上热身（``--warmup-epochs``，默认 2 轮）积累各
Agent 的校准档案，随后**冻结档案**跑主实验（``reset_profiles=False``）。
用 ``--warmup-epochs 0`` 可关闭热身——此时档案全为 neutral，等价于没有校准。

两个必须注意的点：

1. 主实验**始终**冻结档案。若主实验期间每任务清零，热身就白做了，
   ``-Calibration`` 消融也会与 ``Full`` 完全同数；
2. **答案库必须同时覆盖热身集与测试集**（见 ``extra_tasks``）。曾因遗漏这一点，
   热身时所有训练题都查不到答案、被一律判错，校准档案全是 success_rate = 0，
   主实验里校准自然看不出任何效果。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..agents import Agent, LLMBidAgent
from ..baselines import (
    FULL,
    CoBidMethod,
    DebateMethod,
    IndependentMultiAgentMethod,
    SingleAgentMethod,
    cobid_variants,
)
from ..evaluation import compare_to_baseline
from ..protocol import ExplorationPolicy
from ..tasks import build_dataset, load_dataset
from .factory import build_mock_agents, build_real_agents
from .runner import run_experiment, warmup_calibration

DEFAULT_TASKS = "datasets/tasks_v1.json"
# 热身集使用与测试集不同的 seed，避免训练/测试任务重叠
WARMUP_SEED = 20260914


def build_methods(
    *, with_ablation: bool = True, debate_rounds: int = 1, exploration=None
) -> list:
    """四组正式方法 + 可选的两个消融变体。"""
    variants = cobid_variants(exploration=exploration)
    methods = [
        SingleAgentMethod(),
        IndependentMultiAgentMethod(),
        DebateMethod(rounds=debate_rounds),
        variants[0],
    ]
    if with_ablation:
        methods.extend(variants[1:])
    return methods


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OH-CoBid Lite 对照实验")
    parser.add_argument("--name", default="e2e", help="实验名（决定输出文件名）")
    parser.add_argument(
        "--transport",
        default="loopback",
        choices=["loopback", "dsoftbus"],
        help="Agent 间传输：loopback=同进程环回（默认）；dsoftbus=经设备侧桥（需 OHCOBID_DSOFTBUS_HOST）",
    )
    parser.add_argument(
        "--frozen",
        default=None,
        help="W3 冻结配置路径；给了就校验，不一致直接拒绝启动",
    )
    parser.add_argument("--tasks", default=DEFAULT_TASKS, help="测试任务集 JSON 路径")
    parser.add_argument("--seeds", default="0", help="逗号分隔的 seed 列表，如 0,1,2")
    parser.add_argument("--output-dir", default="results")
    parser.add_argument("--trace-dir", default="logs")
    parser.add_argument(
        "--no-ablation", action="store_true", help="跳过消融（只跑四组正式方法）"
    )
    parser.add_argument(
        "--no-debate", action="store_true", help="跳过 G2 Debate（它最耗时）"
    )
    parser.add_argument(
        "--debate-rounds",
        type=int,
        default=1,
        help="G2 Debate 的讨论轮数。**默认 1，即 6 calls/task —— 这正是方案第十九节 "
        "profile 的对齐值**（3 个 Agent × (1 次初始 + 1 轮) = 6）。H2 成立与否取决于它："
        "1 轮时 G3 的消息数反而更多（4.27 vs 3.0），≥2 轮时 G3 才更低。",
    )
    parser.add_argument(
        "--warmup-epochs", type=int, default=2, help="校准热身轮数（0 表示不热身）"
    )
    parser.add_argument(
        "--warmup-instances", type=int, default=5, help="每类模板的热身实例数"
    )
    parser.add_argument(
        "--real",
        action="store_true",
        help="使用真实模型（需先在 .env 配置凭据；调用慢，务必配小规模任务集）",
    )
    parser.add_argument("--model", default=None, help="覆盖模型名（默认取 .env 配置）")
    parser.add_argument("--env-file", default=".env", help="凭据文件路径")
    parser.add_argument(
        "--transport-config",
        default=None,
        help="L4 每 Agent 网关 JSON；dsoftbus 下优先于 OHCOBID_DSOFTBUS_HOST/PORT。",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="只跑前 N 个任务（真实模型调用慢，用它控制规模；0 表示全部）",
    )
    parser.add_argument(
        "--agent-models",
        default="",
        help="按 Agent 指定模型，逗号分隔，如 agent_A=deepseek-chat,agent_B=deepseek-reasoner。"
        "不同模型是打破多 Agent 同质化最直接的手段",
    )
    parser.add_argument(
        "--no-exploration", action="store_true", help="关闭探索配额（对照实验用）"
    )
    parser.add_argument(
        "--explore-cold-start",
        action="store_true",
        help="让探索配额覆盖所有 cold start（history < min_history）的 Agent，"
        "而不只是『恰好零历史』的 Agent。默认关闭，以保持既有实验可复现。"
        "背景：默认策略留下一个死锁——Agent 被热身刷出 1 次历史后，"
        "既够不到校准门槛、又不再是零历史，于是永远轮不到它",
    )
    parser.add_argument(
        "--llm-bid",
        action="store_true",
        help="Bid 也走 LLM（用 LLMBidAgent）：量出'Bid 调模型'口径下的真实成本。"
        "默认关闭——Bid 由程序按 capability 生成，这正是 G3 成本优势的来源",
    )
    args = parser.parse_args(argv)

    tasks_path = Path(args.tasks)
    tasks = load_dataset(tasks_path) if tasks_path.exists() else build_dataset()
    if args.limit > 0:
        tasks = tasks[: args.limit]
    seeds = [int(part) for part in args.seeds.split(",") if part.strip()]

    train_tasks = (
        build_dataset(instances_per_template=args.warmup_instances, seed=WARMUP_SEED)
        if args.warmup_epochs > 0
        else []
    )
    if args.real:
        # 真实模型：不存在"给定能力"，只保留 Agent 的自评 capability，
        # 校准机制正是用来揭穿自评与真实表现的差距
        agents = build_real_agents(
            model=args.model,
            env_file=args.env_file,
            models=_parse_agent_models(args.agent_models) or None,
            # --llm-bid 时改用 LLMBidAgent：Bid 也走模型，用来量那个口径的成本
            agent_class=LLMBidAgent if args.llm_bid else Agent,
        )
    else:
        # 答案库必须覆盖测试集 + 热身集，否则热身的训练题会一律判错
        agents = build_mock_agents(tasks, extra_tasks=train_tasks)

    if args.no_exploration:
        exploration = ExplorationPolicy(enabled=False)
    else:
        # zero_history_only=True 会漏掉"被热身刷出 1 次历史"的 Agent：
        # 它们既够不到校准的 min_history 门槛、又不再是零历史，于是被永久锁死
        # （真实模型实验中表现为"60/60 次全选同一个 Agent"）。
        exploration = ExplorationPolicy(zero_history_only=not args.explore_cold_start)
    methods = build_methods(
        with_ablation=not args.no_ablation,
        debate_rounds=args.debate_rounds,
        exploration=exploration,
    )
    if args.no_debate:
        methods = [method for method in methods if not isinstance(method, DebateMethod)]

    if args.frozen:
        from .frozen import (
            FrozenConfigError,
            FrozenViolation,
            load_frozen,
            verify_frozen,
        )

        # W3 纪律的可执行版本：不一致就拒绝启动，而不是「跑完再说」。
        try:
            frozen = load_frozen(args.frozen)
            frozen_report = verify_frozen(
                frozen,
                dataset_path=tasks_path,
                tasks=tasks,
                seeds=seeds,
                debate_rounds=args.debate_rounds,
                methods=[method.name for method in methods],
                model=args.model,
            )
        except (FrozenConfigError, FrozenViolation) as exc:
            print("冻结校验失败：" + str(exc))
            return 2
        print(
            "冻结配置 "
            + str(frozen.get("name"))
            + " 校验通过；config_sha256="
            + str(frozen.get("_config_sha256"))
        )
        for item in frozen_report["verified"]:
            print("  [已校验] " + str(item["field"]))
        for item in frozen_report["declared_only"]:
            print(
                "  [声明·未校验] "
                + str(item["field"])
                + " = "
                + json.dumps(item["value"], ensure_ascii=False)
            )

    if train_tasks:
        snapshot = warmup_calibration(
            # 热身必须遵循**同一套**探索策略。否则 --no-exploration 只影响主实验，
            # 而档案早已被探索改动过——对照组就失去意义。
            # （这个坑刚踩过：开着/关着探索的两个实验，收尾时档案一模一样。）
            method=CoBidMethod(exploration=exploration),
            tasks=train_tasks,
            agents=agents,
            seed=1,
            epochs=args.warmup_epochs,
            transport_mode=args.transport,
            env_file=args.env_file,
            transport_config=args.transport_config,
        )
        print(
            f"校准档案（热身 {args.warmup_epochs} 轮 × {len(train_tasks)} 个训练任务）："
        )
        print(json.dumps(snapshot, ensure_ascii=False, indent=2))

    report = run_experiment(
        name=args.name,
        methods=methods,
        tasks=tasks,
        agents=agents,
        seeds=seeds,
        output_dir=args.output_dir,
        trace_dir=args.trace_dir,
        reset_profiles=False,  # 主实验冻结校准档案
        transport_mode=args.transport,
        env_file=args.env_file,
        transport_config=args.transport_config,
    )

    print(f"实验 {report.name}：{report.runs} 次运行，{len(report.methods)} 个方法")
    print(json.dumps(report.summary, ensure_ascii=False, indent=2))

    _print_comparisons(report, seeds)
    return 0


def _parse_agent_models(text: str) -> dict[str, str]:
    """解析 ``agent_A=model`` 形式的映射；空串返回空字典。"""
    mapping: dict[str, str] = {}
    for item in text.split(","):
        if "=" not in item:
            continue
        agent_id, _, model_name = item.partition("=")
        if agent_id.strip() and model_name.strip():
            mapping[agent_id.strip()] = model_name.strip()
    return mapping


def _print_comparisons(report, seeds: list[int]) -> None:
    """打印 G3 Full 与各基线的配对比较。

    没有多个 seed 时直接跳过——方案第十八节要求"先在 task 层聚合"，
    单 seed 下每个 task 只有一个观测，做区间估计没有意义。
    """
    if len(seeds) < 2:
        print(
            f"\n[统计] 当前仅 {len(seeds)} 个 seed，跳过检验（task 层聚合需要多个 seed）"
        )
        return

    baselines = [name for name in report.methods if name != FULL]
    # 顺序：质量 → 错误可见性 → AI 成本 → 通信成本。
    # bytes_sent 必须在内——H2 讲的是"通信开销"，只看消息条数支撑不起结论。
    for metric in (
        "correct",
        "undetected_error",
        "total_tokens",
        "messages_sent",
        "bytes_sent",
    ):
        try:
            comparisons = compare_to_baseline(
                report.metrics, treatment=FULL, baselines=baselines, metric=metric
            )
        except ValueError:
            continue
        if not comparisons:
            continue
        print(f"\n[统计] {FULL} vs 基线 —— 指标 {metric}（Bonferroni 校正）")
        for item in comparisons:
            verdict = "显著" if item.significant else "不显著"
            print(
                f"  vs {item.baseline:<30} 差值 {item.mean_diff:+.4f} "
                f"CI[{item.ci_low:+.4f}, {item.ci_high:+.4f}] "
                f"alpha={item.alpha:.4f} → {verdict}"
            )


if __name__ == "__main__":
    raise SystemExit(main())
