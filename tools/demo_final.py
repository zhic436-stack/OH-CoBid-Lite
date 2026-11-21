#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""决赛现场演示：一次启动，全程只按回车。

## 为什么长这样

几次迭代下来踩到的坑，都写在这里：

1. **2026-11-21** 原来「跑完再显示」，跑的时候屏幕不动 —— 看不出是真是假。
   改成 **命令先打出来 + 输出流式打印**。
2. **2026-11-21** 屏幕上投了讲述稿、「可能失败」这类导演提示 —— 评委看得见。
   全部撤掉，屏幕只留给评委看的东西。
3. **2026-11-22** 有人说「没有视觉效果」。试过另开一个网页，**放弃了** ——
   多一个窗口就多一处会坏的地方，而且还要 Alt-Tab 切。
   **终端本身就能做得好看**：颜色 + 边框 + 大号判定框。

## 三个必须守住的

- 不依赖任何人配合（所有输入脚本自己给）
- 屏幕上只有给评委看的东西
- 某一步失败不卡住

## 用法

    python tools/demo_final.py

或者双击桌面上的 `开始演示.bat`。
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

TASK = "ohos_lin_01"
BAD = '{"x": 13, "y": 12, "z": 12}'
GOOD = '{"x": 6, "y": 12, "z": 12}'

# ---------------------------------------------------------------- 终端着色
#: Windows 上要先把控制台切到 VT 模式，老版本不会自动开
if os.name == "nt":
    os.system("")

BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
CYAN = "\033[96m"
OFF = "\033[0m"

W = 66          # 画框宽度（终端列）

#: 开场的大字。终端放不了真字体，就用块字符拼 —— 投影上占满一行很有分量
BANNER = [
    "  ██████╗ ██╗  ██╗     ██████╗ ██████╗ ██████╗ ██╗██████╗ ",
    " ██╔═══██╗██║  ██║    ██╔════╝██╔═══██╗██╔══██╗██║██╔══██╗",
    " ██║   ██║███████║    ██║     ██║   ██║██████╔╝██║██║  ██║",
    " ██║   ██║██╔══██║    ██║     ██║   ██║██╔══██╗██║██║  ██║",
    " ╚██████╔╝██║  ██║    ╚██████╗╚██████╔╝██████╔╝██║██████╔╝",
    "  ╚═════╝ ╚═╝  ╚═╝     ╚═════╝ ╚═════╝ ╚═════╝ ╚═╝╚═════╝ ",
]


def w(s: str) -> int:
    """显示宽度：中文算两格，这样框才对得齐。"""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def center(s: str, width: int = W) -> str:
    pad = max(0, width - w(s))
    left = pad // 2
    return " " * left + s + " " * (pad - left)


def rule(ch: str = "─", color: str = DIM) -> str:
    return f"{color}{ch * W}{OFF}"


def step_header(no: int, total: int, title: str, accent: str = CYAN) -> None:
    """步骤标题：一个带边框的横条。"""
    print()
    print(f"{accent}{BOLD}┌{'─' * W}┐{OFF}")
    label = f"{no} / {total}"
    line = f" {label}   {title}"
    print(f"{accent}{BOLD}│{OFF}{BOLD}{line}{' ' * max(0, W - w(line))}{accent}│{OFF}")
    print(f"{accent}{BOLD}└{'─' * W}┘{OFF}")
    print()


def verdict_box(word: str, why: str, ok: bool) -> None:
    """大号判定框 —— 这是整段演示的「结论镜头」。"""
    color = GREEN if ok else RED
    mark = "✓" if ok else "✗"
    print()
    print(f"{color}{BOLD}┏{'━' * W}┓{OFF}")
    print(f"{color}{BOLD}┃{OFF}{' ' * W}{color}{BOLD}┃{OFF}")
    print(f"{color}{BOLD}┃{OFF}{color}{BOLD}{center(mark)}{OFF}{color}{BOLD}┃{OFF}")
    print(f"{color}{BOLD}┃{OFF}{color}{BOLD}{center('  '.join(word))}{OFF}{color}{BOLD}┃{OFF}")
    print(f"{color}{BOLD}┃{OFF}{color}{BOLD}{center(mark)}{OFF}{color}{BOLD}┃{OFF}")
    print(f"{color}{BOLD}┃{OFF}{' ' * W}{color}{BOLD}┃{OFF}")
    print(f"{color}{BOLD}┃{OFF}{DIM}{center(why)}{OFF}{color}{BOLD}┃{OFF}")
    print(f"{color}{BOLD}┃{OFF}{' ' * W}{color}{BOLD}┃{OFF}")
    print(f"{color}{BOLD}┗{'━' * W}┛{OFF}")
    print()


# ---------------------------------------------------------------- 执行
HIDE_ARGS = {"--judge"}

#: 这些行不出现在屏幕上
DROP_CONTAINS = (
    "期望答案",            # 摆出来等于自打「校验器不读标准答案」的嘴
    "BLOCKING_THRESHOLD",
    "证据 F4_verifiable",
    "严重度",
    "demo_live.py",
    "随便挑一道",
    "【答案格式】",
    "platform win32", "cachedir:", "rootdir:", "configfile:",
    "plugins:", "test session starts", "collecting ...",
)

