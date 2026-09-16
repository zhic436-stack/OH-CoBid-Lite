"""Agent 间传输的**选择接缝**。

原来这一步写死在 :mod:`ohcobid.experiments.runner` 里（直接 new 一个
``LoopbackNetwork``），于是设备侧的
:class:`~ohcobid.transport.dsoftbus.DSoftBusTransport` 虽然早就实现好了，
却**永远不会被实验用到**——跨设备实验缺的是这一根线，不是设备侧。

这里把它抽成一个显式开关：

* ``loopback``（默认）—— 进程内环回，全部离线测试走这条路；
* ``dsoftbus`` —— 经 TCP 网关连到设备侧 DSoftBus 桥，需要环境里配置
  ``OHCOBID_DSOFTBUS_HOST`` / ``OHCOBID_DSOFTBUS_PORT``。

**默认行为逐字节不变**：不传 ``mode`` 时构造出的传输与改动前完全一致。

选了 ``dsoftbus`` 但环境里没有设备配置时，这里**显式报错**而不是悄悄退回
环回——否则结果文件会看起来像跨设备实验，实际却是同进程环回，
这正是本项目最不能容忍的一类过头话。
"""

from __future__ import annotations

from typing import Sequence

from ..agents.agent import Agent
from ..transport.base import Transport
from ..transport.loopback import LoopbackNetwork

TRANSPORT_MODES: tuple[str, ...] = ("loopback", "dsoftbus")


class TransportModeUnavailable(RuntimeError):
    """选了设备侧传输，但当前环境里没有设备侧配置。"""


def make_transports(
    agents: Sequence[Agent],
    *,
    seed: int,
    latency_seconds: float = 0.0,
    drop_probability: float = 0.0,
    mode: str = "loopback",
    env_file: str | None = None,
) -> dict[str, Transport]:
    """按 ``mode`` 为每个 Agent 建一个传输。

    :param mode: ``loopback`` 或 ``dsoftbus``。
    :param env_file: 读取设备侧配置的 .env 路径（仅 ``dsoftbus`` 用）。
    """
    if mode not in TRANSPORT_MODES:
        raise ValueError(
            "未知传输模式 " + repr(mode) + "，可选：" + ", ".join(TRANSPORT_MODES)
        )

    if mode == "loopback":
        network = LoopbackNetwork(
            seed=seed,
            latency_seconds=latency_seconds,
            drop_probability=drop_probability,
        )
        return {
            agent.agent_id: network.node(
                agent.agent_id, ack_timeout=1.0, max_retries=2
            )
            for agent in agents
        }

    from ..transport.dsoftbus import DSoftBusTransport, build_gateway_from_env

    transports: dict[str, Transport] = {}
    missing: list[str] = []
    for agent in agents:
        gateway = build_gateway_from_env(node_id=agent.agent_id, env_file=env_file)
        if gateway is None:
            missing.append(agent.agent_id)
            continue
        transports[agent.agent_id] = DSoftBusTransport(
            agent.agent_id, gateway=gateway
        )

    if missing:
        for transport in transports.values():
            transport.stop()
        raise TransportModeUnavailable(
            "要求 dsoftbus 传输，但环境里没有设备侧配置（缺少 "
            "OHCOBID_DSOFTBUS_HOST）。**不会**退回环回，请先配置或改用 "
            "--transport loopback。"
            "未配置的节点：" + ", ".join(missing)
        )

    return transports
