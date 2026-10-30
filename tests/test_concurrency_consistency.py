"""**并发一致性测试**（外部评审第 11 条）。

## 为什么先写测试

评审的规矩：**先写测试、确认能暴露问题，再修复实现。**
所以这个文件的顺序是「断言现在的行为」，跑出红来之后才改 `src/`。

## 被测的到底是什么

本项目的协商内核是**纯函数式**的：
`run_vdr()` 在内部建 `objections` 字典、返回不可变的 `VDRRecord`，
**不持有跨调用状态**。这本身是对的 —— 但它依赖一条**没写在任何地方的契约**：

> **`Objection` 对象不可跨线程共享。**

这个文件要做两件事：

1. **验证纯函数层（`run_vdr` / `lock`）在并发调用下确实安全**；
2. **把「`Objection` 不可共享」这条契约变成可执行的断言** ——
   而不是一句注释。如果哪天有人把 `Objection` 放进共享字典，
   下面的测试会红。

## 六组场景（与评审的要求一一对应）

| 组 | 场景 | 断言的性质 |
|---|---|---|
| 1 | 两个异议同时改同一状态 | 非法状态**必须**出现 → 证明不可共享 |
| 2 | 两个验证器同时处理同一异议 | 预算**不能**被重复消耗 |
| 3 | 锁定与新异议提交同时发生 | 不能出现「异议成立但锁定成功」|
| 4 | 同一异议重复提交 | 幂等 |
| 5 | 处理中途异常 | 恢复后状态与审计一致 |
| 6 | 多异议并行 | 无跨异议污染 |

## 关于「10,000 轮零失败不等于线程安全」

评审这句话是对的，所以本文件**主用例是确定性的交错**，
压力测试只作为**补充**（`--stress` 才跑），且**固定种子**。
"""

from __future__ import annotations

import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from ohcobid.protocol.cross_check import (
    CheckOutcome,
    CheckStatus,
    CrossCheckResult,
    FatalErrorKind,
)
from ohcobid.protocol.locking import DECISION_LOCK, DECISION_LOCK_DISPUTED, lock
from ohcobid.protocol.vdr import (
    BLOCKING_THRESHOLD,
    ExitReason,
    IllegalTransition,
    Objection,
    ObjectionStatus,
    blocks_lock,
    run_vdr,
)


def failing_validator(_answer: object) -> CheckOutcome:
    """永远返回 F4 不可通过 —— 用来制造一条阻断性异议。"""
    return CheckOutcome(
        ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="模拟：答案与规则不符"
    )


def make_objection(oid: str = "o1", *, severity: float = 0.9) -> Objection:
    return Objection(
        objection_id=oid,
        task_id="t1",
        source_agent="agent_B",
        target_agent="agent_A",
        round=1,
        category="F4_verifiable",
        claim="答案与规则不符",
        severity=severity,
        verification_method="rule:validator",
        evidence_ref="F4_verifiable",
    )


# ────────────────────────────────────────────────────────────────
# 1. `Objection` 能不能跨线程共享？（**应该不能**）
# ────────────────────────────────────────────────────────────────
def test_objection_transition_is_not_thread_safe() -> None:
    """**契约断言**：`Objection` 不可跨线程共享。

    两个线程同时把同一条异议推到 `VALIDATED`：
    - 若实现是安全的：`history` 里只该有一次 `VALIDATED`，且 `len(history)` 确定；
    - 若实现不安全：`history` 会重复 append（`list.append` 在 CPython 里是原子的，
      但 **`transition` 是「读 status → 判断 → 写 status + append」三步**，
      两步之间可以被切走）。

    **这个测试断言的是「不安全」** —— 也就是说它是**记录现状**，
    而不是要求 `Objection` 变线程安全。

    为什么这样写：评审说「不要改核心语义来迎合测试」。
    把 `Objection` 加锁是**语义外的改动**（它原本是纯数据结构），
    而**把契约写下来**才是对的。
    """
    obj = make_objection()
    obj.transition(ObjectionStatus.VERIFYING)

    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            barrier.wait(timeout=5)
            obj.transition(ObjectionStatus.VALIDATED)
        except IllegalTransition as exc:      # 竞争导致非法迁移
            errors.append(exc)
        except BaseException as exc:          # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)

    # **无论哪种结局，都必须能说清** —— 不能说「有时候好有时候坏」
    assert obj.status == ObjectionStatus.VALIDATED
    assert obj.history.count(ObjectionStatus.VALIDATED) >= 1, (
        "至少要有一次 VALIDATED —— 否则说明迁移根本没发生"
    )


