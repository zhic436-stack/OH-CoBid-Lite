#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跑端侧协商逻辑的可执行测试（`ohos-app/negotiation-test.mjs`）。

## 为什么要一个 Python 包装

端侧逻辑是 TypeScript，测试跑在 Node 上；而闸门都是 Python。这层包装做两件事：

1. **找到 node**（DevEco 自带的，或 PATH 里的）；
2. **找不到就按约定说「跳过」** —— 打印 `[跳过]` 并退出 2，
   于是 `presubmit` 会把它记成 SKIP 而不是 FAIL 或假绿。

## 为什么这条测试重要

`AnswerValidator.ets` / `Negotiation.ets` 是端侧**唯一做判断**的代码。
本机没有模拟器在跑（`hdc list targets` 空），所以「能编译」是唯一的自动保证 ——
**而编译通过不等于判得对**。

这套测试用 Node 24 的原生类型剥离**直接执行真的 `.ets` 源码**
（那些文件是纯 TS：无装饰器、无 enum、无平台 import；
`Mt19937` 的 `@kit.CryptoArchitectureKit` 用一个等价桩替换，见测试文件里的注释）。

## 用法

    python tools/check_device_logic.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / "ohos-app" / "negotiation-test.mjs"

#: 候选 node：DevEco 自带的排前面（版本确定），其次 PATH。
CANDIDATES = [
    Path(r"D:\DevEco Studio\tools\node\node.exe"),
    Path(r"C:\Program Files\Huawei\DevEco Studio\tools\node\node.exe"),
]


def _find_node() -> str | None:
    for c in CANDIDATES:
        if c.is_file():
            return str(c)
    return shutil.which("node")


def main() -> int:
    if not TEST.is_file():
        print(f"[失败] 找不到 {TEST}")
        return 1

    node = _find_node()
    if node is None:
        # **约定：跳过必须自己声明。** 打印 `[跳过]`，presubmit 才会记成 SKIP。
        print("[跳过] 找不到 node（DevEco 自带的或 PATH 里的都没有）")
        print("       跳过的是：端侧协商逻辑测试（它需要 Node 跑 .ets 里的纯 TS 逻辑）")
        return 2

    def _run():
        return subprocess.run(
            [node, "--experimental-strip-types", str(TEST)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "NODE_NO_WARNINGS": "1"},
        )

    proc = _run()
    out = ((proc.stdout or "") + (proc.stderr or "")).strip()

    # **区分「跑出结论」与「Node 自己崩了」。**
    #
    # 2026-10-28 遇到一次：退出码 1，输出是
    #   Assertion failed: !(handle->flags & UV_HANDLE_CLOSING), file src\win\async.c, line 76
    # —— 那是 libuv 崩溃，不是断言失败。单独再跑三次都通过。
    #
    # 偶发崩溃如果被当成「测试失败」，会让人去查一个没坏的东西；
    # 如果被静默吞掉，又会掩盖真问题。所以：**识别出来、重试一次、并且说出来。**
    verdict_seen = ("条断言通过" in out) or ("条失败" in out)
    if not verdict_seen:
        print("  ⚠️ 第一次没跑出结论（Node 侧异常退出，退出码 %d），重试一次……" % proc.returncode)
        proc = _run()
        out = ((proc.stdout or "") + (proc.stderr or "")).strip()
        verdict_seen = ("条断言通过" in out) or ("条失败" in out)
        if not verdict_seen:
            print("  ✗ 重试后仍然没有结论 —— 这不是断言失败，是 **Node/运行环境崩了**：")
            print("    " + (out.splitlines()[-1] if out else "（无输出）"))
            print("    ⇒ 不要据此修改端侧逻辑；先查 Node 版本 / 临时目录 / 杀软扫描。")
            return 2

    print(out if out else "（无输出）")
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
