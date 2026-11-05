# -*- coding: utf-8 -*-
"""**变异测试：把锁去掉，看静默损坏真的会出现吗。**

## 为什么要这个脚本

`Objection.transition()` 的「读 status → 查表 → 写 status → 追加 history」
是整段临界区加锁的。文档里一直引用「去掉锁后 10,000 轮出现 298 次静默损坏」
来证明那个 0 不是运气。

**但仓库里没有复现它的东西** —— 那个数是一次性观测，评审无从验证。

2026-11-06 补这个脚本时顺手发现：**这个数本身不稳定。** 同一份代码在本机跑了五次：

    493 / 525 / 507 / 504 / 523

而文档写的是 298 —— 那是在另一台机器（或另一种调度负载）上测的。
竞态的**命中率依赖调度粒度与机器速度**，把单次观测写成精确数字，
看起来像精测，实际相差一倍。

所以文档改成了范围（「几百次」），并把这个脚本留在仓库里，
让「几百次」有据可查。

## 怎么跑

    python tools/race_mutation_check.py            # 去掉锁跑 10,000 轮，报次数
    python tools/race_mutation_check.py --locked   # 对照组：带锁，应为 0
    python tools/race_mutation_check.py -n 3000    # 改轮数

退出码：0 = 符合预期（去锁 > 0、带锁 == 0）；1 = 不符合。
"""

from __future__ import annotations

import contextlib
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.protocol.vdr import (  # noqa: E402
    ExitReason,
    IllegalTransition,
    Objection,
    ObjectionStatus,
)


class _NoLock(contextlib.AbstractContextManager):
    """替身锁：`__enter__` / `__exit__` 什么都不做。"""

    def __enter__(self) -> "_NoLock":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


def _make() -> Objection:
    obj = Objection(
        objection_id="o1", task_id="t1", source_agent="agent_B",
        target_agent="agent_A", round=1, category="F4_verifiable",
        claim="答案与规则不符", severity=0.9,
        verification_method="rule:validator", evidence_ref="F4_verifiable",
    )
    obj.transition(ObjectionStatus.VERIFYING)
    return obj


def count_corruption(rounds: int, *, remove_lock: bool) -> int:
    """跑 `rounds` 轮两个线程的互斥迁移，返回「两个互斥终态都进了 history」的次数。"""
    old = sys.getswitchinterval()
    #: 调到 1 微秒，切点才会落在指令之间 —— 否则线程几乎不会被打断，测不出竞态。
    sys.setswitchinterval(1e-6)
    bad = 0
    try:
        for _ in range(rounds):
            obj = _make()
            if remove_lock:
                obj._lock = _NoLock()  # noqa: SLF001 - 这里就是要摘掉它
            gate = threading.Barrier(2)

            def to_validated() -> None:
                try:
                    gate.wait(timeout=5)
                    obj.transition(ObjectionStatus.VALIDATED)
                except IllegalTransition:
                    pass

            def to_rejected() -> None:
                try:
                    gate.wait(timeout=5)
                    obj.transition(
                        ObjectionStatus.REJECTED,
                        exit_reason=ExitReason.EVIDENCE_REJECTED,
                    )
                except IllegalTransition:
                    pass

            threads = [threading.Thread(target=to_validated),
                       threading.Thread(target=to_rejected)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=5)

            if (ObjectionStatus.VALIDATED in obj.history
                    and ObjectionStatus.REJECTED in obj.history):
                bad += 1
    finally:
        sys.setswitchinterval(old)
    return bad


def main(argv: list[str]) -> int:
    rounds = 10000
    only_locked = "--locked" in argv
    if "-n" in argv:
        rounds = int(argv[argv.index("-n") + 1])

    print("=" * 70)
    print("变异测试：摘掉 Objection.transition 的锁，静默损坏会出现吗")
    print("=" * 70)
    print(f"  轮数 {rounds}；switchinterval=1e-6")

    bad = 0 if only_locked else count_corruption(rounds, remove_lock=True)
    good = count_corruption(rounds, remove_lock=False)

    if not only_locked:
        print(f"  去掉锁：静默损坏 {bad} 次")
    print(f"  带锁  ：静默损坏 {good} 次")

    ok = good == 0 and (only_locked or bad > 0)
    print()
    if ok:
        print("  ✓ 符合预期：锁是那个 0 的原因")
        if not only_locked:
            print("    （具体次数随机器与调度浮动，文档里写的是量级不是定值）")
        return 0
    print("  ✗ 不符合预期 —— 要么锁没起作用，要么竞态窗口变了")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