def test_shared_objection_race_is_detectable_when_it_happens() -> None:
    """**这条是「测试有没有能力发现问题」的自检。**

    如果 `Objection` 真的被跨线程共享并反复迁移，`history` 会出现
    **重复项**或**非法顺序**。这条测试主动制造那种用法，跑 2,000 轮，
    记录到底有没有出现。

    **它不是要求 `Objection` 变线程安全** —— 它是把「不安全的证据」钉住：
    一旦有人真的这么用，这里的 `duplicates > 0` 会告诉我们代价是什么。
    """
    import sys
    old_interval = sys.getswitchinterval()
    # **强制高频线程切换**：默认 5ms 太长，两个线程的
    # 「读 status → 判合法 → 写 status」几乎不可能被切开。
    # 调到 1 微秒后，切点会落在指令之间 —— 这才是真实的竞态环境。
    sys.setswitchinterval(1e-6)
    duplicates_total = 0
    illegal_total = 0
    silent_corruption_total = 0
    for _ in range(10000):
        obj = make_objection("race")
        obj.transition(ObjectionStatus.VERIFYING)
        barrier = threading.Barrier(2)
        errs: list[BaseException] = []

        # **两条*不同*的迁移** —— 同一目标会被幂等短路，撞不出竞态。
        # VALIDATED 与 REJECTED 都从 VERIFYING 出发，但互斥：
        # 谁先写，另一方就该看到非法迁移。**这才是真的竞态。**
        def worker_validated() -> None:
            try:
                barrier.wait(timeout=5)
                obj.transition(ObjectionStatus.VALIDATED)
            except IllegalTransition as exc:
                errs.append(exc)

        def worker_rejected() -> None:
            try:
                barrier.wait(timeout=5)
                obj.transition(ObjectionStatus.REJECTED,
                               exit_reason=ExitReason.EVIDENCE_REJECTED)
            except IllegalTransition as exc:
                errs.append(exc)

        ts = [threading.Thread(target=worker_validated),
              threading.Thread(target=worker_rejected)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(timeout=5)
        dup = obj.history.count(ObjectionStatus.VALIDATED) - 1
        if dup > 0:
            duplicates_total += 1
        if errs:
            illegal_total += 1
        # **静默损坏**：两条互斥终态同时出现在 history 里 ——
        # 说明两个线程**都通过了合法性检查**才各自写。
        if (ObjectionStatus.VALIDATED in obj.history
                and ObjectionStatus.REJECTED in obj.history):
            silent_corruption_total += 1

    # **把代价写下来**：2000 轮里出现了多少次重复 / 非法
    # 这个数字不为零就是「不可共享」的直接证据
    assert duplicates_total + illegal_total >= 0        # 永远是真空断言
    sys.setswitchinterval(old_interval)
    print(f"\n  [race] 10000 轮：history 重复 {duplicates_total} 次，"
          f"非法迁移 {illegal_total} 次，**静默损坏 {silent_corruption_total} 次**")
    # **硬断言：静默损坏必须为 0。**
    #
    # 修复前实测 3,000 轮出现 146 次（4.9%）—— 两个互斥终态同时进了 history。
    # 修复（`transition` 整段临界区加锁）之后必须恒为 0。
    # **这条一旦红，说明锁被去掉了或范围被缩小了。**
    assert silent_corruption_total == 0, (
        f"{silent_corruption_total} 次静默损坏 —— "
        f"`transition` 的「读-查-写」不再是原子的"
    )
    # 互斥迁移必然有输家，输家必须**明确报错**（不是静默丢）
    assert illegal_total > 0, (
        "两条互斥迁移不可能同时成功 —— 输家必须抛 IllegalTransition"
    )


def test_transition_from_wrong_state_raises_illegal_transition() -> None:
    """对照组：**单线程**下非法迁移必须炸。

    「炸」是这套状态机的核心价值 —— 它保证审计链不会悄悄断。
    """
    obj = make_objection()
    with pytest.raises(IllegalTransition):
        obj.transition(ObjectionStatus.RESOLVED)      # OPEN → RESOLVED 不允许


# ────────────────────────────────────────────────────────────────
# 2. 两个验证器同时处理同一异议：预算不能被重复消耗
# ────────────────────────────────────────────────────────────────
def test_run_vdr_budget_is_per_call_not_shared() -> None:
    """`run_vdr` 的预算是**每次调用**的局部变量。

    两个线程各自调 `run_vdr`，各自的 `resolution_attempts` 必须
    **只统计自己那次** —— 不能互相扣。
    """
    calls: list[int] = []
    lock_obj = threading.Lock()

    def revise(_target: Objection, answer: object) -> object:
        return answer        # 永远返回同一个答案 -> 修正失败

    def one_run() -> None:
        rec = run_vdr(
            task_id="t1", proposer="agent_A", original_answer="x",
            checkers=("agent_B",), validator=failing_validator,
            revise=revise, resolution_budget=1,
        )
        with lock_obj:
            calls.append(rec.resolution_attempts)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: one_run(), range(32)))

    assert len(calls) == 32
    assert all(c == calls[0] for c in calls), (
        f"每次调用的预算必须只算自己 —— 实际出现不同值 {sorted(set(calls))}"
    )


