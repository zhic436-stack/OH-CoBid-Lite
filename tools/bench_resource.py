#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**框架本体的资源开销** —— 外部评审第 10 条。

## 这一组测什么（**A 组：框架本体**）

| 组 | 是否联网 | 测的什么 | 本脚本 |
|---|---|---|---|
| **A** | **否**（Mock validator）| **VDR / 状态机 / 协商流程本身的 CPU 与内存** | ✅ **本文件** |
| B | 是（真实模型）| 端到端延迟，**含模型 API 等待** | ❌ **没有 API 凭据，未做** |

**⇒ 只有 A 组能在这个环境里做。B 组缺凭据 —— 不假装做了。**

## 为什么必须把 A、B 分开

模型 API 的等待时间（秒级）会**完全淹没**框架本身的 CPU 开销（毫秒级）。
把它们混在一张表里，等于用「网络延迟」冒充「框架开销」。

**⇒ 本脚本只报 A 组，且在报告里明写「不含任何模型调用」。**

## 指标口径（评审要求逐条注明）

| 指标 | 口径 |
|---|---|
| CPU | **单核百分比**（`psutil.Process.cpu_percent()` 上限 100% × 核数） |
| RSS | **进程 RSS**（不是系统内存；含 Python 解释器基线） |
| 增量内存 | 跑之前的 RSS 基线 → 跑后的 RSS，**差值** |
| 延迟 | 每次 `run_vdr` 的墙钟时间，报 P50 / P95 / P99 |
| 每 Agent 开销 | 总时间 / Agent 数 |
| 成功率 | 记录 `lock_allowed` / 异常数 —— **不许用可靠性换低开销** |

## 冷启动 vs 稳定运行

- **冷启动**：每档第一轮，包含 `import` 后的首次分配；
- **稳定运行**：之后的轮次，**报告只采用稳定期的数据**（冷启动单列）。

## 用法

    python tools/bench_resource.py
    python tools/bench_resource.py --agents 2,4,8 --rounds 60 --md
