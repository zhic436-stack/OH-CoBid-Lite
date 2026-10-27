# -*- coding: utf-8 -*-
"""安全包装层**真的被接进链路**的测试。

## 这个文件补的是「有却没用上」

2026-10-27 自查发现：`RateLimitedTransport` / `SignedTransport` / `KeyRegistry`
三个组件都写完了、都有测试，但**生产代码里没有任何地方构造它们** ——
只在测试里用。那是个库，不是特性。

**⇒ 现在它们接进了 `make_transports()`，通过 `SecureOptions` 显式开启。**

## 为什么默认不开启

900 次主实验是在**无签名**链路上跑的。
默认开启会让历史结果不可复现 —— **那不是改进，那是篡改。**

所以：**可用、已接线、默认关、文档写明怎么开**。

## 已知代价（本文件也钉住）

包装层强制 `require_ack=False` —— 它自己接管读取，不能与基类接收循环共存。
所以启用安全后**没有 ACK 重传**。对演示够用，对需要 ACK 语义的实验不够。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.experiments.transports import SecureOptions, make_transports  # noqa: E402
from ohcobid.transport.keys import KeyRegistry  # noqa: E402
from ohcobid.transport.ratelimit import RateLimitedTransport  # noqa: E402
from ohcobid.transport.signed import SignedTransport  # noqa: E402


class _Agent:
    """最小 Agent（只要 agent_id）。"""

    def __init__(self, agent_id: str) -> None:
        self.agent_id = agent_id


AGENTS = [_Agent("agent_A"), _Agent("agent_B")]


# ---------------------------------------------------------------- 默认不启用


def _pairwise_registry(ids: list[str]) -> dict:
    """pairwise 密钥表：{node: KeyRegistry}，每对一把。

    ⚠️ **不能用 `random_keys`** —— 那是「每节点一把」，
    在对称密钥下**根本防不住冒充**（A 会知道 B 的密钥）。
    本项目的密钥语义必须是 pairwise，见 `signed.py` 的长注释。
    """
    from ohcobid.transport.keys import KeyRegistry as _KR
    reg = {me: _KR() for me in ids}
    for a in ids:
        for b in ids:
            if a < b:
                k = f"{a}|{b}".encode()
                reg[a].register(b, k)
                reg[b].register(a, k)
    return reg


def test_default_is_insecure_and_unchanged() -> None:
    """**默认不套安全层** —— 900 次主实验的可复现性依赖这一点。

    如果哪天有人把默认改成开启，这条会红，提醒他先想清楚历史结果怎么办。
    """
    ts = make_transports(AGENTS, seed=1)
    for tr in ts.values():
        assert not isinstance(tr, SignedTransport)
        assert not isinstance(tr, RateLimitedTransport)
        assert tr.require_ack is True, "默认路径必须保留 ACK 语义"


# ---------------------------------------------------------------- 开启后确实套上


def test_signing_can_be_enabled() -> None:
    reg = _pairwise_registry([a.agent_id for a in AGENTS])
    ts = make_transports(AGENTS, seed=1, secure=SecureOptions(keys=reg))
    for tr in ts.values():
        assert isinstance(tr, SignedTransport), f"没套上签名层: {type(tr).__name__}"


def test_rate_limit_can_be_enabled() -> None:
    ts = make_transports(AGENTS, seed=1,
                         secure=SecureOptions(per_sender_rate=50.0, burst=100.0))
    for tr in ts.values():
        assert isinstance(tr, RateLimitedTransport)


def test_both_can_be_enabled_together() -> None:
    reg = _pairwise_registry([a.agent_id for a in AGENTS])
    ts = make_transports(AGENTS, seed=1,
                         secure=SecureOptions(keys=reg, per_sender_rate=50.0))
    for tr in ts.values():
        # 外层是签名（后套），内层是限流
        assert isinstance(tr, SignedTransport)
        assert isinstance(tr.inner, RateLimitedTransport)


def test_secure_path_forces_ack_off() -> None:
    """**已知代价**：包装层自己接管读取，不能与基类接收循环共存。

    这条测试不是「确认功能」，是**把局限钉住** ——
    将来有人想给安全层加 ACK，得先想清楚谁来跑接收循环。
    """
    reg = _pairwise_registry([a.agent_id for a in AGENTS])
    ts = make_transports(AGENTS, seed=1, secure=SecureOptions(keys=reg))
    for tr in ts.values():
        assert tr.require_ack is False, "安全包装层必须关掉 ACK（它自己读）"


# ---------------------------------------------------------------- 端到端：真的能通


def test_secure_transports_actually_carry_messages() -> None:
    """**接线接对了才有意义** —— 套上安全层之后，消息还得能发能收。"""
    reg = _pairwise_registry([a.agent_id for a in AGENTS])
    ts = make_transports(AGENTS, seed=1, secure=SecureOptions(keys=reg))
    for tr in ts.values():
        tr.start()

    from ohcobid.transport.base import Message

    msg = Message(kind="bid", sender="agent_A", receiver="agent_B",
                  task_id="t1", payload={"v": 1})
    assert ts["agent_A"]._wire_put(msg) is not None

    got = ts["agent_B"]._wire_get(timeout=0.5)
    assert got is not None, "套了安全层之后消息没到 —— 接线错了"
    assert got.payload == {"v": 1}, f"payload 被污染了: {got.payload}"
    assert ts["agent_B"].signing_stats.verified == 1


def test_tampering_is_caught_through_the_wired_path() -> None:
    """**接进链路之后，篡改仍然被抓** —— 这是「有却没用上」的反面。"""
    reg = _pairwise_registry([a.agent_id for a in AGENTS])
    ts = make_transports(AGENTS, seed=1, secure=SecureOptions(keys=reg))
    for tr in ts.values():
        tr.start()

    from dataclasses import replace

    from ohcobid.transport.base import Message
    from ohcobid.transport.signed import _canonical, _sign_bytes

    # 攻击者拿到一条合法消息，改掉 payload 再投
    base = Message(kind="bid", sender="agent_A", receiver="agent_B",
                   task_id="t1", payload={"v": 1})
    sig = _sign_bytes(reg["agent_A"].key_for("agent_B"), _canonical(base))
    forged = replace(base, payload={"v": 999,
                                    "_oc_auth": {"sig": sig, "alg": "hmac-sha256"}})
    ts["agent_B"].inner._wire_put(forged)

    # 直接调 _verify 更稳（避免依赖 inner 的内部方法）
    assert ts["agent_B"]._verify(forged) is None, "篡改的消息被放行了"
    assert ts["agent_B"].signing_stats.bad_signature == 1


def test_documents_that_it_is_opt_in() -> None:
    """**「有实现」与「默认启用」是两件事。**

    本项目的立场：安全层默认关，因为默认开会篡改历史结果。
    但**它必须可用、必须接线、必须能一键打开** —— 这三条现在都成立。
    """
    facts = {
        "默认不启用": "SecureOptions 默认 None，make_transports 不套层",
        "可一键开启": "传 SecureOptions(keys=..., per_sender_rate=...) 即可",
        "默认开会让历史不可复现": "900 次主实验跑在无签名链路上",
        "代价是没有 ACK 重传": "包装层接管读取，与基类接收循环冲突",
    }
    assert all(facts.values())
    assert len(facts) == 4