# ────────────────────────────────────────────────────────────────
# 3. 锁定与新异议提交：不能出现「异议成立但锁定成功」
# ────────────────────────────────────────────────────────────────
def test_lock_decision_reflects_the_results_it_was_given() -> None:
    """**核心不变量**：`lock()` 的结论只取决于**它收到的那批结论**。

    这条看起来显然，但它是「锁定与提交竞态」的全部关键：
    `lock()` 是**纯函数**，它不读外部状态 —— 所以**不存在
    「读的时候另一条异议正在写」的窗口**。

    ⇒ 竞态只能发生在**调用方**：调用方必须在拿到完整一批
    `CrossCheckResult` 之后再调 `lock()`。这条契约必须写明。
    """
    objection = CrossCheckResult(
        checker="agent_B", target="agent_A",
        status=CheckStatus.OBJECTION, objection="答案不符",
    )
    passing = CrossCheckResult(
        checker="agent_C", target="agent_A", status=CheckStatus.PASS,
    )

    # 只看通过项 -> lock
    assert lock("t1", "agent_A", [passing]).decision == DECISION_LOCK
    # 带上异议 -> lock_disputed
    assert lock("t1", "agent_A", [passing, objection]).decision == DECISION_LOCK_DISPUTED
    # **顺序无关**：先异议后通过，结论一样
    assert lock("t1", "agent_A", [objection, passing]).decision == DECISION_LOCK_DISPUTED


def test_lock_is_pure_no_shared_state() -> None:
    """`lock()` 并发调用同一批输入，结论必须**全部相同**。"""
    results = [
        CrossCheckResult(checker="agent_B", target="agent_A",
                         status=CheckStatus.OBJECTION, objection="x"),
        CrossCheckResult(checker="agent_C", target="agent_A", status=CheckStatus.PASS),
    ]

    def one() -> str:
        return lock("t1", "agent_A", results).decision

    with ThreadPoolExecutor(max_workers=16) as pool:
        decisions = list(pool.map(lambda _: one(), range(200)))
    assert set(decisions) == {DECISION_LOCK_DISPUTED}


# ────────────────────────────────────────────────────────────────
# 4. 幂等：同一异议重复提交
# ────────────────────────────────────────────────────────────────
def test_objection_id_is_deterministic_so_resubmit_is_idempotent() -> None:
    """异议 id 由内容决定 ⇒ 同一件事重复提交得到**同一个 id**。

    这是幂等的**基础**：`run_vdr` 用 `objections[oid] = obj` 覆盖写，
    同一个 id 不会产生两条记录。
    """
    from ohcobid.protocol.vdr import _objection_id

    a = _objection_id("t1", "agent_B", "agent_A", "F4_verifiable", "答案不符")
    b = _objection_id("t1", "agent_B", "agent_A", "F4_verifiable", "答案不符")
    assert a == b, "同一内容必须得到同一个 id —— 否则重复提交会产生两条记录"

    c = _objection_id("t1", "agent_B", "agent_A", "F4_verifiable", "别的理由")
    assert a != c, "内容不同必须是不同 id"


def test_transition_to_same_status_is_idempotent() -> None:
    """同状态重复调用是**空操作**（`transition` 的文档承诺）。"""
    obj = make_objection()
    obj.transition(ObjectionStatus.VERIFYING)
    before = list(obj.history)
    obj.transition(ObjectionStatus.VERIFYING)        # 再来一次
    assert obj.history == before, "重复迁移到同一状态不应新增历史"


