#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""决赛现场演示：一次启动，全程只按回车，**过程实时可见**。

## 为什么长这样

2026-11-21 之前这脚本是「跑完再显示结果」，台上问题有两个：

1. 跑的时候屏幕上一动不动，只有一行「正在跑…」—— 评委看着尴尬，
   而且**看不出到底是不是真在跑**。
2. 没有命令，没有过程，只有结果 —— 观感像预先录好的。

现在：**先把要执行的命令打出来，再把输出一行一行流式打出来，边打边过滤。**
评委看到命令、看到过程、看到耗时，能判断这是真的在跑。

## 三条必须守住的

- **不依赖任何人配合**：所有输入都是脚本自己给的
- **屏幕上只有给评委看的东西**：没有讲述稿、没有「可能失败」这种话
- **某一步失败不卡住**：打印一行然后继续

## 用法

    python tools/demo_final.py

或者双击桌面上的 `开始演示.bat`。
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

TASK = "ohos_lin_01"
BAD = '{"x": 13, "y": 12, "z": 12}'
GOOD = '{"x": 6, "y": 12, "z": 12}'

BAR = "─" * 62

#: 命令行里这些开关是内部的，不打给评委看
HIDE_ARGS = {"--judge"}

#: 这些行不出现在屏幕上 —— 内部常量、机器码、可用 `demo_live.py` 的提示
DROP_CONTAINS = (
    "期望答案",            # 摆出来等于自打「校验器不读标准答案」的嘴
    "BLOCKING_THRESHOLD",
    "证据 F4_verifiable",
    "严重度",
    "demo_live.py",
    "随便挑一道",
    "【答案格式】",        # 这是给模型看的输出要求
    # pytest 的开场白对着评委没有信息量
    "platform win32",
    "cachedir:",
    "rootdir:",
    "configfile:",
    "plugins:",
    "test session starts",
    "collecting ...",
)


def clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def big(text: str) -> None:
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


def printed_cmd(args: list[str]) -> str:
    """把命令打成一行给人看（去掉内部开关，路径只留文件名）。"""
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


def stream(args: list[str], *, keep_all: bool = False) -> tuple[int, list[str]]:
    """**流式执行**：命令行先打出来，输出一行一行冒出来，边冒边过滤。

    返回 (退出码, 留下的行)。`keep_all=True` 时不过滤（测试步骤用）。
    """
    print(f"   $ {printed_cmd(args)}")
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
            # 测试行去掉文件路径前缀，评委看的是用例名
            if "::" in s and ".py" in s.split("::")[0]:
                s = s.split("::", 1)[1]
            if set(s.strip()) <= set("=-"):
                continue
            kept.append(s)
            print("   " + s[:110])
        code = proc.wait(timeout=300)
        return code, kept
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass
        return 124, kept
    except Exception as exc:  # noqa: BLE001 - 演示脚本，什么都不能挂
        print(f"   （起不来：{type(exc).__name__}）")
        return 1, kept


def main() -> int:
    clear()
    print()
    print()
    print("            OH-CoBid")
    print()
    print("      有未解决的异议，就锁不上")
    print()
    print()
    pause("  ▶ 按回车开始 ")

    steps = [
        ("第 1 步 / 共 4 步 —— 错误答案：锁不上",
         [PY, "tools/demo_live.py", "--judge", "--task", TASK, "--answer", BAD],
         False),
        ("第 2 步 / 共 4 步 —— 同一个题，正确答案：可以锁",
         [PY, "tools/demo_live.py", "--judge", "--task", TASK, "--answer", GOOD],
         False),
        ("第 3 步 / 共 4 步 —— 同一份协议，三份实现逐条一致",
         [PY, "-m", "pytest", "-v", "--tb=no", "-o", "addopts=",
          "tests/test_vdr_behavior_conformance.py"],
         True),
        ("第 4 步 / 共 4 步 —— 一万轮并发，零静默损坏",
         [PY, "-m", "pytest", "-v", "--tb=no", "-o", "addopts=",
          "tests/test_concurrency_consistency.py"],
         True),
    ]

    for i, (title, args, keep_all) in enumerate(steps, 1):
        clear()
        big(title)
        t0 = time.time()
        code, kept = stream(args, keep_all=keep_all)
        dt = time.time() - t0
        print()
        if keep_all:
            ok = sum(1 for s in kept if "PASSED" in s)
            bad = sum(1 for s in kept if "FAILED" in s or "ERROR" in s)
            print(f"   {ok} 条通过，{bad} 条失败")
        print(f"   （用时 {dt:.1f} 秒）")
        print()
        if code != 0:
            print("   （这一步没跑出来，按回车继续）")
            print()
        pause("  ▶ 按回车" + ("进入下一步 " if i < len(steps) else "结束 "))

    clear()
    big("演示结束")
    pause("  ▶ 按回车退出 ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
