#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条异议走完它的一生 —— 现场演示用。

## 为什么单独写一个

决赛演示原来四步：错答案 / 对答案 / 三份实现一致 / 一万轮并发。
**核心机制「异议的生命周期」一步都没演** —— 它只在 PPT 第 5 页是一张静态图。

`tools/demo_vdr.py` 跑的是同一件事，但输出是给开发看的：
`O0f52f57891`、`[F1_schema]`、`severity=0.90`，投到墙上评委看不懂。

这个脚本做的事完全一样 —— **调的是同一个 `Objection` 类和 `blocks_lock`** ——
只是把呈现换成投影能看的样子。

## 三个镜头

1. 一条异议走完：提出 → 核验 → 成立 → 解决 → 归档，这时才允许锁
2. 假设停在「成立」不解决：锁不上
3. 试着让它复活（归档 → 提出）：被拒绝

## 用法

    python tools/demo_lifecycle.py
"""

from __future__ import annotations

import os
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.protocol.vdr import (  # noqa: E402
    ExitReason,
    IllegalTransition,
    Objection,
    ObjectionStatus as S,
    blocks_lock,
)

if os.name == "nt":
    os.system("")

BOLD, DIM, OFF = "\033[1m", "\033[2m", "\033[0m"
RED, GREEN, CYAN, YELLOW = "\033[91m", "\033[92m", "\033[96m", "\033[93m"

W = 66
RULE = "─" * W


def w(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def make() -> Objection:
    obj = Objection(
        objection_id="O-001", task_id="ohos_lin_01",
        source_agent="agent_B", target_agent="agent_A",
        round=1, category="F4_verifiable",
        claim="约束①不成立：总帧率 左边 37，右边 30",
        severity=0.9, verification_method="rule:validator",
        evidence_ref="constraint#1",
    )
    return obj


def line(mark: str, state: str, note: str, color: str = "") -> None:
    c = color or CYAN
    print(f"{c}{BOLD}{mark}{OFF}  {BOLD}{state:<9}{OFF}  {DIM}{note}{OFF}")


def ok_block(word: str, why: str, good: bool) -> None:
    c = GREEN if good else RED
    m = "✓" if good else "✗"
    print()
    print(f"{c}{BOLD}▌  {m}   {'  '.join(word)}{OFF}")
    print(f"{c}{BOLD}▌{OFF}      {DIM}{why}{OFF}")
    print()


def main(argv: list[str]) -> int:
    #: 被 demo_final 调用时由它统一停，这里不要抢
    interactive = "--no-pause" not in argv
    # 标题由调用方（demo_final.py）打，这里只出内容 ——
    # 否则「5 / 5 一条异议走完它的一生」会连打两遍。
    print(f"{DIM}下面每一步都是真的在跑状态机，不是画出来的{OFF}")
    print()

    # ---- 镜头 1：完整闭环 ----
    obj = make()
    print(f"{BOLD}提出者{OFF}　agent_A 提交了一个答案")
    print(f"{BOLD}核验方{OFF}　agent_B 反对：{obj.claim}")
    print()
    print(f"{DIM}异议提出时的状态{OFF}")
    line("①", S.OPEN, "异议刚提出，还是个「说法」")
    obj.transition(S.VERIFYING)
    line("②", S.VERIFYING, "有人去核验它指的那条约束")
    obj.transition(S.VALIDATED)
    line("③", S.VALIDATED, "核验通过 —— 这条反对成立，开始挡路", RED)
    print()
    print(f"{RED}{BOLD}此刻锁不上{OFF}{DIM} —— 有一条成立的异议还挂着{OFF}")
    print()
    if interactive:
        try:
            input(f"{DIM}▶ 按回车：提出者把数字改成 6，重新核验{OFF}")
        except (EOFError, KeyboardInterrupt):
            pass
    print()
    obj.transition(S.RESOLVED, exit_reason=ExitReason.RESOLVED)
    line("④", S.RESOLVED, "改成正确的数，再验证通过 —— 解除阻断", GREEN)
    obj.transition(S.ARCHIVED, exit_reason=ExitReason.RESOLVED)
    line("⑤", S.ARCHIVED, "归档。留痕，但不再挡路")
    print()
    ok_block("可以锁", "那条异议已经走到「解决」，不再阻断", True)

    # ---- 镜头 2：停在成立 ----
    print(f"{DIM}{RULE}{OFF}")
    print()
    print(f"{BOLD}假设它停在「成立」，没人去解决{OFF}")
    print()
    stuck = make()
    stuck.transition(S.VERIFYING)
    stuck.transition(S.VALIDATED)
    blocked = blocks_lock(stuck)
    line("③", S.VALIDATED, "核验通过，但没人去改", RED)
    print()
    ok_block("锁不上", "1 条未解决的阻断性异议", False)
    print(f"{DIM}（代码里查的是 {BOLD}blocks_lock{OFF}{DIM}，返回 {BOLD}{blocked}{OFF}{DIM}）{OFF}")

    # ---- 镜头 3：归档不可复活 ----
    print(f"{DIM}{RULE}{OFF}")
    print()
    print(f"{BOLD}试着让归档的异议复活{OFF}")
    print()
    try:
        obj.transition(S.OPEN)
        print(f"    {RED}居然成功了 —— 这是 bug{OFF}")
        return 1
    except IllegalTransition as exc:
        line("✗", "被拒绝", str(exc)[:44], RED)
    print()
    print(f"{DIM}归档之后不能翻案。要重开，只能提一条新的{OFF}")
    print()
    if interactive:
        print(f"  {DIM}▶ 按回车结束{OFF}", end="")
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
