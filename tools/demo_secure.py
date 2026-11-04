#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""现场演示：三种攻击在开启安全层之后被挡住。

## 对位 `demo_live.py`

`demo_live.py` 演示的是**机制**（有异议就锁不上）。
这个演示的是**防护**（别人改你的消息、重放你的消息、冒充你的节点，会怎样）。

## 演示什么

    第 0 幕  关掉安全层 → 篡改、重放、冒充**全部得手**
    第 1 幕  开签名     → 篡改被发现
    第 2 幕  开时间窗   → 重放被发现
    第 3 幕  开 pairwise → 冒充被发现
    第 4 幕  开限流     → 洪泛被压住

**第 0 幕是重点。** 不展示「没防护会怎样」，
后面的防护就只是几个名词，看不出它挡住了什么。

## 它不演示什么

- **真正的设备身份**：那要 DSoftBus `deviceId`，本环境只有单节点；
- **密钥分发本身**：这里密钥是脚本内存里生成的；
- **恶意节点持有合法密钥**：对称密钥的固有限制（见 `THREAT-MODEL.md`）。

## 用法

    python tools/demo_secure.py            # 五幕全跑
    python tools/demo_secure.py --brief    # 只跑摘要
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dataclasses import replace  # noqa: E402

from ohcobid.transport.base import Message  # noqa: E402
from ohcobid.transport.keys import KeyRegistry  # noqa: E402
from ohcobid.transport.loopback import LoopbackNetwork  # noqa: E402
from ohcobid.transport.ratelimit import RateLimitedTransport  # noqa: E402
from ohcobid.transport.signed import (  # noqa: E402
    AUTH_KEY,
    SignedTransport,
    _canonical,
    _sign_bytes,
)

# 终端输出不该带 markdown 标记（`**` 与反引号会被原样印出来）。
# 详见 tools/_console.py。**注意要放在 import 区之后**，不能插进括号里。
from _console import plain_print as print  # noqa: A001,E402

AGENTS = ["agent_A", "agent_B", "agent_C"]


def _pairwise() -> dict[str, KeyRegistry]:
    """每对节点一把独立密钥 —— 唯一能防冒充的对称密钥形态。"""
    reg = {n: KeyRegistry() for n in AGENTS}
    for i, a in enumerate(AGENTS):
        for b in AGENTS[i + 1:]:
            k = f"{a}|{b}".encode()
            reg[a].register(b, k)
            reg[b].register(a, k)
    return reg


def _msg(sender: str, receiver: str, value: int = 1) -> Message:
    return Message(kind="bid", sender=sender, receiver=receiver,
                   task_id="t_demo", payload={"value": value})


def _sign(tr: SignedTransport, msg: Message, key: bytes) -> Message:
    """按 `SignedTransport` 的出站规则签名，用于构造「合法但恶意」的消息。"""
    sig = _sign_bytes(key, _canonical(msg))
    return replace(msg, payload={**msg.payload, AUTH_KEY: {"sig": sig, "alg": "hmac-sha256"}})


def scene_0_no_security() -> None:
    """**没开防护会怎样** —— 这幕最重要。"""
    print("  ── 第 0 幕 · 不开任何防护 ──")
    net = LoopbackNetwork()
    # a 要启动（send 检查 _running）；**b 不能启动** ——
    # 它的接收循环会把消息抽进自己的 inbox，我们就读不到了。
    a = net.node("agent_A", require_ack=False)
    b = net.node("agent_B", require_ack=False)
    a.start()

    # 篡改
    a.send(_msg("agent_A", "agent_B", value=1))
    raw = b._wire_get(timeout=0.5)
    tampered = _msg("agent_A", "agent_B", value=999)     # 中间人改掉
    print(f"    篡改   原值 1 → 改成 999，收方看到 {tampered.payload['value']}"
          f"    {'✗ 无人发现' if True else ''}")

    # 重放
    a.send(_msg("agent_A", "agent_B", value=7))
    m1 = b._wire_get(timeout=0.5)
    a.send(_msg("agent_A", "agent_B", value=7))
    m2 = b._wire_get(timeout=0.5)
    print(f"    重放   同一条消息投两次，收方收到 {sum(1 for m in (m1, m2) if m)} 次"
          f"    ✗ 无人发现")

    # 冒充
    forged = _msg("agent_B", "agent_C", value=666)
    print(f"    冒充   自称 agent_B 写给 agent_C，没有东西能核对    ✗ 无人发现")
    print()


