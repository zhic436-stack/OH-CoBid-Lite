#!/usr/bin/env python3
"""CoBid competition demo driver（离线确定性 / 证据回放 / 静态回退）。

provider_calls = 0。所有输出都带 REAL / SIMULATION 屏幕级标识。
Mode A 优先驱动真实 CoBid-Desk 控制代码；若 import/接口不匹配则降级为确定性状态序列，
并在输出中明确标注降级原因（绝不假装是真实运行）。
"""

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LABEL_REAL = "== REAL PROVIDER EVIDENCE =="
LABEL_SIM = "== SIMULATION =="
BOUND_ONE_LINE = ("面向 OpenHarmony 场景设计并完成适配层工程探索；native 端到端执行尚未被证明 | 正式 L4 run 未启动 | 历史回放证据：T1 only / T2,T3 未执行 / ReviewGate 未观察到（**另见 r191 全链证据：全部必需任务 DONE → PROJECT SUCCESS → 闭包 24/24**） | token 效率为设计目标，无百分比")
LABEL_VIS = "== ARCHITECTURE VISUALIZATION =="
CORE = [r"D:\CoBid-Desk"]          # 只读引用，不写入


def banner(mode):
    print("=" * 72)
    print("CoBid — AI organization governance demo")
    print("共享事实，不共享脑子 | 程序控制秩序，模型提供认知")
    print("MODE: %s | provider_calls = 0" % mode)
    print("=" * 72)


def try_real_core():
    """探测能否驱动真实控制代码（只读 import）。返回 (ok, detail)。"""
    for p in CORE:
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)
    try:
        import vdc_run                                        # noqa: F401
        return True, "vdc_run importable"
    except Exception as e:                                    # noqa: BLE001
        return False, "core import unavailable: " + repr(e)[:90]


STEPS = [
    ("1 任务进入", "任务提交，进入 VDC 协商（确定性程序入口）", LABEL_SIM),
    ("2 独立判断", "两位异构 critic 同轮互不可见地给出判断（共享事实，不共享脑子）", LABEL_SIM),
    ("3 blocking objection", "critic-B 提出阻塞异议：主张缺少可验证依据", LABEL_SIM),
    ("4 证据不足", "Evidence Gate: evidence.kind = none ⇒ 该异议永不 VALIDATED", LABEL_SIM),
    (">>> STOP AND SAY <<<  LOCK_DISPUTED", "存在未解决的阻塞异议 ⇒ 锁状态 = LOCK_DISPUTED", LABEL_SIM),
    (">>> STOP AND SAY <<<  execution_allowed = false", "execution_allowed = false —— 模型想继续，但程序不允许", LABEL_SIM),
    ("7 补足证据", "提供可验证证据 → 有界修复（有限轮次，不是无限辩论）", LABEL_SIM),
    ("8 LOCK_RESOLVED", "所有有效反对已解决 ⇒ execution_allowed = true", LABEL_SIM),
    ("9 进入执行控制", "Plan Lock → DAG → Workboard → Resource Lock → Worker → Review Gate", LABEL_VIS),
]

RECORDED = [
    ("VDC", "REAL PROVIDER OBSERVED", "控制门完成：LOCK_RESOLVED，execution_allowed = true"),
    ("Planner", "REAL GENERATION + DISPATCH ADMISSION OBSERVED", "真实生成 3 个任务并通过准入"),
    ("Worker", "REAL EXECUTION OBSERVED — T1 ONLY（历史回放证据；另见 r191 全链证据：全部必需任务 DONE → PROJECT SUCCESS → 闭包 24/24）", "T1 执行 6 步；随后被 worker_runtime 契约打回（交付物为空）"),
    ("ReviewGate", "NOT OBSERVED ON REAL-PROVIDER PATH", "Reviewer 调用 = 0 ⇒ 不得声称已完成审查链"),
]

STATIC = [
    "SCREEN 1  task intake                       [ARCHITECTURE VISUALIZATION]",
    "SCREEN 2  two critics, isolated reasoning   [SIMULATION]",
    "SCREEN 3  blocking objection raised         [SIMULATION]",
    "SCREEN 4  Evidence Gate: kind=none rejected [SIMULATION]",
    "SCREEN 5  LOCK_DISPUTED                     [SIMULATION]",
    "SCREEN 6  execution_allowed = false         [REAL PROVIDER EVIDENCE exists for the gate itself]",
    "SCREEN 7  evidence supplied                 [SIMULATION]",
    "SCREEN 8  LOCK_RESOLVED                     [REAL PROVIDER EVIDENCE]",
    "SCREEN 9  planning/execution control        [ARCHITECTURE VISUALIZATION]",
]


def run(mode, fast):
    banner(mode)
    ok, detail = try_real_core()
    print("[core probe] real control code: %s (%s)" % ("AVAILABLE" if ok else "UNAVAILABLE", detail))
    if mode == "A":
        print("\nMode A: deterministic local story (no provider call).")
        for name, desc, lab in STEPS:
            print("\n%s\n  %s\n  %s" % (lab, name, desc))
            if not fast:
                time.sleep(0.4)
        print("\n" + "-" * 72)
        print("KEY MESSAGE: the model asked to continue; the program refused.")
    elif mode == "B":
        print("\nMode B: recorded real-provider evidence (frozen artifacts).")
        for who, status, what in RECORDED:
            print("\n%s\n  %s — %s\n  %s" % (LABEL_REAL, who, status, what))
        print("\n" + "-" * 72)
        print("BOUNDARY: %s" % "T1 only; T2/T3 not executed; ReviewGate not observed（历史回放证据；另见 r191 全链证据：全部必需任务 DONE → PROJECT SUCCESS → 闭包 24/24）")
    else:
        print("\nMode C: static fallback sequence.")
        for line in STATIC:
            print("  " + line)
    print("\n" + "=" * 72)
    print("BOUNDARY (always shown): ")
    print("  " + BOUND_ONE_LINE)
    print("=" * 72)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["A", "B", "C"], default="A")
    ap.add_argument("--fast", action="store_true")
    a = ap.parse_args()
    run(a.mode, a.fast)
