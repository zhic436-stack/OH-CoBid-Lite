#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安全配置与**实际部署路径**的一致性：声明了安全，就必须真的安全。

## 为什么需要这个工具

评审第 4 条的最后一项是「安全配置与实际部署路径的一致性保证」。它指的不是
「签名有没有实现」，而是：

> **你以为跑的是安全配置 —— 它真的是吗？**

这类问题有个共同形状：**声明与生效之间没有桥**。
本仓库已经在这一类上栽过多次（`check_submission` 把过期 PPT 判 OK、
`presubmit` 把 FAIL 降级成 SKIP）。安全这一块同样有可能：

    传了 SecureOptions 但 keys=None、per_sender_rate=0
      → 两个 if 都不进 → 每个节点拿回**原始未加密传输**
      → 调用方以为自己被保护了

2026-10-28 已经在 `_maybe_secure` 里加了守卫（这种组合现在直接抛错）。
本工具把「守卫还在不在」以及「声明与生效是否一致」变成可复查的。

## 它查六条

1. **声明即生效**：`SecureOptions(keys=...)` 之后，每个节点的传输**真的是**
   `SignedTransport`（不是「本该是」）。
2. **空配置要炸**：`SecureOptions()` 全默认必须抛错，不能静默给出未加密传输。
3. **显式关闭才算关闭**：`secure=None` 必须给出**没有**任何安全层的传输 ——
   「没声明」和「声明了不生效」必须可区分。
4. **pairwise 覆盖完整**：`secure.keys` 必须覆盖所有节点，且每个节点知道其余每个对端
   （少一个就等于那条链路裸奔）。
5. **轮换不留缺口**：轮换之后每个节点仍有可用密钥。
6. **行为上真的会拒**：在安全配置下，未签名 / 被改过的消息必须被丢掉 ——
   不是「类名对了」，是「确实拒了」。

## 用法

    python tools/check_security_wiring.py          # 六条全查
    python tools/check_security_wiring.py --brief  # 只看结论
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.agents.agent import Agent  # noqa: E402
from ohcobid.experiments.transports import (  # noqa: E402
    SecureOptions,
    TransportConfigError,
    make_transports,
)
from ohcobid.llm import ScriptedMockLLM  # noqa: E402
from ohcobid.transport.base import Message  # noqa: E402
from ohcobid.transport.keys import KeyRegistry  # noqa: E402
from ohcobid.transport.ratelimit import RateLimitedTransport  # noqa: E402
from ohcobid.transport.signed import AUTH_KEY, SignedTransport  # noqa: E402

NODES = ["agent_A", "agent_B", "agent_C"]


def _agents() -> list[Agent]:
    return [
        Agent(agent_id=n, device_id=f"device_{n}",
              llm=ScriptedMockLLM(answers={}, skill=1.0, seed=1),
              capability=0.8)
        for n in NODES
    ]


def _pairwise(devices: bool = True) -> dict[str, KeyRegistry]:
    """每个节点一份登记表，其中只放它与**各对端**的密钥（pairwise）。"""
    regs = {n: KeyRegistry() for n in NODES}
    for i, a in enumerate(NODES):
        for b in NODES[i + 1:]:
            key = f"{a}|{b}".encode()
            regs[a].register(b, key, device_id=(f"device_{b}" if devices else ""))
            regs[b].register(a, key, device_id=(f"device_{a}" if devices else ""))
    return regs


def _is_signed(t) -> bool:
    """沿包装链找 SignedTransport —— 直接 isinstance 会被外层限流挡住。"""
    seen = 0
    while t is not None and seen < 8:
        if isinstance(t, SignedTransport):
            return True
        t = getattr(t, "_inner", None)
        seen += 1
    return False


# ---------------------------------------------------------------- 六条检查
def check_declared_is_effective() -> tuple[bool, str]:
    trs = make_transports(_agents(), seed=1, secure=SecureOptions(keys=_pairwise()))
    missing = [n for n, t in trs.items() if not _is_signed(t)]
    if missing:
        return False, f"声明了 keys=... 但{missing}的传输**没有**签名层"
    return True, f"{len(trs)} 个节点全部套上 SignedTransport"


def check_empty_options_raise() -> tuple[bool, str]:
    try:
        make_transports(_agents(), seed=1, secure=SecureOptions())
    except TransportConfigError as exc:
        return True, f"空 SecureOptions 正确抛错（{str(exc).splitlines()[0][:34]}…）"
    except Exception as exc:  # noqa: BLE001
        return False, f"抛了别的异常：{type(exc).__name__}: {exc}"
    return False, "**空 SecureOptions 静默返回了未加密传输** —— 调用方会以为自己被保护了"