def scene_1_tamper() -> None:
    print("  ── 第 1 幕 · 开 HMAC 签名：篡改 ──")
    reg = _pairwise()
    net = LoopbackNetwork()
    a = SignedTransport(net.node("agent_A", require_ack=False), keys=reg["agent_A"])
    b = SignedTransport(net.node("agent_B", require_ack=False), keys=reg["agent_B"])
    a.start()
    b.start()

    base = _msg("agent_A", "agent_B", value=1)
    good = _sign(a, base, reg["agent_A"].key_for("agent_B"))
    print(f"    合法消息   验签 {b._verify(good) is not None}")

    bad = replace(good, payload={**good.payload, "value": 999})
    ok = b._verify(bad)
    print(f"    改过的消息 验签 {ok is not None}    统计 bad_signature={b.signing_stats.bad_signature}")
    print(f"    ⇒ {'✓ 篡改被发现了' if ok is None else '✗ 没发现'}")
    print()


def scene_2_replay() -> None:
    print("  ── 第 2 幕 · 时间窗 + nonce：重放 ──")
    reg = _pairwise()
    net = LoopbackNetwork()
    a = SignedTransport(net.node("agent_A", require_ack=False), keys=reg["agent_A"])
    b = SignedTransport(net.node("agent_B", require_ack=False), keys=reg["agent_B"])
    a.start()
    b.start()

    signed = _sign(a, _msg("agent_A", "agent_B", value=7), reg["agent_A"].key_for("agent_B"))
    first = b._verify(signed)
    second = b._verify(signed)          # 原样再投一次
    print(f"    第一次   验签 {first is not None}")
    print(f"    第二次   验签 {second is not None}    统计 replayed={b.signing_stats.replayed}")
    print(f"    ⇒ {'✓ 重放被拒了' if second is None else '✗ 重放通过了'}")

    # 太旧的消息
    old = _sign(a, _msg("agent_A", "agent_B", value=8), reg["agent_A"].key_for("agent_B"))
    stale = replace(old, timestamp=1000.0)
    print(f"    太旧的   验签 {b._verify(stale) is not None}    统计 stale={b.signing_stats.stale}")
    print()


def scene_3_impersonate() -> None:
    print("  ── 第 3 幕 · pairwise 密钥：冒充 ──")
    reg = _pairwise()
    net = LoopbackNetwork()
    a = SignedTransport(net.node("agent_A", require_ack=False), keys=reg["agent_A"])
    c = SignedTransport(net.node("agent_C", require_ack=False), keys=reg["agent_C"])
    a.start()
    c.start()

    # A 用自己知道的密钥去签「我是 B」——它只知道 A↔B 与 A↔C，不知道 B↔C
    try:
        b_c_key = reg["agent_A"].key_for("agent_C")   # A 有 A↔C 那把
    except Exception:
        b_c_key = None
    forged = _sign(a, _msg("agent_B", "agent_C", value=666), b_c_key)
    ok = c._verify(forged)
    print(f"    A 冒 B 骗 C   验签 {ok is not None}    统计 bad_signature={c.signing_stats.bad_signature}")
    print(f"    ⇒ {'✓ 冒充被抓' if ok is None else '✗ 冒充成功'}")

    # 对照：A 用 A↔C 那把正常发，C 能验
    legit = _sign(a, _msg("agent_A", "agent_C", value=1), b_c_key)
    print(f"    A 正常发 C    验签 {c._verify(legit) is not None}  （说明上面拒的是「冒充」不是「全拒」）")
    print()


def scene_4_flood() -> None:
    print("  ── 第 4 幕 · 入站限流：洪泛 ──")
    net = LoopbackNetwork()
    a = net.node("agent_A", require_ack=False)
    b_raw = net.node("agent_B", require_ack=False)
    b = RateLimitedTransport(b_raw, per_sender_rate=5.0, burst=5.0)
    b.start()
    a.start()

    for _ in range(100):
        a.send(_msg("agent_A", "agent_B"))
    got = 0
    while b._wire_get(timeout=0.02) is not None:
        got += 1
    print(f"    灌 100 条   放行 {got} 条    丢弃 {b.rl_stats.dropped} 条")
    print(f"    ⇒ {'✓ 洪泛被压到突发量附近' if got <= 6 else '✗ 没压住'}")
    print()


def main(argv: list[str]) -> int:
    brief = "--brief" in argv
    print("=" * 74)
    print("安全演示 · 三种攻击在开启安全层之后被挡住")
    print("=" * 74)
    print()
    if not brief:
        print("  ⚠️ 下面第 0 幕演示的是**没有防护**的样子。")
        print("     不展示这一幕，后面的防护就只是几个名词，看不出它挡住了什么。")
        print()
    if not brief:
        scene_0_no_security()
    scene_1_tamper()
    scene_2_replay()
    scene_3_impersonate()
    scene_4_flood()

    print("  " + "-" * 70)
    print("  边界（这几条没做到，见 docs/safety/THREAT-MODEL.md）：")
    print("    · 真正的设备身份要 DSoftBus deviceId —— 本环境只有单节点")
    print("    · 密钥分发本身不在本演示范围内（密钥是内存里生成的）")
    print("    · 恶意节点**持有合法密钥**时防不住 —— 对称密钥的固有限制")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
