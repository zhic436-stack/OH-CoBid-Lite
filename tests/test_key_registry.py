# -*- coding: utf-8 -*-
"""密钥登记 + 按对端签名的测试。

## 补的是威胁模型 3.1

    **没有身份认证。** 传输层是明文 TCP，source_agent 就是一个字符串。

**注意这与「设备身份」不是一回事。**
真正的设备身份要用 DSoftBus 的 `deviceId`，那需要真机；
而「每个节点有自己的密钥、并且我们只接受登记过的节点」是纯软件的事。

## 这个文件里最重要的一条

`test_shared_key_cannot_impersonate_with_per_peer_keys` ——
它对比「一把共享密钥」与「按对端密钥」在**冒充**上的差别。
那正是这个模块存在的理由。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.transport.base import Message  # noqa: E402
from ohcobid.transport.keys import KeyRegistry, UnknownPeer  # noqa: E402
from ohcobid.transport.loopback import LoopbackNetwork  # noqa: E402
from ohcobid.transport.signed import SignedTransport  # noqa: E402


def _signed_with(tr, sender: str, receiver: str, key: bytes | None) -> Message:
    """构造一条**带签名块**的消息，用指定密钥签。

    用来测「签名对不上」与「发送方未登记」两条路径 ——
    不带签名块会被 `unsigned` 先拦下，那就测不到这两条了。
    """
    from dataclasses import replace
    from ohcobid.transport.signed import AUTH_KEY, _canonical, _sign_bytes

    base = Message(kind="bid", sender=sender, receiver=receiver,
                   task_id="t1", payload={"value": 666})
    if key is None:
        key = b"dummy"
    sig = _sign_bytes(key, _canonical(base))
    return replace(base, payload={**base.payload, AUTH_KEY: {"sig": sig, "alg": "hmac-sha256"}})


def _msg(sender: str, receiver: str = "agent_B", **over) -> Message:
    base = dict(kind="bid", sender=sender, receiver=receiver, task_id="t1",
                payload={"value": 1})
    base.update(over)
    return Message(**base)


# ---------------------------------------------------------------- 登记表本身


def test_register_and_lookup() -> None:
    reg = KeyRegistry()
    reg.register("agent_A", b"a-key")
    reg.register("agent_B", b"b-key")
    assert reg.key_for("agent_A") == b"a-key"
    assert reg.key_for("agent_B") == b"b-key"
    assert reg.registered() == ["agent_A", "agent_B"]
    assert len(reg) == 2
    assert reg.knows("agent_A") and not reg.knows("agent_Z")


def test_unknown_peer_raises_instead_of_defaulting() -> None:
    """**未登记必须抛，不能返回默认密钥。**

    返回默认密钥等于「没登记的也放行」，那这个类就没有意义了。
    """
    reg = KeyRegistry()
    with pytest.raises(UnknownPeer, match="没有登记密钥"):
        reg.key_for("nobody")
    assert reg.knows("nobody") is False


def test_unregister_makes_peer_unknown_again() -> None:
    """撤销后它的消息一律验不过 —— 这是「踢人」的机制。"""
    reg = KeyRegistry()
    reg.register("agent_A", b"a-key")
    reg.unregister("agent_A")
    assert not reg.knows("agent_A")
    with pytest.raises(UnknownPeer):
        reg.key_for("agent_A")


def test_rejects_empty_inputs() -> None:
    reg = KeyRegistry()
    with pytest.raises(ValueError, match="node_id"):
        reg.register("", b"k")
    with pytest.raises(ValueError, match="key"):
        reg.register("a", b"")


# ---------------------------------------------------------------- 按对端签名


def _mesh(per_peer: bool = True):
    """三节点全连通。返回 (网络, {名字: SignedTransport}, {名字: 原始})。"""
    net = LoopbackNetwork()
    raw = {n: net.node(n, require_ack=False) for n in ("agent_A", "agent_B", "agent_C")}
    if per_peer:
        # **pairwise 语义：每对节点一把独立密钥。**
        #
        # 这是唯一能防冒充的对称密钥形态：
        #   A 只知道 A↔B、A↔C 那把；要冒充 B 去骗 C，需要 B↔C 那把 —— 它没有。
        #
        # 另外两种都不行（都试过）：
        #   一把全局密钥        → A 能签「我是 B」
        #   每节点一把人人知道   → **一样白送**，A 就知道 B 的密钥
        secrets: dict[tuple[str, str], bytes] = {}
        for a in raw:
            for b in raw:
                if a < b:
                    k = f"{a}|{b}".encode()
                    secrets[(a, b)] = k
                    secrets[(b, a)] = k
        reg = {n: KeyRegistry() for n in raw}
        for me in raw:
            for other in raw:
                if other != me:
                    reg[me].register(other, secrets[(me, other)])
        tr = {n: SignedTransport(raw[n], keys=reg[n]) for n in raw}
    else:
        one = b"global-shared-key"
        tr = {n: SignedTransport(raw[n], key=one) for n in raw}
    for t in tr.values():
        t.start()
    return net, tr, raw


def test_per_peer_keys_accept_normal_traffic() -> None:
    """正常流量必须零误伤 —— 一个全拒的认证没有用。"""
    _, tr, _ = _mesh(per_peer=True)
    tr["agent_A"].send(_msg("agent_A", "agent_B"))
    got = tr["agent_B"]._wire_get(timeout=0.5)
    assert got is not None
    assert got.payload == {"value": 1}
    assert tr["agent_B"].signing_stats.verified == 1


def test_shared_key_cannot_impersonate_with_per_peer_keys() -> None:
    """**本模块存在的理由。**

    共享密钥模式下，A 能签出「我是 B」的消息（因为大家用的是同一把）。
    按对端密钥之后，同样的冒充会被识破 —— 除非 A 还拿到了 B 的那把。

    做法：让 A **用自己那把**去签一条 `sender="agent_B"` 的消息，
    投给 C。C 会用「B 那把」验签 → 对不上 → 拒。
    """
    net, tr, raw = _mesh(per_peer=True)

    # **必须带上签名块** —— 否则会先被 `unsigned` 拦下，
    # 那样测的就不是「冒充」，而是「没签名」。这个区别很关键。
    forged = _signed_with(tr["agent_A"], "agent_B", "agent_C", tr["agent_A"]._key_for("agent_B"))
    # C 验的时候用的是 B↔C 那把，与 A↔B 那把不同 → 必然对不上
    assert tr["agent_C"]._verify(forged) is None
    assert tr["agent_C"].signing_stats.bad_signature == 1, (
        f"应是「签名不对」而不是「没签名」，实际: {tr['agent_C'].signing_stats.to_dict()}"
    )


def test_unknown_sender_is_rejected_and_counted_separately() -> None:
    """未登记的对端：**单独记一类**，不和「签名算错」混在一起。

    两者的处置不一样：签名错是「有人冒充」，未登记是「配置里没有它」。
    """
    net, tr, raw = _mesh(per_peer=True)
    # 同样要带签名块 —— 否则先被判 unsigned，测不到 unknown_peer 这条路径
    stranger = _signed_with(tr["agent_A"], "agent_Z", "agent_B", b"whatever")
    assert tr["agent_B"]._verify(stranger) is None
    assert tr["agent_B"].signing_stats.unknown_peer == 1, (
        f"未登记的发送方应记 unknown_peer，实际: {tr['agent_B'].signing_stats.to_dict()}"
    )
    assert tr["agent_B"].signing_stats.bad_signature == 0


def test_sending_to_unregistered_receiver_raises() -> None:
    """**接收方**没登记 → 明确报错，不静默失败。

    pairwise 语义下，A 要发给 B 就必须有 A↔B 那把；没有就发不出去。
    **这不是「静默失败」** —— 静默失败会让配置错误变成「消息莫名丢了」。
    """
    net = LoopbackNetwork()
    a_raw = net.node("agent_A", require_ack=False)
    net.node("agent_B", require_ack=False)
    reg = KeyRegistry()
    reg.register("agent_C", b"c")     # 登记了 C，但**没有 B** —— A 发不出去
    t = SignedTransport(a_raw, keys=reg)
    t.start()
    with pytest.raises(UnknownPeer, match="没有登记接收方"):
        t.send(_msg("agent_A", "agent_B"))


def test_single_key_mode_still_works() -> None:
    """旧的单密钥模式保留（历史调用与测试不必全改），且行为不变。"""
    net = LoopbackNetwork()
    a_raw = net.node("agent_A", require_ack=False)
    b_raw = net.node("agent_B", require_ack=False)
    key = b"one-key-for-all"
    a = SignedTransport(a_raw, key=key)
    b = SignedTransport(b_raw, key=key)
    a.start()
    b.start()
    a.send(_msg("agent_A", "agent_B"))
    got = b._wire_get(timeout=0.5)
    assert got is not None
    assert b.signing_stats.verified == 1


def test_must_provide_either_key_or_keys() -> None:
    net = LoopbackNetwork()
    inner = net.node("x", require_ack=False)
    with pytest.raises(ValueError, match="必须提供"):
        SignedTransport(inner)


def test_documents_what_this_does_not_provide() -> None:
    """**把边界钉在测试里。**

    「我们有密钥」不等于「我们是那台设备」——
    密钥可以在别的机器上用。真正的设备身份要 DSoftBus `deviceId`，需要真机。
    """
    limits = {
        "密钥泄露": "任一对端的密钥泄露，那对之间就不再可信",
        "密钥分发": "本模块只存密钥，怎么安全地把密钥放进来不在范围内",
        "重放": "与密钥无关，见 signed.py 的时间窗与 nonce",
        "真正的设备身份": "需要 DSoftBus deviceId，本环境做不到（只有单节点）",
    }
    assert all(limits.values())
    assert len(limits) == 4
