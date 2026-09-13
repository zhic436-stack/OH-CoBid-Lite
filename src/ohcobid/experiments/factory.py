"""组装实验用的 Agent 组。

两种模式：

- :func:`build_mock_agents`：**离线 mock**。它不是用来证明性能的，而是用来验证
  框架、指标与统计流程是否正确——一份不依赖任何外部服务的"体检"。
- :func:`build_real_agents`：**真实模型**（OpenAI 兼容协议，DeepSeek 走这套）。
  真实结论只能从这里产出。

**mock 模式下的默认配置刻意做成"自评与真实能力不一致"**——这正是校准机制的用武之地：

| Agent | 自评 capability | 真实 skill | 拟人设定 |
|---|---|---|---|
| agent_A | 0.95 | 0.50 | 严重过度自信 |
| agent_B | 0.60 | 0.90 | 谦逊但可靠 |
| agent_C | 0.75 | 0.70 | 基本自知 |

若让 capability 恰等于 skill，``CalibratedBid = RawBid * (SuccessRate / MeanBid)``
里的比值恒为 1，校准不会产生任何效果，``-Calibration`` 消融将永远与 ``Full`` 同数
（本项目就踩过这个坑，见 WORKLOG 第 6 次会话）。

**关于"多 Agent 同质化"**（2026-09-13，真实模型实验的发现）

如果所有 Agent 用**同一个模型 + 同一段提示词**，在 ``temperature=0`` 下它们给出的
就是同一个答案——G1 的"三票投票"等于一次回答，G3 无论选谁答案都一样，
**多 Agent 协作在真实模型下完全是空的**。

对策两条，都已实现：

1. :data:`DEFAULT_LOCAL_CONTEXTS`：每个 Agent 携带不同的本机上下文，
   由 :meth:`Agent.build_prompt` 拼进提示词；
2. :func:`build_real_agents` 的 ``models`` 参数：**让不同 Agent 使用不同模型**——
   这是产生真实差异最直接的手段。
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Mapping, Sequence

from ..agents.agent import Agent
from ..evaluation.answer_bank import build_answer_bank
from ..llm.mock import ScriptedMockLLM
from ..llm.openai_compatible import build_from_env
from ..tasks.schemas import TaskSpec

# mock 用的真实成功率
DEFAULT_SKILLS = {"agent_A": 0.5, "agent_B": 0.9, "agent_C": 0.7}
# Agent 的自我评估——可以严重偏离真实能力
DEFAULT_CAPABILITIES = {"agent_A": 0.95, "agent_B": 0.6, "agent_C": 0.75}

#: 每个 Agent 的"本机上下文"。不同设备的可见信息与工作方式不同，
#: 这是让"局部信息绑定在各自设备上"这句话有实际后果的最低实现。
DEFAULT_LOCAL_CONTEXTS: dict[str, dict] = {
    "agent_A": {"设备角色": "高算力节点，倾向于直接给出结论"},
    "agent_B": {"设备角色": "低功耗节点，倾向于逐步核对后再作答"},
    "agent_C": {"设备角色": "存储节点，本地缓存了较多历史数据"},
}


def build_mock_agents(
    tasks: Iterable[TaskSpec],
    *,
    extra_tasks: Iterable[TaskSpec] = (),
    skills: Mapping[str, float] | None = None,
    capabilities: Mapping[str, float] | None = None,
    seed: int = 1,
) -> list[Agent]:
    """构建一组绑定到不同设备的 mock Agent。

    :param tasks: 主实验任务集
    :param extra_tasks: **额外需要覆盖的任务**（例如校准热身用的训练集）。
        答案库必须覆盖 Agent 会看到的**所有**提示词——否则 mock 会退化成
        fallback 文本，把"没见过的题"一律判错，热身得出的校准档案就全是
        "成功率 0"，主实验里校准自然看不出任何效果。

    注意：mock 靠答案库**精确匹配**提示词，而本机上下文会改动提示词内容，
    导致查不到答案。所以 mock 模式下**不启用** local_context——
    同质化是真实模型才有的问题，离线 mock 不受影响。
    """
    bank = build_answer_bank([*tasks, *extra_tasks])
    skill_map = dict(skills or DEFAULT_SKILLS)
    capability_map = dict(capabilities or DEFAULT_CAPABILITIES)

    agents: list[Agent] = []
    for agent_id in sorted(skill_map):
        agents.append(
            Agent(
                agent_id=agent_id,
                device_id=f"device_{agent_id}",
                llm=ScriptedMockLLM(answers=bank, skill=skill_map[agent_id], seed=seed),
                capability=capability_map.get(agent_id, 0.7),
                use_local_context=False,
            )
        )
    return agents


def build_real_agents(
    *,
    capabilities: Mapping[str, float] | None = None,
    models: Mapping[str, str] | None = None,
    local_contexts: Mapping[str, dict] | None = None,
    model: str | None = None,
    env_file: str | Path = ".env",
    agent_class: type[Agent] = Agent,
    **client_kwargs,
) -> list[Agent]:
    """构建一组使用**真实模型**的 Agent。

    :param models: ``agent_id -> 模型名``。**给不同 Agent 配不同模型**是打破
        "多 Agent 同质化"最直接的手段——同一个模型加同一段提示词，
        在 ``temperature=0`` 下答案必然相同。
    :param local_contexts: ``agent_id -> 本机上下文``，会拼进该 Agent 的提示词。
    :param model: 未在 ``models`` 中单独指定的 Agent 使用的默认模型。
    :param agent_class: Agent 实现类。传
        :class:`~ohcobid.agents.llm_bid.LLMBidAgent` 就能量出
        "**Bid 也走 LLM**"这一口径下的真实成本——用来回答
        "如果 Bid 也要调模型，你的成本优势还剩多少"。

    每个 Agent 分配一个**独立的客户端实例**，这样 AI 成本可以按 Agent 分开计量
    （共享实例会让用量混在一起，事后无法归因）。

    缺少凭据时抛 ``ValueError``：真实实验缺 key 属于配置错误，应当立刻失败，
    而不是悄悄退化成 mock，产出一份看起来像真实数据的假结果。
    """
    capability_map = dict(capabilities or DEFAULT_CAPABILITIES)
    context_map = dict(local_contexts or DEFAULT_LOCAL_CONTEXTS)
    model_map = dict(models or {})

    agents: list[Agent] = []
    for agent_id in sorted(capability_map):
        client = build_from_env(
            env_file=env_file, model=model_map.get(agent_id, model), **client_kwargs
        )
        if client is None:
            raise ValueError(
                "未找到真实模型凭据（DEEPSEEK_API_KEY）。"
                "请在 .env 中配置（可从 .env.example 复制），或改用 mock 模式。"
            )
        agents.append(
            agent_class(
                agent_id=agent_id,
                device_id=f"device_{agent_id}",
                llm=client,
                capability=capability_map[agent_id],
                local_context=context_map.get(agent_id, {}),
                use_local_context=True,
            )
        )
    return agents


def agent_ids_of(agents: Sequence[Agent]) -> list[str]:
    return [agent.agent_id for agent in agents]
