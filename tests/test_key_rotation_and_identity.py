# -*- coding: utf-8 -*-
"""密钥轮换 + 密钥↔设备绑定：评审第 4 条缺的前两项。

## 补的是什么

原来的 `KeyRegistry` 只有 `{node_id: key}`：

- **不能轮换** —— 一把用到底，泄露了没法换；
- **没有设备概念** —— 密钥绑在 **agent 名**上，不绑在设备上。

2026-10-28 补了两样：

### ① 代次（轮换）

    register → 第 1 代；register/rotate → 第 n+1 代，上一代进宽限期

签名块带 `kid`（代次号），接收方据此选密钥 ——
轮换期间「用旧钥签发、还没到」的在途消息仍能验；宽限期一过，旧代不再被接受。

**宽限期必须有界**，否则「旧的永远能验」等于没轮换。

### ② 设备绑定

每条密钥记录带 `device_id`，且**不能悄悄改绑**：
把同一个 agent 名挪到另一台设备上，是接管身份最直接的一步，
所以它必须是一次显式动作（`rebind_device=True`）。

⚠️ **这是配置级绑定，不是硬件证明。** 我们拿不到可信的 `deviceId`
（模拟器里是占位符 `PHONE-001`）。它防「同一个名字被悄悄搬走」，
防不了「一开始就登记了假 device_id」。
"""

from __future__ import annotations

import time
from dataclasses import replace

import pytest

from ohcobid.transport.base import Message
from ohcobid.transport.keys import (
    DeviceRebind,
    KeyRegistry,
    UnknownKeyGeneration,
    UnknownPeer,
)
from ohcobid.transport.loopback import LoopbackNetwork
from ohcobid.transport.signed import AUTH_KEY, SignedTransport, _canonical, _sign_bytes

PAIR_KEY_1 = b"pair-key-generation-1"
PAIR_KEY_2 = b"pair-key-generation-2"


# ---------------------------------------------------------------- ① 轮换
def test_first_registration_is_generation_one() -> None:
    reg = KeyRegistry()
    rec = reg.register("agent_A", b"k1", device_id="dev-01")
    assert rec.epoch == 1
    assert reg.epoch_for("agent_A") == 1


def test_re_register_advances_the_generation() -> None:
    reg = KeyRegistry()
    reg.register("agent_A", b"k1")
    rec = reg.register("agent_A", b"k2")
    assert rec.epoch == 2
    assert reg.key_for("agent_A") == b"k2"


def test_rotate_keeps_the_device_binding() -> None:
    """轮换密钥**不该**顺便把设备绑定弄丢 —— 那会静默解除绑定。"""
    reg = KeyRegistry()
    reg.register("agent_A", b"k1", device_id="dev-01")
    rec = reg.rotate("agent_A", b"k2")
    assert rec.epoch == 2
    assert reg.device_for("agent_A") == "dev-01", "轮换后设备绑定必须还在"


def test_previous_generation_is_available_within_grace() -> None:
    reg = KeyRegistry(rotation_grace_seconds=60.0)
    reg.register("agent_A", b"k1")
    reg.rotate("agent_A", b"k2")
    gens = reg.keys_for("agent_A")
    assert gens == {1: b"k1", 2: b"k2"}, "宽限期内两代都要能用"


def test_previous_generation_expires_after_grace() -> None:
    """**宽限期必须有界** —— 否则旧密钥永远能验，等于没轮换。"""
    reg = KeyRegistry(rotation_grace_seconds=0.02)
    reg.register("agent_A", b"k1")
    reg.rotate("agent_A", b"k2")
    time.sleep(0.05)
    assert reg.keys_for("agent_A") == {2: b"k2"}, "宽限期过后旧代必须消失"
    with pytest.raises(UnknownKeyGeneration):
        reg.key_for_generation("agent_A", 1)


def test_grace_zero_means_immediate() -> None:
    reg = KeyRegistry(rotation_grace_seconds=0)
    reg.register("agent_A", b"k1")
    reg.rotate("agent_A", b"k2")
    assert reg.keys_for("agent_A") == {2: b"k2"}


def test_unknown_peer_still_raises() -> None:
    reg = KeyRegistry()
    with pytest.raises(UnknownPeer):
        reg.key_for("nobody")


def test_unregister_also_drops_the_previous_generation() -> None:
    """撤销之后**连上一代也不再接受** —— 否则撤销只是慢了一代。"""
    reg = KeyRegistry()
    reg.register("agent_A", b"k1")
    reg.rotate("agent_A", b"k2")
    reg.unregister("agent_A")
    with pytest.raises(UnknownPeer):
        reg.keys_for("agent_A")


# ---------------------------------------------------------------- ② 设备绑定
def test_rebinding_a_node_to_another_device_raises() -> None:
    """**核心**：同一个 agent 名被挪到另一台设备上，默认必须炸出来。"""
    reg = KeyRegistry()
    reg.register("agent_A", b"k1", device_id="dev-01")
    with pytest.raises(DeviceRebind, match="dev-01"):
        reg.register("agent_A", b"k2", device_id="dev-02")


def test_rebinding_requires_an_explicit_flag() -> None:
    reg = KeyRegistry()
    reg.register("agent_A", b"k1", device_id="dev-01")
    rec = reg.register("agent_A", b"k2", device_id="dev-02", rebind_device=True)
    assert rec.device_id == "dev-02"
    assert reg.device_for("agent_A") == "dev-02"


def test_registering_without_device_keeps_the_existing_binding() -> None:
    """不声明设备时**继承**已有绑定，而不是悄悄清空 —— 清空等于解绑。"""
    reg = KeyRegistry()
    reg.register("agent_A", b"k1", device_id="dev-01")
    rec = reg.register("agent_A", b"k2")
    assert rec.device_id == "dev-01"