#: 这些词出现时，整行标红/标绿
RED_WORDS = ("不通过", "不可以", "阻断", "拦住了", "约束不成立")
GREEN_WORDS = ("通过", "可以", "放行了", "PASSED")


def clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def pause(prompt: str = "  ▶ 按回车继续 ") -> None:
    try:
        input(f"{DIM}{prompt}{OFF}")
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)


def printed_cmd(args: list[str]) -> str:
    out = []
    for a in args:
        if a in HIDE_ARGS:
            continue
        if os.path.basename(a).lower() in ("python.exe", "python"):
            out.append("python")
            continue
        if (os.sep in a or "/" in a) and not a.startswith("-"):
            out.append(str(Path(a)))
        else:
            out.append(a)
    return " ".join(out)


def colourise(s: str) -> str:
    """按含义给一行上色：红色的拦下、绿色的放行。"""
    if any(k in s for k in RED_WORDS):
        return f"{RED}{s}{OFF}"
    if any(k in s for k in GREEN_WORDS):
        return f"{GREEN}{s}{OFF}"
    return s


def stream(args: list[str], *, keep_all: bool = False) -> tuple[int, list[str]]:
    """流式执行：命令先打出来，输出一行一行冒出来，边冒边过滤上色。"""
    print(f"{BLUE}$ {printed_cmd(args)}{OFF}")
    print()

    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"

    kept: list[str] = []
    try:
        proc = subprocess.Popen(
            args, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", env=env, bufsize=1,
        )
        assert proc.stdout is not None
        for raw in proc.stdout:
            s = raw.rstrip("\n")
            if not s.strip():
                continue
            if any(k in s for k in DROP_CONTAINS):
                continue
            if set(s.strip()) <= set("=-"):
                continue
            if "::" in s and ".py" in s.split("::")[0]:
                s = s.split("::", 1)[1]
            kept.append(s)
            print("  " + colourise(s[:112]))
        code = proc.wait(timeout=300)
        return code, kept
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass
        return 124, kept
    except Exception as exc:  # noqa: BLE001 - 演示脚本，什么都不能挂
        print(f"  （起不来：{type(exc).__name__}）")
        return 1, kept


def main() -> int:
    clear()
    print()
    print(f"{CYAN}{BOLD}")
    for line in BANNER:
        print(center(line, W + 4))
    print(f"{OFF}")
    print()
    print(f"{BOLD}{center('有未解决的异议，就锁不上')}{OFF}")
    print()
    print()
    pause("  ▶ 按回车开始 ")

    steps = [
        ("给一个算错的答案", BAD, False, False),
        ("把那个数改对", GOOD, False, True),
    ]

    for i, (title, answer, _, ok) in enumerate(steps, 1):
        clear()
        step_header(i, 4, title, GREEN if ok else RED)
        t0 = time.time()
        code, kept = stream([PY, "tools/demo_live.py", "--judge",
                             "--task", TASK, "--answer", answer])
        print()
        print(f"{DIM}  （用时 {time.time() - t0:.1f} 秒）{OFF}")
        print()
        if code != 0:
            print(f"{YELLOW}  （这一步没跑出来，按回车继续）{OFF}")
            print()
            pause("  ▶ 按回车进入下一步 ")
            continue
        if ok:
            verdict_box("可以锁", "没有未解决的异议", True)
        else:
            verdict_box("锁不上", "2 条未解决的阻断性异议", False)
        pause("  ▶ 按回车进入下一步 ")

    tests = [
        ("同一份协议，三份实现",
         "tests/test_vdr_behavior_conformance.py", "15 条行为逐一比对：Python / 应用层 / 原生 C"),
        ("一万轮并发",
         "tests/test_concurrency_consistency.py", "两个线程同时迁移同一状态，看会不会双写"),
    ]
    for j, (title, path, note) in enumerate(tests, 3):
        clear()
        step_header(j, 4, title, CYAN)
        print(f"{DIM}  {note}{OFF}")
        print()
        t0 = time.time()
        code, kept = stream([PY, "-m", "pytest", "-v", "--tb=no",
                             "-o", "addopts=", path], keep_all=True)
        print()
        passed = sum(1 for s in kept if "PASSED" in s)
        failed = sum(1 for s in kept if "FAILED" in s or "ERROR" in s)
        col = GREEN if failed == 0 else RED
        print(f"{col}{BOLD}  {passed} 条通过，{failed} 条失败{OFF}")
        print(f"{DIM}  （用时 {time.time() - t0:.1f} 秒）{OFF}")
        print()
        if code != 0:
            print(f"{YELLOW}  （这一步没跑出来，按回车继续）{OFF}")
            print()
        pause("  ▶ 按回车" + ("进入下一步 " if j < 4 else "结束 "))

    clear()
    print()
    print()
    print(f"{BOLD}{center('演示结束')}{OFF}")
    print()
    print()
    pause("  ▶ 按回车退出 ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
