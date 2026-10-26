#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在宿主机上编译并运行 frame_codec.c 的单元测试。

为什么单独一个脚本：这个测试**不该需要鸿蒙 SDK、不该需要模拟器**。
frame_codec 是纯函数，本机几毫秒就该跑完。设备验证证明「在模拟器上对」，
这个脚本保证「每次改完 C 代码，本机立刻知道有没有改坏」。

用哪个编译器：
  仓库里的 Zig（.codex-build/zig/.../zig.exe）自带完整 C 前端，
  `zig cc` 就是 clang，不需要另外装 VS 或 MinGW。
  找不到 Zig 时回落到系统里的 gcc / clang / cc。

用法：
    python tools/test_frame_codec_host.py
退出码：0 = 全过；1 = 有失败或编译不通过。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPP_DIR = ROOT / "ohos-app" / "ohcobid-framework" / "src" / "main" / "cpp"

#: Zig 在仓库里是 vendored 的，版本号会随升级变化，所以按 glob 找。
ZIG_GLOBS = (".codex-build/zig/*/zig.exe", ".codex-build/zig/*/zig")


def find_compiler() -> tuple[list[str], str] | None:
    """返回 (命令前缀, 说明)。命令前缀是 list，方便 zig cc 这种两段式。"""
    for pattern in ZIG_GLOBS:
        for cand in ROOT.glob(pattern):
            if cand.is_file():
                return ([str(cand), "cc"], f"zig cc ({cand.name})")
    for name in ("cc", "gcc", "clang"):
        found = shutil.which(name)
        if found:
            return ([found], name)
    return None


def main() -> int:
    src = CPP_DIR / "frame_codec.c"
    test = CPP_DIR / "test_frame_codec.c"
    for p in (src, test):
        if not p.is_file():
            print(f"[失败] 找不到 {p}")
            return 1

    comp = find_compiler()
    if comp is None:
        print("[失败] 找不到 C 编译器（Zig / gcc / clang 都没有）")
        return 1
    cmd_prefix, label = comp
    print(f"[编译] 使用 {label}")

    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / ("t.exe" if os.name == "nt" else "t")
        cmd = cmd_prefix + [
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(CPP_DIR),
            "-o",
            str(exe),
            str(src),
            str(test),
        ]
        print("  " + " ".join(cmd))
        build = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if build.returncode != 0:
            print("[失败] 编译不通过")
            print(build.stdout)
            print(build.stderr)
            return 1
        if build.stderr.strip():
            # -Werror 下不该有 warn；出现了说明编译器没把 -Werror 当回事，也要看见
            print("[告警]")
            print(build.stderr)

        print("\n[运行]")
        run = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(run.stdout, end="")
        if run.stdout.startswith("frame_codec") is False and not run.stdout:
            # 程序没输出说明压根没跑起来（比如 ABI 不对）
            print("[失败] 测试程序没有输出")
            return 1
        if run.stderr.strip():
            print(run.stderr)
        return run.returncode


if __name__ == "__main__":
    sys.exit(main())