def check_none_is_truly_off() -> tuple[bool, str]:
    trs = make_transports(_agents(), seed=1, secure=None)
    leaked = [n for n, t in trs.items() if _is_signed(t) or isinstance(t, RateLimitedTransport)]
    if leaked:
        return False, f"secure=None 却{leaked}上出现了安全层（「不声明」被当成了「声明」）"
    return True, "secure=None ⇒ 确实没有任何安全层（两者可区分）"


def check_pairwise_coverage() -> tuple[bool, str]:
    regs = _pairwise()
    problems = []
    for me in NODES:
        for peer in NODES:
            if me == peer:
                continue
            if not regs[me].knows(peer):
                problems.append(f"{me} 不知道 {peer} 的密钥")
    if problems:
        return False, "；".join(problems[:3])
    return True, f"{len(NODES)} 个节点两两各有密钥（{len(NODES)*(len(NODES)-1)//2} 对）"


def check_rotation_leaves_no_gap() -> tuple[bool, str]:
    regs = _pairwise()
    for me in NODES:
        for peer in NODES:
            if me != peer:
                regs[me].rotate(peer, f"rotated|{me}|{peer}".encode())
    gaps = []
    for me in NODES:
        for peer in NODES:
            if me == peer:
                continue
            try:
                regs[me].key_for_generation(peer, 2)
            except Exception:  # noqa: BLE001
                gaps.append(f"{me}→{peer} 第 2 代缺失")
    if gaps:
        return False, "；".join(gaps[:3])
    return True, "轮换后每个节点对每个对端都有第 2 代密钥"


def check_rejects_at_runtime() -> tuple[bool, str]:
    """**行为验证**：安全配置下未签名 / 被改的消息必须真的被丢。"""
    trs = make_transports(_agents(), seed=1, secure=SecureOptions(keys=_pairwise()))
    for t in trs.values():
        # `SignedTransport.start()` **有意不启动 inner**（那会起接收线程把消息
        # 抽进 inner._inbox，包装层就读不到了）。本工具要往 inner 直接塞一条
        # 未签名消息，所以底层必须单独启动。
        t._inner.start()
        t.start()
    a, b = trs["agent_A"], trs["agent_B"]

    # ① 未签名
    a._inner.send(Message(kind="bid", sender="agent_A", receiver="agent_B",
                          task_id="t", payload={"v": 1}))
    if b._wire_get(timeout=0.2) is not None:
        return False, "未签名消息被放行了"

    # ② 签名后篡改
    a.send(Message(kind="bid", sender="agent_A", receiver="agent_B",
                   task_id="t", payload={"v": 1}))
    raw = b._inner._wire_get(timeout=0.5)
    if raw is None:
        return False, "正常签名消息没到（配置有问题）"
    tampered = Message(kind=raw.kind, sender=raw.sender, receiver=raw.receiver,
                       task_id=raw.task_id,
                       payload={**raw.payload, "v": 999}, timestamp=raw.timestamp,
                       message_id=raw.message_id)
    if b._verify(tampered) is not None:
        return False, "被篡改的消息通过验签"
    if AUTH_KEY not in raw.payload:
        return False, "签名块没随消息发出"
    return True, "未签名被拒 · 篡改被拒 · 正常签名通过"


CHECKS = [
    ("声明即生效", check_declared_is_effective),
    ("空配置要炸", check_empty_options_raise),
    ("显式关闭才算关闭", check_none_is_truly_off),
    ("pairwise 覆盖", check_pairwise_coverage),
    ("轮换不留缺口", check_rotation_leaves_no_gap),
    ("行为上真的会拒", check_rejects_at_runtime),
]


def main(argv: list[str]) -> int:
    brief = "--brief" in argv
    print("=" * 74)
    print("安全配置 ↔ 实际部署路径 一致性")
    print("=" * 74)
    print()
    results = []
    for name, fn in CHECKS:
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001
            ok, detail = False, f"跑挂了：{type(exc).__name__}: {exc}"
        results.append((name, ok, detail))
        if not brief:
            print(f"  [{'✓' if ok else '✗'}] {name:20} {detail}")

    bad = [r for r in results if not r[1]]
    print()
    if bad:
        print(f"  ✗ {len(bad)} 条不一致：")
        for name, _ok, detail in bad:
            print(f"    · {name}: {detail}")
        print()
        print("  ⇒ 「声明了安全但实际没启用」比「明确不启用」危险得多。")
    else:
        print(f"  ✓ {len(results)} 条全部一致：声明的安全就是生效的安全")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