"""

from __future__ import annotations

import gc
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import psutil  # noqa: E402

from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind  # noqa: E402
from ohcobid.protocol.vdr import Objection, run_vdr  # noqa: E402

OUT_DIR = ROOT / "results" / "resource-bench"


# ────────────────────────────────────────────────────────────────
# 被测负载：**纯规则，零模型调用**
# ────────────────────────────────────────────────────────────────
#: validator 被调用的次数 —— **这才是真正的「计算量」**。
#: 外部评审要的是「每 Agent 平均开销」，但本项目里真正决定工作量的是
#: **checker 数**（`agents - 1`），不是 agent 数。所以两个都记。
_VALIDATOR_CALLS = {"n": 0}


def _failing(_answer: object) -> CheckOutcome:
    """永远判错 —— 保证每一轮都产生 N 条阻断性异议（最坏路径）。"""
    _VALIDATOR_CALLS["n"] += 1
    return CheckOutcome(
        ok=False, kind=FatalErrorKind.F4_VERIFIABLE, reason="bench: 答案与规则不符"
    )


def _revise_fail(_t: Objection, answer: object) -> object:
    """修正永远失败 —— 逼系统走完「验证 → 阻断 → 尝试修正 → 归档」全链路。"""
    return answer


def one_round(agent_count: int, task_id: str = "bench") -> tuple[float, bool, int]:
    """跑一次完整 VDR。返回 (耗时秒, 是否允许锁, 异议条数)。"""
    checkers = tuple(f"agent_{chr(ord('B') + i)}" for i in range(agent_count - 1))
    t0 = time.perf_counter()
    rec = run_vdr(
        task_id=task_id,
        proposer="agent_A",
        original_answer={"value": 1},
        checkers=checkers,
        validator=_failing,
        revise=_revise_fail,
        resolution_budget=1,
    )
    dt = time.perf_counter() - t0
    return dt, bool(rec.lock_allowed), len(rec.objections)


# ────────────────────────────────────────────────────────────────
# 采样
# ────────────────────────────────────────────────────────────────
def bench(agent_count: int, rounds: int) -> dict:
    proc = psutil.Process(os.getpid())

    gc.collect()
    rss_before = proc.memory_info().rss
    rss_samples: list[int] = []
    latencies: list[float] = []
    locked = 0
    errors = 0

    # **CPU 用 cpu_times 差值**，不用 `cpu_percent(interval=None)`。
    #
    # 为什么换：`cpu_percent(interval=None)` 算的是「上次调用到现在的平均」，
    # 而循环里两次采样之间的间隔极短（微秒级），分母不稳定 ——
    # 实测出现 **4339%**（18 核上限 1800%），是测量假象。
    #
    # **cpu_times 的差值是确定的**：跑了多少 CPU 秒就是多少。
    cpu0 = proc.cpu_times()
    wall0 = time.perf_counter()

    _VALIDATOR_CALLS["n"] = 0

    # **冷启动单列**：第一轮
    cold_start: float | None = None
    for i in range(rounds):
        try:
            dt, ok, _n = one_round(agent_count)
        except BaseException:                  # noqa: BLE001
            errors += 1
            continue
        if i == 0:
            cold_start = dt
        else:
            latencies.append(dt)               # 稳定期只算后面的
        if ok:
            locked += 1
        rss_samples.append(proc.memory_info().rss)

    wall_elapsed = time.perf_counter() - wall0
    cpu1 = proc.cpu_times()
    cpu_used = (cpu1.user - cpu0.user) + (cpu1.system - cpu0.system)

    gc.collect()
    rss_after = proc.memory_info().rss
    stable = latencies or [cold_start or 0.0]

    def pct(xs: list[float], p: float) -> float:
        s = sorted(xs)
        k = max(0, min(len(s) - 1, int(round((p / 100.0) * (len(s) - 1)))))
        return s[k]

    return {
        "agents": agent_count,
        # **真正决定计算量的是 checkers 数，不是 agents 数**：
        # `run_vdr` 每轮对**每个 checker** 跑一次 validator，所以
        #   agents=2 -> 1 个 checker；agents=4 -> 3 个；agents=8 -> 7 个。
        # 规模比是 1 : 3 : 7，不是 2 : 4 : 8。
        "checkers": agent_count - 1,
        "validator_calls_total": _VALIDATOR_CALLS["n"],
        "validator_calls_per_round": _VALIDATOR_CALLS["n"] / rounds if rounds else 0.0,
        "rounds": rounds,
        "errors": errors,
        "locked": locked,
        "lock_rate": locked / rounds if rounds else 0.0,
        "cold_start_ms": (cold_start or 0.0) * 1000.0,
        "latency_ms": {
            "mean": statistics.fmean(stable) * 1000.0,
            "p50": pct(stable, 50) * 1000.0,
            "p95": pct(stable, 95) * 1000.0,
            "p99": pct(stable, 99) * 1000.0,
            "max": max(stable) * 1000.0,
        },
        # **单核百分比**：用了多少 CPU 秒 / 墙钟秒 × 100。
        # 100% = 占满一个核；并发时可能 > 100%（多核并行）。
        "cpu": {
            "total_seconds": cpu_used,
            "wall_seconds": wall_elapsed,
            "single_core_percent": (cpu_used / wall_elapsed * 100.0) if wall_elapsed else 0.0,
            "per_round_ms": (cpu_used / rounds * 1000.0) if rounds else 0.0,
        },
        "rss_mb": {
            "before": rss_before / 1024 / 1024,
            "after": rss_after / 1024 / 1024,
            "mean": statistics.fmean(rss_samples) / 1024 / 1024 if rss_samples else 0.0,
            "peak": max(rss_samples) / 1024 / 1024 if rss_samples else 0.0,
            "delta": (rss_after - rss_before) / 1024 / 1024,
        },
        "per_agent_us": (statistics.fmean(stable) * 1_000_000.0 / agent_count),
    }


def main(argv: list[str]) -> int:
    agents = [2, 4, 8]
    # **轮数必须足够大**：Windows 上 `cpu_times()` 的分辨率约 15.6ms，
    # 单轮只要 0.1–1.5ms ⇒ 60 轮总 CPU 时间（~5ms）**低于计时器分辨率**，
    # 读出来会是 0 或乱跳。
    # 2,000 轮在 8 Agent 档约 1.8s，足够让差值稳定。
    rounds = 2000
    as_md = "--md" in argv
    for i, a in enumerate(argv):
        if a == "--agents" and i + 1 < len(argv):
            agents = [int(x) for x in argv[i + 1].split(",")]
        if a == "--rounds" and i + 1 < len(argv):
            rounds = int(argv[i + 1])

    print("=" * 78)
    print("框架本体资源开销（**A 组：Mock，零模型调用、零网络**）")
    print("=" * 78)
    print(f"  Python  : {sys.version.split()[0]}")
    print(f"  OS      : {platform.platform()}")
    print(f"  机器    : {platform.machine()} / {psutil.cpu_count(logical=True)} 逻辑核")
    print(f"  内存    : {psutil.virtual_memory().total / 1024 ** 3:.1f} GB")
    print(f"  设置    : agents={agents} rounds={rounds}")
    print("  ⚠️  **本组不含任何模型调用** —— API 等待时间不在这张表里。")
    print()

    results = []
    for a in agents:
        r = bench(a, rounds)
        results.append(r)
        print(f"  agents={a:2d}（{r['checkers']} 个 checker）  冷启动 {r['cold_start_ms']:6.2f}ms  "
              f"P50 {r['latency_ms']['p50']:6.3f}  P95 {r['latency_ms']['p95']:6.3f}  "
              f"P99 {r['latency_ms']['p99']:6.3f} ms")
        print(f"              CPU {r['cpu']['single_core_percent']:6.1f}%（单核当量）"
              f" = {r['cpu']['per_round_ms']:6.2f}ms/轮"
              f"   RSS 增量 {r['rss_mb']['delta']:+7.2f}MB  峰值 {r['rss_mb']['peak']:.1f}MB"
              f"   每 Agent {r['per_agent_us']:7.1f}µs")
        print(f"              锁不上 {rounds - r['locked']}/{r['rounds']}  异常 {r['errors']}")
        print()

    # 保存原始数据
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "group-a-framework.json"
    payload = {
        "group": "A",
        "desc": "框架本体开销：Mock validator，零模型调用、零网络",
        "env": {
            "python": sys.version.split()[0],
            "os": platform.platform(),
            "machine": platform.machine(),
            "cpu_logical": psutil.cpu_count(logical=True),
            "mem_total_gb": round(psutil.virtual_memory().total / 1024 ** 3, 2),
        },
        "settings": {"agents": agents, "rounds": rounds},
        "metrics_note": {
            "cpu": "cpu_times 差值：单核当量百分比 = CPU 秒/墙钟秒×100（100%=占满一核）",
            "rss": "进程 RSS，含 Python 解释器基线",
            "latency": "墙钟，仅框架内计算，不含任何网络等待",
        },
        "results": results,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  原始数据：{out.relative_to(ROOT).as_posix()}")

    # **回归闸门**：`--check` 时按上限判定，超了就红。
    #
    # 阈值刻意设得**宽松**（当前实测的 5–8 倍）—— 它的用途不是「卡性能」，
    # 是**发现数量级退化**（比如某次改动把 O(n) 变成 O(n²)）。
    # 太紧的阈值会在不同机器上误报。
    if "--check" in argv:
        LIMITS = [
            ("RSS 峰值", lambda r: r["rss_mb"]["peak"], 128.0, "MB"),
            ("P95（8 Agent）", lambda r: r["latency_ms"]["p95"], 50.0, "ms"),
            ("异常数", lambda r: r["errors"], 0, "次"),
        ]
        bad = []
        print("  ── 回归闸门（上限取实测的 5–8 倍，只抓数量级退化）──")
        for name, get, cap, unit in LIMITS:
            for r in results:
                v = get(r)
                ok = v <= cap
                print(f"    {'✓' if ok else '✗'} agents={r['agents']} {name} = "
                      f"{v:.2f}{unit}（上限 {cap}{unit}）")
                if not ok:
                    bad.append(f"agents={r['agents']} {name}={v:.2f}{unit} > {cap}{unit}")
        if bad:
            print(f"\n  ✗ {len(bad)} 项超上限：")
            for b in bad:
                print("    · " + b)
            return 2

    if as_md:
        print()
        print("| Agent 数 | 冷启动 ms | P50 ms | P95 ms | P99 ms | CPU 单核% | CPU ms/轮 | RSS 增量 MB | 每 Agent µs |")
        print("|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for r in results:
            print(f"| {r['agents']} | {r['cold_start_ms']:.2f} | {r['latency_ms']['p50']:.3f} | "
                  f"{r['latency_ms']['p95']:.3f} | {r['latency_ms']['p99']:.3f} | "
                  f"{r['cpu']['single_core_percent']:.1f} | {r['cpu']['per_round_ms']:.2f} | "
                  f"{r['rss_mb']['delta']:+.2f} | {r['per_agent_us']:.1f} |")

    # **不预设「8 Agent 也必须很轻」** —— 只提示哪一档出现了非线性
    # **可测性检查**：总 CPU 时间必须远大于计时器分辨率
    print()
    print("  ── 可测性 ──────────────────────────────────────────────")
    for r in results:
        total_ms = r["cpu"]["total_seconds"] * 1000.0
        ok = total_ms >= 100.0
        print(f"    agents={r['agents']:2d} 总 CPU 时间 {total_ms:8.1f}ms  "
              + ("✓ 远大于计时器分辨率（~15.6ms）" if ok else "⚠️ 太短，CPU 百分比不可信"))

    print()
    print("  ── 规模效应（只陈述，不美化）──────────────────────────────")
    for prev, cur in zip(results, results[1:]):
        v_scale = (cur["validator_calls_per_round"]
                   / prev["validator_calls_per_round"]
                   if prev["validator_calls_per_round"] else 0)
        c_scale = cur["checkers"] / prev["checkers"]
        d_p50 = cur["latency_ms"]["p50"] / prev["latency_ms"]["p50"] if prev["latency_ms"]["p50"] else 0
        print(f"    {prev['agents']}→{cur['agents']}："
              f"**checker ×{c_scale:.2f} → validator 调用 ×{v_scale:.2f}**"
              f"（每轮 {prev['validator_calls_per_round']:.0f} → "
              f"{cur['validator_calls_per_round']:.0f} 次）；P50 ×{d_p50:.2f}  "
              + ("✓ 计算量线性于 checker" if abs(v_scale - c_scale) / c_scale < 0.15
                 else "⚠️ 计算量与 checker 不成比例"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
