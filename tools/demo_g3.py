"""OH-CoBid 3 分钟演示：一个任务走完一次多 Agent 协商，并当场对比成本。

为什么需要它：实验结论（900 runs 主实验、Phase 2-A 180 runs）是给评委看的**表**，
而评委最容易问的是「你这个 Agent 到底怎么跑的」。这个脚本回答的就是那一问——
把一次协商的每一步摊开，并在同一个任务上给出 G3 与 Debate 的成本对照。

用法::

    python tools/demo_g3.py                  # 离线 mock，秒级，随时可跑
    python tools/demo_g3.py --real           # 真实模型（需 .env 凭据）
    python tools/demo_g3.py --task resource_002 --real

口径边界：本脚本是**单任务演示**，不是实验。任何数字都不得当作实验结论引用；
实验结论见 docs/results/PHASE2A-REPORT.md 与 results/statistics_report.json。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from ohcobid.experiments.__main__ import build_methods  # noqa: E402
from ohcobid.experiments.factory import build_mock_agents, build_real_agents  # noqa: E402
from ohcobid.experiments.runner import _run_once  # noqa: E402
from ohcobid.tasks import build_dataset, load_dataset  # noqa: E402

DEFAULT_TASKS = REPO_ROOT / "datasets" / "tasks_v1.json"
DEMO_METHODS = ("G3_ohcobid_full", "G2_debate")

#: 本次演示用的传输后端。**算法实验固定 loopback**（排除通信波动，只测协商机制本身）；
#: 跨设备后端是 DSoftBus 兼容栈，另由通信验证单独主张。
TRANSPORT_NOTE = (
    "loopback（同进程环回）—— 算法实验固定此口径；"
    "跨设备后端为 DSoftBus 兼容栈（另见 tag bridge-channel-v1.0-verified）"
)

#: 口径边界：先说清楚，避免被当成"跨设备演示"或"OH 真机演示"。
SCOPE_NOTE = (
    "运行环境 openEuler Embedded 22.03-LTS-SP4 + DSoftBus 3.1 兼容栈 + QEMU，"
    "不是 OpenHarmony 真机；本演示不主张跨设备"
)

LINE = "-" * 68


def rule(title: str) -> None:
    print()
    print(LINE)
    print(title)
    print(LINE)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OH-CoBid 单任务协商演示（非实验）")
    parser.add_argument("--task", default=None, help="任务 id，例如 math_001；缺省取第一个")
    parser.add_argument("--real", action="store_true", help="用真实模型（需 .env 凭据）")
    parser.add_argument("--model", default=None, help="覆盖模型名（默认取 .env）")
    parser.add_argument("--env-file", default=str(REPO_ROOT / ".env"))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--warmup-epochs", type=int, default=0, help="校准热身轮数（演示默认 0）")
    parser.add_argument("--tasks", default=str(DEFAULT_TASKS))
    args = parser.parse_args(argv)

    tasks_path = Path(args.tasks)
    tasks = load_dataset(tasks_path) if tasks_path.exists() else build_dataset()

    if args.task:
        matched = [t for t in tasks if t.task_id == args.task]
        if not matched:
            print("找不到任务 " + args.task + "；可选：" + ", ".join(t.task_id for t in tasks[:8]) + " ...")
            return 2
        task = matched[0]
    else:
        task = tasks[0]

    rule("[1/4] 任务（评委视角：这就是系统收到的一次请求）")
    print("  task_id  : " + task.task_id)
    print("  category : " + task.category)
    print("  prompt   : " + task.prompt)

    if args.real:
        agents = build_real_agents(model=args.model, env_file=args.env_file)
        mode = "真实模型"
    else:
        agents = build_mock_agents(tasks)
        mode = "离线 mock"

    rule("[2/4] Agent 与设备的绑定（每个 Agent 归属一台设备，不是同进程里的线程）")
    print("  " + "设备".ljust(16) + "Agent".ljust(10) + "能力值".ljust(10) + "冷启动")
    print("  " + "-" * 50)
    for agent in agents:
        print("  " + str(agent.device_id).ljust(16)
              + str(agent.agent_id).ljust(10)
              + ("%.2f" % agent.capability).ljust(10)
              + str(agent.profile.is_cold_start))
    print()
    print("  Transport 传输后端 = " + TRANSPORT_NOTE)
    print("  口径边界 = " + SCOPE_NOTE)

    if args.warmup_epochs > 0:
        from ohcobid.experiments.runner import warmup_calibration

        warmup_calibration(
            method=build_methods(with_ablation=False)[3],
            tasks=build_dataset(instances_per_template=3, seed=20260914),
            agents=agents,
            epochs=args.warmup_epochs,
            env_file=args.env_file,
        )

    methods = {m.name: m for m in build_methods(with_ablation=False)}
    results = {}

    for index, name in enumerate(DEMO_METHODS):
        method = methods[name]
        if index == 0:
            rule("[3/4] G3 协商过程（逐步展开：Bid -> 打分 -> 分配 -> 互检 -> 出答案）")
        else:
            rule("[4/4] 同一个任务，换成自然语言辩论（G2 Debate）做对照")
        metrics, result = _run_once(method, task, agents, args.seed, env_file=args.env_file)
        for step in result.trace:
            print("  " + step)
        print("  " + LINE[:40])
        print("  决策=" + str(result.decision)
              + "  选中=" + str(result.selected_agent)
              + "  答案=" + str(result.answer_text)[:60])
        print("  判定=" + ("正确" if metrics.correct else "错误（" + str(metrics.error_kind) + "）"))
        print("  本次消耗：LLM 调用 " + str(metrics.llm_calls)
              + " 次 / tokens " + str(metrics.total_tokens)
              + " / 协商消息 " + str(metrics.messages_sent)
              + " 条 / 字节 " + str(metrics.bytes_sent))
        results[name] = metrics

    rule("本次对照（单任务演示，不是实验结论）")
    print("  " + "方法".ljust(20) + "LLM调用".rjust(8) + "tokens".rjust(9)
          + "协商消息".rjust(10) + "字节".rjust(8))
    for name, m in results.items():
        print("  " + name.ljust(20) + str(m.llm_calls).rjust(8) + str(m.total_tokens).rjust(9)
              + str(m.messages_sent).rjust(10) + str(m.bytes_sent).rjust(8))
    g3 = results.get("G3_ohcobid_full")
    debate = results.get("G2_debate")
    if g3 and debate:
        print()
        print("  LLM 调用：G3 " + str(g3.llm_calls) + " vs Debate " + str(debate.llm_calls)
              + "（差 " + str(g3.llm_calls - debate.llm_calls) + "）")
        print("  tokens  ：G3 " + str(g3.total_tokens) + " vs Debate " + str(debate.total_tokens)
              + "（差 " + str(g3.total_tokens - debate.total_tokens) + "）")
        print("  协商消息：G3 " + str(g3.messages_sent) + " vs Debate " + str(debate.messages_sent)
              + "  <- OH-CoBid 优化的是昂贵的大模型调用，不是消息条数")
    print()
    print("  为什么这属于 OpenHarmony 系统创新赛道：")
    print("    OpenHarmony 提供分布式设备基础设施 → 多设备上的 Agent 形成协作网络")
    print("    → 本项目研究这种环境下如何降低 Agent 协商成本（LLM 调用与 token）")
    print("    即：DSoftBus 是基础设施，创新在 Agent 协商机制本身。")
    print()
    print("  运行模式：" + mode + "。演示数字不得当作实验结论；")
    print("  实验结论见 docs/results/PHASE2A-REPORT.md 与 results/statistics_report.json。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
