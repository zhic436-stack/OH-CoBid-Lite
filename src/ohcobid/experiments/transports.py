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

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..agents.agent import Agent
from ..transport.base import Transport
from ..transport.loopback import LoopbackNetwork

TRANSPORT_MODES: tuple[str, ...] = ("loopback", "dsoftbus")


class TransportModeUnavailable(RuntimeError):
    """选了设备侧传输，但当前环境里没有设备侧配置。"""


class TransportConfigError(ValueError):
    """每 Agent DSoftBus 端点配置的格式或覆盖范围不正确。"""


def load_transport_config(
    source: str | Path | Mapping[str, Any], agents: Sequence[Agent]
) -> dict[str, dict[str, Any]]:
    """读取 L4 传输配置，并要求它恰好覆盖本轮 Agent。

    该配置取代全局 ``OHCOBID_DSOFTBUS_HOST/PORT``，从而让一个实验中的
    Agent 能稳定连接到不同设备网关。全局环境变量仍为旧命令兼容保留。
    """
    if isinstance(source, (str, Path)):
        try:
            raw = json.loads(Path(source).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise TransportConfigError("无法读取 transport config: " + str(exc)) from exc
    else:
        raw = dict(source)
    if raw.get("schema_version") != 1 or not isinstance(raw.get("agents"), dict):
        raise TransportConfigError("transport config 必须包含 schema_version=1 和 agents 对象")
    entries = raw["agents"]
    expected = {agent.agent_id for agent in agents}
    actual = set(entries)
    if actual != expected:
        raise TransportConfigError(
            "transport config 的 Agent 必须与本轮完全一致；缺少="
            + ",".join(sorted(expected - actual))
            + " 多出="
            + ",".join(sorted(actual - expected))
        )
    normalized: dict[str, dict[str, Any]] = {}
    for agent_id in sorted(expected):
        entry = entries[agent_id]
        if not isinstance(entry, dict):
            raise TransportConfigError(agent_id + " 的端点必须是对象")
        host = entry.get("host")
        port = entry.get("port")
        if not isinstance(host, str) or not host:
            raise TransportConfigError(agent_id + " 缺少 host")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise TransportConfigError(agent_id + " 的 port 必须在 1..65535")
        normalized[agent_id] = {"host": host, "port": port}
    return normalized


def make_transports(
    agents: Sequence[Agent],
    *,
    seed: int,
    latency_seconds: float = 0.0,
    drop_probability: float = 0.0,
    mode: str = "loopback",
    env_file: str | None = None,
    transport_config: str | Path | Mapping[str, Any] | None = None,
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

    from ..transport.dsoftbus import (
        DSoftBusTransport,
        GatewayUnavailable,
        TcpGatewayClient,
        build_gateway_from_env,
    )

    transports: dict[str, Transport] = {}
    missing: list[str] = []
    endpoints = load_transport_config(transport_config, agents) if transport_config else None
    for agent in agents:
        if endpoints is not None:
            endpoint = endpoints[agent.agent_id]
            gateway = TcpGatewayClient(
                node_id=agent.agent_id, host=endpoint["host"], port=endpoint["port"]
            )
        else:
            gateway = build_gateway_from_env(node_id=agent.agent_id, env_file=env_file)
        if gateway is None:
            missing.append(agent.agent_id)
            continue
        try:
            gateway.connect()
        except GatewayUnavailable as exc:
            for transport in transports.values():
                transport.stop()
            raise TransportModeUnavailable(
                "无法连接 dsoftbus 网关（不会退回 loopback）：" + str(exc)
            ) from exc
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
