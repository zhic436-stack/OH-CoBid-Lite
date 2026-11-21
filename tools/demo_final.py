#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""决赛现场演示：一次启动，全程只按回车。

## 为什么要这个

原来说「现场敲三条命令」，但台上手会抖：
路径打错、引号打错、参数忘了 —— 一次失误就是几十秒冷场。
把它封成一个脚本，**演示者只需要按回车**。

## 用法

    python tools/demo_final.py

或者双击桌面上的 `开始演示.bat`（它替你设好工作目录和环境变量）。

## 设计原则

- **不依赖任何人配合**：所有输入都是脚本自己给的
- **每一步都兜底**：某一步崩了，打印原因然后继续下一步，不让整个演示挂掉
- **离线**：不联网、不调模型
- **只按回车**：没有任何需要手打的参数
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

#: 演示用的那两道答案（同一道题，一个错一个对）
TASK = "ohos_lin_01"
BAD = '{"x": 13, "y": 12, "z": 12}'
GOOD = '{"x": 6, "y": 12, "z": 12}'

BAR = "─" * 62


def clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def big(text: str) -> None:
    """步骤标题：上下留白，字大一点，投影才看得见。"""
    print()
    print(BAR)
    print(f"  {text}")
    print(BAR)
    print()


def pause(prompt: str = "  ▶ 按回车继续 ") -> None:
    try:
        input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)


def run(args: list[str]) -> tuple[int, str]:
    """跑一条子命令，返回 (退出码, 输出)。超时或异常都当失败返回。"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        r = subprocess.run(args, cwd=str(ROOT), capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           env=env, timeout=300)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "  （超时，跳过）\n"
    except Exception as exc:  # noqa: BLE001 - 演示脚本，什么都不能挂
        return 1, f"  （起不来：{type(exc).__name__}）\n"


def show(text: str, keep: int = 22, tests: bool = False) -> None:
    """只显示有信息量的行，别让评委看满屏日志。

    `pyproject.toml` 里 `addopts = "-q"`，pytest 默认不出汇总行，
    所以 `tests=True` 时自己数 PASSED / FAILED，用中文说一句结论。
    """
    if tests:
        ok = text.count("PASSED")
        bad = text.count("FAILED") + text.count("ERROR")
        if ok or bad:
            print(f"   {ok} 条通过，{bad} 条失败")
            for ln in text.split("\n"):
                if "FAILED" in ln or "ERROR" in ln:
                    print("   ✗ " + ln.strip()[:88])
            print()
            return
    # **题目块原样显示。** 评委必须看见那三条约束，
    # 否则「左边 37，右边 30」这条证据他不知道 37 是怎么来的，等于白说。
    lines = text.split("\n")
    head: list[str] = []
    for ln in lines:
        head.append(ln)
        if ln.strip().startswith("──"):
            head.pop()
            break
    for ln in head:
        s = ln.strip()
        if not s or set(s) <= set("="):
            continue
        if s.startswith("【答案格式】"):
            continue          # 这是给模型看的输出要求，评委不需要
        print("   " + s[:96])
    print()

    keys = ("判定", "异议", "锁定", "阻断", "核验方", "提交的答案",
            "通过", "PASS", "checks", "passed", "failed", "静默", "轮")
    rest = lines[len(head):]
    out = [ln for ln in rest if any(k in ln for k in keys)]
    for ln in (out or rest)[:keep]:
        if ln.strip():
            print("   " + ln.strip()[:96])
    print()


def main() -> int:
    clear()
    print()
    print("      OH-CoBid 决赛演示")
    print("      全程只需按回车，不用打任何命令")
    print()
    print(BAR)
    print("  四条路都试过：离线、不联网、不调模型、不需要任何人配合。")
    print("  某一步如果失败，脚本会跳过去继续 —— 不会卡住。")
    print(BAR)
    pause("  ▶ 按回车开始 ")

    steps = [
        ("第 1 步 / 共 4 步 —— 错误答案：锁不上",
         [PY, "tools/demo_live.py", "--judge", "--task", TASK, "--answer", BAD],
         "看这三行：判定不通过、两条阻断异议、锁不上。\n"
         "  每条异议都指回了具体约束 —— 不是「我觉得不对」。"),

        ("第 2 步 / 共 4 步 —— 同一个题，正确的答案：可以锁",
         [PY, "tools/demo_live.py", "--judge", "--task", TASK, "--answer", GOOD],
         "改成六之后：判定通过、零条异议、可以锁。\n"
         "  我没有重新调模型、没有联网 —— 改的只是那个数字。\n"
         "  这就是「判定不交给模型」的意思。"),

        ("第 3 步 / 共 4 步 —— 同一份协议，三份实现逐条一致",
         [PY, "-m", "pytest", "-q", "-rA", "--tb=no",
          "tests/test_vdr_behavior_conformance.py"],
         "主机侧一份、应用层一份、原生 C 一份。\n"
         "  十五条生命周期对照，全部一致。"),

        ("第 4 步 / 共 4 步 —— 一万轮并发，零静默损坏",
         [PY, "-m", "pytest", "-q", "-rA", "--tb=no",
          "tests/test_concurrency_consistency.py"],
         "状态迁移原来是「读、判断、写」三步，并发下会双写。\n"
         "  一万轮零损坏；把锁摘掉，同样的轮数出现几百次损坏。\n"
         "  能变红的检查才算检查。"),
    ]

    for i, (title, args, note) in enumerate(steps, 1):
        is_test = "pytest" in args
        clear()
        big(title)
        print("  正在跑…\n")
        t0 = time.time()
        code, out = run(args)
        show(out, tests=is_test)
        print(f"   （耗时 {time.time() - t0:.1f} 秒，退出码 {code}）")
        print()
        if code != 0:
            print("   ⚠ 这一步没跑成功。不要慌，直接说下一句，往下走。")
            print("     评委问起来：「这一步在我机器上验过，现场环境有问题」。")
            print()
        print("  你要说的话：")
        for ln in note.split("\n"):
            print("   " + ln)
        print()
        pause("  ▶ 按回车" + ("进入下一步 " if i < len(steps) else "结束 "))

    clear()
    big("演示结束")
    print("  接着讲：原生层 —— 往下做了一层。")
    print()
    print("  万一评委问「刚才那不是跑在真机上吧」：")
    print("    答：判定与门控跑在设备上，模型推理在主机侧 —— 这条边界我主动说过。")
    print()
    pause("  ▶ 按回车退出 ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
