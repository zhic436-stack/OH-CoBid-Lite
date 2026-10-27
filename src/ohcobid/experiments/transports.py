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
from dataclasses import dataclass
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


@dataclass(frozen=True)
class SecureOptions:
    """传输层安全的开关集合。**默认不启用**（见 `make_transports` 的 docstring）。

    三个组件各自独立，可以只开其中一部分：

        keys              消息签名 + 时间窗 + 重放去重（KeyRegistry）
        per_sender_rate   入站限流（每发送方每秒消息数）
        burst             限流桶容量（允许的瞬时突发）
        window_seconds    签名的时间窗

    为什么要做成独立开关：
      - 只测签名时不需要限流（限流会丢包，干扰别的断言）；
      - 只测限流时不需要密钥（省掉生成密钥的步骤）。
    """

    #: `{node_id: KeyRegistry}` —— **每个节点一份**，每份里放它与各对端的密钥。
    #: 为什么不是「一份共享注册表」：pairwise 语义下每个节点知道的密钥不同
    #: （A 知道 A↔B 与 A↔C，不知道 B↔C），一份共享表就等于人人知道所有 —— 那防不住冒充。
    keys: "Any" = None
    per_sender_rate: float = 0.0  # 0 = 不限流
    burst: float = 40.0
    window_seconds: float = 30.0


def make_transports(
    agents: Sequence[Agent],
    *,
    seed: int,
    latency_seconds: float = 0.0,
    drop_probability: float = 0.0,
    mode: str = "loopback",
    env_file: str | None = None,
    transport_config: str | Path | Mapping[str, Any] | None = None,
    secure: SecureOptions | None = None,
) -> dict[str, Transport]:
    """按 ``mode`` 为每个 Agent 建一个传输。

    :param mode: ``loopback`` 或 ``dsoftbus``。
    :param env_file: 读取设备侧配置的 .env 路径（仅 ``dsoftbus`` 用）。
    :param secure: **可选的传输层安全**（签名 + 入站限流）。
        **默认 None = 不启用** —— 这不是遗漏，是有意的：
        900 次主实验是在**无签名**链路上跑的，默认开启会让历史结果不可复现。

        要用就显式传：

            from ohcobid.transport.keys import KeyRegistry
            from ohcobid.experiments.transports import SecureOptions

            # ⚠️ 必须是 **pairwise**：`random_keys` 给的是「每节点一把」，
            # 那两种语义都防不住冒充（A 会知道 B 的密钥）。见 signed.py 的注释。
            ids = [a.agent_id for a in agents]
            reg = {me: KeyRegistry() for me in ids}
            for a in ids:
                for b in ids:
                    if a < b:
                        k = f"{a}|{b}".encode()
                        reg[a].register(b, k)
                        reg[b].register(a, k)
            ts = make_transports(agents, seed=1,
                                 secure=SecureOptions(keys=reg, per_sender_rate=50))

        **已知代价（必须说清）**：包装层强制 `require_ack=False`
        —— 它自己接管读取，不能与基类的接收循环共存。
        所以启用 `secure` 后**没有 ACK 重传**。
        对「签名 + 限流」的演示够用，对需要 ACK 语义的实验不够。
    """
    if mode not in TRANSPORT_MODES:
        raise ValueError(
            "未知传输模式 " + repr(mode) + "，可选：" + ", ".join(TRANSPORT_MODES)
        )

    def _maybe_secure(trs: dict[str, Transport]) -> dict[str, Transport]:
        """把安全包装层套上去。**默认不套**（见 docstring）。"""
        if secure is None:
            return trs
        from ..transport.ratelimit import RateLimitedTransport
        from ..transport.signed import SignedTransport

        out: dict[str, Transport] = {}
        #: 有没有**真的**套上任何一层。
        #:
        #: ⚠️ 2026-10-28 补的守卫：`SecureOptions()` 全默认时
        #: （`keys=None` 且 `per_sender_rate=0`）两个 `if` 都不进，
        #: 于是每个节点拿回的是**原始未加密传输** —— 而调用方传了 `SecureOptions`，
        #: 大概率以为自己被保护了。
        #:
        #: **「声明了安全但实际没启用」比「明确不启用」危险得多** ——
        #: 后者调用方知道自己没保护，前者会让人把不安全的东西当安全的用。
        #: 所以要显式不启用就传 `secure=None`；传了对象却一项都没生效，直接报错。
        wrapped_any = False
        for nid, tr in trs.items():
            wrapped: Transport = tr
            if secure.per_sender_rate:
                wrapped = RateLimitedTransport(
                    wrapped,
                    per_sender_rate=secure.per_sender_rate,
                    burst=secure.burst,
                )
                wrapped_any = True
            if secure.keys is not None:
                # secure.keys 是 {node_id: KeyRegistry}
                wrapped = SignedTransport(
                    wrapped,
                    keys=secure.keys[nid],
                    window_seconds=secure.window_seconds,
                )
                wrapped_any = True
            out[nid] = wrapped
        if not wrapped_any:
            raise TransportConfigError(
                "传了 SecureOptions，但**没有任何一项生效**"
                "（keys=None 且 per_sender_rate=0）。\n"
                "「声明了安全但实际没启用」比「明确不启用」危险得多 ——\n"
                "调用方会以为自己被保护了。要显式不启用，请传 secure=None。"
            )
        return out

    if mode == "loopback":
        network = LoopbackNetwork(
            seed=seed,
            latency_seconds=latency_seconds,
            drop_probability=drop_probability,
        )
        # 安全层需要 require_ack=False（它自己接管读取，不能与基类接收循环共存）
        ack = secure is None
        raw = {
            agent.agent_id: network.node(
                agent.agent_id, require_ack=ack,
                ack_timeout=1.0, max_retries=2,
            )
            for agent in agents
        }
        return _maybe_secure(raw)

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