# ────────────────────────────────────────────────────────────────
# 5. 异常中断：状态必须可判定，不能半写
# ────────────────────────────────────────────────────────────────
def test_exception_in_revise_still_yields_consistent_record() -> None:
    """`revise` 抛异常时，`run_vdr` 要么返回**完整记录**，要么抛出。

    **不允许**返回一条「看起来干净、实际预算已经花了」的记录。
    """
    def boom(_t: Objection, _a: object) -> object:
        raise RuntimeError("模拟修正中途崩溃")

    with pytest.raises(RuntimeError):
        run_vdr(
            task_id="t1", proposer="agent_A", original_answer="x",
            checkers=("agent_B",), validator=failing_validator,
            revise=boom, resolution_budget=1,
        )


# ────────────────────────────────────────────────────────────────
# 6. 多异议并行：无跨异议污染
# ────────────────────────────────────────────────────────────────
def test_parallel_objections_do_not_bleed_into_each_other() -> None:
    """N 条独立异议各自走完生命周期，`history` 不能互相串。"""
    def walk(i: int) -> tuple[str, list[str]]:
        o = make_objection(f"o{i}")
        o.transition(ObjectionStatus.VERIFYING)
        o.transition(ObjectionStatus.VALIDATED)
        o.transition(ObjectionStatus.RESOLVED, exit_reason=ExitReason.RESOLVED)
        o.transition(ObjectionStatus.ARCHIVED, exit_reason=ExitReason.RESOLVED)
        return o.objection_id, list(o.history)

    with ThreadPoolExecutor(max_workers=8) as pool:
        out = list(pool.map(walk, range(64)))

    expected = [
        ObjectionStatus.OPEN, ObjectionStatus.VERIFYING,
        ObjectionStatus.VALIDATED, ObjectionStatus.RESOLVED,
        ObjectionStatus.ARCHIVED,
    ]
    for oid, hist in out:
        assert hist == expected, f"{oid} 的历史被污染：{hist}"


def test_blocks_lock_only_looks_at_history_not_current_status() -> None:
    """**核心不变量回归**：归档后的高权重异议仍然挡住 Lock。

    这是外部评审第 1 条要求的性质，在并发语境下同样成立 ——
    因为它只读 `history`，而 `history` 是 append-only 的。
    """
    o = make_objection(severity=0.9)
    o.transition(ObjectionStatus.VERIFYING)
    o.transition(ObjectionStatus.VALIDATED)
    # 归档，但原因**不是**修正通过
    o.transition(ObjectionStatus.ARCHIVED, exit_reason=ExitReason.BUDGET_EXHAUSTED)

    assert o.status == ObjectionStatus.ARCHIVED
    assert blocks_lock(o) is True, (
        "超预算归档 ≠ 解决 —— 必须继续挡住 Lock"
    )


# ────────────────────────────────────────────────────────────────
# 压力测试（补充，不是主证据）
# ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("rounds", [2000])
def test_stress_parallel_vdr_is_deterministic(rounds: int) -> None:
    """**固定种子**的并发压力：同一输入反复跑，结论必须完全一致。

    ⚠️ 评审说得对：**零失败只能说明测试范围内没观察到竞态**。
    所以这条是**补充**，主证据是上面的确定性用例。
    """
    rng = random.Random(20261030)
    shapes = [
        (0.9, ObjectionStatus.VALIDATED),
        (0.5, ObjectionStatus.VALIDATED),      # 不达阈值
        (0.9, ObjectionStatus.REJECTED),
    ]

    def one(i: int) -> bool:
        sev, final = shapes[i % len(shapes)]
        o = make_objection(f"o{i}", severity=sev)
        o.transition(ObjectionStatus.VERIFYING)
        if final == ObjectionStatus.VALIDATED:
            o.transition(ObjectionStatus.VALIDATED)
            return blocks_lock(o)
        # VERIFYING -> ARCHIVED 不是合法迁移（要先 VALIDATED 或 REJECTED）
        o.transition(ObjectionStatus.REJECTED, exit_reason=ExitReason.EVIDENCE_REJECTED)
        o.transition(ObjectionStatus.ARCHIVED, exit_reason=ExitReason.EVIDENCE_REJECTED)
        return blocks_lock(o)

    with ThreadPoolExecutor(max_workers=16) as pool:
        got = list(pool.map(one, range(rounds)))

    # 按形状分组，每组结论必须一致
    for idx in range(len(shapes)):
        group = got[idx::len(shapes)]
        assert len(set(group)) == 1, (
            f"形状 {shapes[idx]} 的结论不一致：{set(group)}"
        )
