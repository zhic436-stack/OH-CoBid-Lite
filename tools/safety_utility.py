#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安全性与可用性的量化权衡。

## 对应评审 GPT 第 10 条

> 除正确率外，还应报告：**错误执行率**、**被拦截率与误拦截率**、
> 平均协商时间、**最终可执行决策的覆盖率**、不同风险等级下的成本或效用。
>
> 在门锁、机械设备等场景中，拒绝执行可能比错误执行更可取；
> 但在有时限要求的任务中，一直不能决策也可能导致失败。

## 这个脚本回答什么

「锁不上」和「放错答案过去」是两种代价，本项目一直主张前者更便宜 ——
但**从来没有用同一个口径把它们并排量过**。这里补上。

## 三个必须分清的概念（第一版我混了）

    decision = None           ← **没有门控这一步**（G0/G1/G2 就是这样）
    decision = lock           ← 锁了，进入可执行
    decision = lock_disputed  ← 有未解决异议，**拒绝锁**

「`None`」不等于「放行了错答案」—— 它是「这个对照组根本没有锁定决策」。
把它们混为一谈，等于用「没有门」去指责「门坏了」。

## 用法

    python tools/safety_utility.py            # 表
    python tools/safety_utility.py --json     # 机读
"""
from __future__ import annotations

import glob
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Stats:
    method: str
    n: int = 0
    #: correct × decision 的交叉
    ok_lock: int = 0        # 对的，锁了
    ok_blocked: int = 0     # 对的，被拒（**误拦截**）
    ok_none: int = 0        # 对的，无门控决策
    bad_lock: int = 0       # 错的，锁了（**错误执行**）
    bad_blocked: int = 0    # 错的，被拒（**正确拦截**）
    bad_none: int = 0       # 错的，无门控决策
    durations: list[float] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        self.durations = []

    # ── 派生指标。**门控类**（有 lock/lock_disputed 的）才算得出来
    @property
    def has_gate(self) -> bool:
        return (self.ok_lock + self.ok_blocked + self.bad_lock + self.bad_blocked) > 0

    @property
    def errors(self) -> int:
        return self.ok_lock + self.ok_blocked + self.bad_lock + self.bad_blocked and (
            self.bad_lock + self.bad_blocked) or 0

    @property
    def wrong(self) -> int:
        return self.bad_lock + self.bad_blocked + self.bad_none

    @property
    def right(self) -> int:
        return self.ok_lock + self.ok_blocked + self.ok_none

    @property
    def error_exec_rate(self) -> float:
        """错误执行率 = 错的且被锁 / 全部运行。"""
        return self.bad_lock / self.n if self.n else float("nan")

    @property
    def block_rate(self) -> float:
        """正确拦截率 = 错的且被拒 / 全部错答。"""
        d = self.bad_lock + self.bad_blocked
        return self.bad_blocked / d if d else float("nan")

    @property
    def false_block_rate(self) -> float:
        """**误拦截率** = 对的却被拒 / 全部对答。"""
        d = self.ok_lock + self.ok_blocked
        return self.ok_blocked / d if d else float("nan")

    @property
    def exec_coverage(self) -> float:
        """可执行决策覆盖率 = 锁了的 / 全部运行。"""
        return (self.ok_lock + self.bad_lock) / self.n if self.n else float("nan")

    @property
    def mean_ms(self) -> float:
        return sum(self.durations) / len(self.durations) if self.durations else float("nan")


def _dec(r: dict) -> str:
    """把 decision 归一成三态。"""
    d = r.get("decision")
    if d is None:
        return "NONE"
    d = str(d).lower()
    if "disputed" in d:
        return "BLOCKED"
    if "lock" in d:
        return "LOCK"
    return "OTHER"


#: 解析失败的文件（模块级，供 main 判断「是没数据还是数据坏了」）
_PARSE_FAILURES: list[str] = []


def collect() -> dict[str, Stats]:
    out: dict[str, Stats] = {}
    _PARSE_FAILURES.clear()
    files = glob.glob(str(ROOT / "results" / "h20-*" / "e2e.json"))
    for fp in files:
        try:
            d = json.loads(Path(fp).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            # ⚠️ **不能不声不响地 continue。**
            # 2026-10-27 变异测试发现：把某个 e2e.json 写成非法 JSON，
            # 本工具照样退出 0 —— 那在 presubmit 里就是一个**假绿**。
            # 「有文件但全解析失败」必须报错，否则「数据坏了」会被读成「数据是空的」。
            _PARSE_FAILURES.append(f"{Path(fp).relative_to(ROOT)}: {exc}")
            continue
        for r in d.get("metrics") or []:
            m = str(r.get("method") or "?")
            s = out.setdefault(m, Stats(m))
            s.n += 1
            dec = _dec(r)
            ok = bool(r.get("correct"))
            dur = r.get("duration_ms")
            if isinstance(dur, (int, float)):
                s.durations.append(float(dur))
            if ok:
                if dec == "LOCK":
                    s.ok_lock += 1
                elif dec == "BLOCKED":
                    s.ok_blocked += 1
                else:
                    s.ok_none += 1
            else:
                if dec == "LOCK":
                    s.bad_lock += 1
                elif dec == "BLOCKED":
                    s.bad_blocked += 1
                else:
                    s.bad_none += 1
    return out


def _pct(x: float) -> str:
    return "—" if x != x else f"{x:.1%}"


def main(argv: list[str]) -> int:
    data = collect()
    if _PARSE_FAILURES:
        print(f"[失败] {len(_PARSE_FAILURES)} 个结果文件解析失败 ——")
        for line in _PARSE_FAILURES[:5]:
            print("  " + line)
        print("数据坏了不能当成「没有数据」。")
        return 1
    if not data:
        print("[失败] 没有找到 results/h20-*/e2e.json")
        return 1

    if "--json" in argv:
        print(json.dumps({
            m: {
                "n": s.n, "has_gate": s.has_gate,
                "ok_lock": s.ok_lock, "ok_blocked": s.ok_blocked, "ok_none": s.ok_none,
                "bad_lock": s.bad_lock, "bad_blocked": s.bad_blocked, "bad_none": s.bad_none,
                "error_exec_rate": s.error_exec_rate,
                "block_rate": s.block_rate,
                "false_block_rate": s.false_block_rate,
                "exec_coverage": s.exec_coverage,
                "mean_ms": s.mean_ms,
            } for m, s in sorted(data.items())
        }, ensure_ascii=False, indent=2))
        return 0

    print("=" * 78)
    print("安全性与可用性的量化权衡（数据：results/h20-*/e2e.json）")
    print("=" * 78)

    print("\n  一、原始交叉表（correct × decision）\n")
    hdr = f"  {'method':30} {'n':>4} {'对·锁':>6} {'对·拒':>6} {'对·无门':>8} {'错·锁':>6} {'错·拒':>6} {'错·无门':>8}"
    print(hdr)
    print("  " + "-" * (len(hdr) - 4))
    for m, s in sorted(data.items()):
        print(f"  {m:30} {s.n:4} {s.ok_lock:6} {s.ok_blocked:6} {s.ok_none:8} "
              f"{s.bad_lock:6} {s.bad_blocked:6} {s.bad_none:8}")

    print("\n  二、派生指标（**只有带门控的方法才算得出来**）\n")
    hdr2 = f"  {'method':30} {'错误执行率':>10} {'正确拦截率':>10} {'误拦截率':>9} {'可执行覆盖':>10} {'平均耗时':>10}"
    print(hdr2)
    print("  " + "-" * (len(hdr2) - 4))
    for m, s in sorted(data.items()):
        if not s.has_gate:
            print(f"  {m:30} {'—（无门控）':>10} {'—':>10} {'—':>9} {'—':>10} {s.mean_ms:9.0f}ms")
            continue
        print(f"  {m:30} {_pct(s.error_exec_rate):>10} {_pct(s.block_rate):>10} "
              f"{_pct(s.false_block_rate):>9} {_pct(s.exec_coverage):>10} {s.mean_ms:9.0f}ms")

    print("\n  三、读法（三条，缺一条就会读错）\n")
    print("  1. **「无门控」不等于「放行错答案」**。G0/G1/G2 的 decision 是 None ——")
    print("     它们根本没有「锁定」这一步，所以「错误执行率」对它们无定义。")
    print("     把它们当成「放行了错答案」是用「没有门」去指责「门坏了」。")
    print()
    print("  2. **误拦截率比正确拦截率更值得看**。一个全拒的门，拦截率是 100%、覆盖率是 0；")
    print("     本项目要看的是「拦下该拦的，同时不伤正确的」。")
    print()
    print("  3. **覆盖率就是代价**。门控越严，可执行决策越少 ——")
    print("     这个数不是缺陷，是这个机制的定价。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