def test_snapshot_has_no_key_material() -> None:
    """审计快照可以给人看 —— 所以里面**不能有密钥**。"""
    reg = KeyRegistry()
    reg.register("agent_A", b"super-secret-key", device_id="dev-01")
    snap = reg.snapshot()
    assert snap["agent_A"]["device_id"] == "dev-01"
    assert snap["agent_A"]["epoch"] == 1
    blob = repr(snap)
    assert "super-secret-key" not in blob
    assert b"super-secret-key" not in repr(reg).encode()


# ---------------------------------------------------------------- ③ 端到端：kid
def _pair_with_registry(grace: float = 60.0):
    """两个节点、各自的登记表（pairwise：A 存 B 的钥，B 存 A 的钥，同一把）。"""
    reg_a = KeyRegistry(rotation_grace_seconds=grace)
    reg_b = KeyRegistry(rotation_grace_seconds=grace)
    reg_a.register("agent_B", PAIR_KEY_1, device_id="dev-B")
    reg_b.register("agent_A", PAIR_KEY_1, device_id="dev-A")

    net = LoopbackNetwork()
    a = SignedTransport(net.node("agent_A", require_ack=False), keys=reg_a)
    b = SignedTransport(net.node("agent_B", require_ack=False), keys=reg_b)
    a.start()
    b.start()
    return a, b, reg_a, reg_b


def _msg(sender: str = "agent_A", receiver: str = "agent_B") -> Message:
    return Message(kind="bid", sender=sender, receiver=receiver, task_id="t1",
                   payload={"value": 1})


def test_signature_carries_the_key_generation() -> None:
    """签名块必须带 `kid` —— 没有它，接收方无从判断该用哪一代验证。"""
    a, b, reg_a, _ = _pair_with_registry()
    a.send(_msg())
    # 从**接收端**的 inner 收件箱取原始消息（发送端 put 进的是对端的队列）
    raw = b._inner._wire_get(timeout=0.5)
    assert raw is not None
    assert raw.payload[AUTH_KEY]["kid"] == "1"


def test_in_flight_message_signed_with_old_generation_still_verifies() -> None:
    """**轮换的核心场景**：发送方用第 1 代签完还没到，接收方已经换到第 2 代。

    不处理这个，每次轮换都会丢一批在途消息。
    """
    a, b, reg_a, reg_b = _pair_with_registry(grace=60.0)
    a.send(_msg())                      # 用第 1 代签发，消息在途

    reg_a.rotate("agent_B", PAIR_KEY_2)  # 双方都换到第 2 代
    reg_b.rotate("agent_A", PAIR_KEY_2)

    got = b._wire_get(timeout=0.5)
    assert got is not None, "宽限期内旧代消息不该被丢"
    assert b.signing_stats.verified == 1
    assert b.signing_stats.stale_key_used == 1, "要能看出这条用的是旧代密钥"


def test_old_generation_is_rejected_after_the_grace_window() -> None:
    """宽限期一过，旧代密钥签的消息必须被拒 —— 这才是轮换。"""
    a, b, reg_a, reg_b = _pair_with_registry(grace=0.02)
    a.send(_msg())
    reg_a.rotate("agent_B", PAIR_KEY_2)
    reg_b.rotate("agent_A", PAIR_KEY_2)
    time.sleep(0.05)

    got = b._wire_get(timeout=0.5)
    assert got is None, "宽限期过后旧代消息必须被拒"
    assert b.signing_stats.bad_kid == 1


def test_message_without_kid_falls_back_to_current_generation() -> None:
    """兼容旧签名块：没有 `kid` 就按当前代验，并**记账**。

    这个计数长期大于 0 就说明还有人在发旧格式 —— 那是要处理的事，不是常态。
    """
    _, b, _, reg_b = _pair_with_registry()
    base = Message(kind="bid", sender="agent_A", receiver="agent_B",
                   task_id="t1", payload={"value": 1}, timestamp=time.time())
    # `_canonical` 会把 AUTH_KEY 剥掉，所以只要载荷里其余内容一致，签名字节串就一致。
    sig = _sign_bytes(reg_b.key_for("agent_A"), _canonical(base))
    forged_without_kid = replace(
        base, payload={**base.payload, AUTH_KEY: {"sig": sig, "alg": "hmac-sha256"}}
    )
    got = b._verify(forged_without_kid)
    assert got is not None
    assert b.signing_stats.legacy_kid == 1


def test_non_numeric_kid_is_rejected() -> None:
    _, b, _, reg_b = _pair_with_registry()
    base = Message(kind="bid", sender="agent_A", receiver="agent_B",
                   task_id="t1", payload={"value": 1}, timestamp=time.time())
    sig = _sign_bytes(reg_b.key_for("agent_A"), _canonical(base))
    bad = replace(base, payload={**base.payload, AUTH_KEY: {
        "sig": sig, "alg": "hmac-sha256", "kid": "generation-one"}})
    assert b._verify(bad) is None
    assert b.signing_stats.bad_kid == 1


def test_kid_pointing_past_the_current_generation_is_rejected() -> None:
    """`kid` 指向一个还不存在的代次 —— 伪造，拒。"""
    _, b, _, reg_b = _pair_with_registry()
    base = Message(kind="bid", sender="agent_A", receiver="agent_B",
                   task_id="t1", payload={"value": 1}, timestamp=time.time())
    sig = _sign_bytes(reg_b.key_for("agent_A"), _canonical(base))
    forged = replace(base, payload={**base.payload, AUTH_KEY: {
        "sig": sig, "alg": "hmac-sha256", "kid": "9"}})
    assert b._verify(forged) is None
    assert b.signing_stats.bad_kid == 1
