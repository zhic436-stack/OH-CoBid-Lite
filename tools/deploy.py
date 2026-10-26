#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 HAP 装到模拟器并启动到「界面就绪」，一条命令。

## 为什么需要这个

2026-10-27 的十三轮里，装机这件事踩了**四次**，每次的表现和成因都不同：

1. 只是 `hdc install` 超时没退出 —— 其实装成功了；
2. `uninstall` 之后再 `install` **静默不生效**（`bm dump` 查不到 bundle）；
3. 装上了但 `aa start` 对**已在运行的 app 不重启**，跑的还是旧代码；
4. 以上都不行时，**重启模拟器**才恢复。

每一次我都在手工拼这几条命令，然后靠「界面变没变」猜成没成。
四次里至少有两次，我是**先以为装上了、后来发现没装**。

所以把这个流程写死成脚本：它自己判断每一步成没成，不靠人眼。

## 它做的事

    1. 设备在不在；不在就启动模拟器并等它上线
    2. hdc install -r；用 `bm dump` 验证 bundle 真的在
       —— 不在就重启模拟器再试一次（这是唯一被验证过的恢复手段）
    3. aa force-stop → aa start
       —— force-stop 那步是必须的：`aa start` 对已运行的 app 不重启
    4. 轮询 uiLayout，直到界面上出现 `--expect` 指定的文字
       —— 这一步才是「真的到位了」，不是「命令返回 0」

## 用法

    python tools/deploy.py                          # 装起来，等「产品路径分帧」出现
    python tools/deploy.py --expect "开机自检"
    python tools/deploy.py --no-restart              # 不允许重启模拟器（更快，失败就失败）
    python tools/deploy.py --hap <另一个.hap> --bundle <另一个 bundle>

退出码：0 = 装好、启动了、界面出现预期文字；1 = 任一步没成。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEVECO = Path(r"D:\DevEco Studio")
HDC = DEVECO / "sdk" / "default" / "openharmony" / "toolchains" / "hdc.exe"
EMULATOR = DEVECO / "tools" / "emulator" / "Emulator.exe"
INSTANCE = "Mate X7"
TARGET = "127.0.0.1:5555"

DEFAULT_HAP = ROOT / "ohos-app" / "entry" / "build" / "default" / "outputs" / "default" / "entry-default-unsigned.hap"
DEFAULT_BUNDLE = "com.ohcobid.lite.terminal"
DEFAULT_ABILITY = "EntryAbility"


def log(msg: str) -> None:
    print(msg, flush=True)


def run(cmd: list[str], timeout: float = 120.0) -> tuple[int, str]:
    """跑一条命令，返回 (exit, 输出)。超时也算失败，但不会让脚本卡死。"""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return -1, f"超时（{timeout:.0f}s）"


def hdc(*args: str, timeout: float = 120.0) -> tuple[int, str]:
    return run([str(HDC), "-t", TARGET, *args], timeout=timeout)


# ---------------------------------------------------------------- 设备

def device_online() -> bool:
    code, out = run([str(HDC), "list", "targets"], timeout=30)
    return TARGET in out


def start_emulator(wait_s: float = 120.0) -> bool:
    log(f"  [设备] 启动模拟器（最多等 {wait_s:.0f}s）…")
    subprocess.Popen([str(EMULATOR), "-start", INSTANCE],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        if device_online():
            log("  [设备] 已上线")
            # 上线之后系统服务还要几秒才能接 install
            time.sleep(12)
            return True
        time.sleep(3)
    log("  [设备] 等不到上线")
    return False


def restart_emulator() -> bool:
    log("  [设备] 重启模拟器…")
    subprocess.Popen([str(EMULATOR), "-stop", INSTANCE],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(8)
    # 有时 stop 之后进程还在，强制清掉
    run(["taskkill", "/F", "/IM", "Emulator.exe"], timeout=30)
    run(["taskkill", "/F", "/IM", "qemu-system-x86_64.exe"], timeout=30)
    time.sleep(4)
    return start_emulator()


# ---------------------------------------------------------------- 安装

def bundle_installed(bundle: str) -> bool:
    code, out = hdc("shell", f"bm dump -n {bundle}", timeout=60)
    # 查不到时 hdc 会返回一句 error；查到会是一大段 json
    return "error" not in out.lower() and "bundleName" in out


def install_once(hap: Path, bundle: str, timeout: float) -> bool:
    """
    装一次。**不以 hdc 的退出码为准** —— 这个模拟器上 `hdc install` 常常
    把包装好了却不退出（超时），也偶尔退出 0 但根本没装。
    唯一可信的判断是 `bm dump` 能不能查到。
    """
    log(f"  [安装] hdc install -r {hap.name}")
    run([str(HDC), "-t", TARGET, "install", "-r", str(hap)], timeout=timeout)
    time.sleep(3)
    ok = bundle_installed(bundle)
    log(f"  [安装] bm dump {'查得到' if ok else '查不到'} → {'成功' if ok else '失败'}")
    return ok


def ensure_installed(hap: Path, bundle: str, allow_restart: bool, timeout: float) -> bool:
    if not hap.is_file():
        log(f"  [安装] HAP 不存在：{hap}")
        return False

    if install_once(hap, bundle, timeout):
        return True

    if not allow_restart:
        log("  [安装] 失败，且 --no-restart 禁止重试")
        return False

    # 已知唯一可靠的恢复手段：重启模拟器
    log("  [安装] 走恢复路径：重启模拟器再装")
    if not restart_emulator():
        return False
    return install_once(hap, bundle, timeout)


# ---------------------------------------------------------------- 启动与就绪

def launch(bundle: str, ability: str) -> bool:
    # force-stop 是必须的：`aa start` 对已在运行的 app 不会重启，会跑旧代码
    hdc("shell", f"aa force-stop {bundle}", timeout=60)
    time.sleep(3)
    code, out = hdc("shell", f"aa start -a {ability} -b {bundle}", timeout=60)
    ok = "successfully" in out.lower()
    log(f"  [启动] {out.strip().splitlines()[0][:90] if out.strip() else '(无输出)'}")
    return ok


def ui_snapshot() -> str:
    """让模拟器导出一份控件树，返回文件内容（失败返回空串）。"""
    analysis = Path(r"E:\huawei") / INSTANCE / "uiLayout" / "analysis.md"
    run([str(EMULATOR), "-instance", INSTANCE, "-uiLayout"], timeout=60)
    try:
        return analysis.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def wait_ready(expect: str, wait_s: float = 90.0) -> bool:
    """
    轮询控件树，直到出现 `expect`。

    **这一步才是「真的到位了」。** 前面的命令全都返回 0 也可能界面还是旧的 ——
    2026-10-27 就发生过：装完启动，界面与日志都还是上一版，
    因为跑的是之前那个进程。
    """
    log(f"  [就绪] 等界面出现「{expect}」（最多 {wait_s:.0f}s）…")
    deadline = time.monotonic() + wait_s
    last_len = 0
    while time.monotonic() < deadline:
        text = ui_snapshot()
        last_len = len(text)
        if expect in text:
            log("  [就绪] 出现了")
            return True
        time.sleep(5)
    log(f"  [就绪] 等不到（最后一次控件树 {last_len} 字符）")
    return False


# ---------------------------------------------------------------- 入口

def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="装 HAP 到模拟器并启动到界面就绪")
    ap.add_argument("--hap", type=Path, default=DEFAULT_HAP)
    ap.add_argument("--bundle", default=DEFAULT_BUNDLE)
    ap.add_argument("--ability", default=DEFAULT_ABILITY)
    ap.add_argument("--expect", default="产品路径分帧",
                    help="界面上必须出现的文字；用 --expect '' 跳过这一步")
    ap.add_argument("--no-restart", action="store_true",
                    help="安装失败时不重启模拟器（更快，但可能装不上）")
    ap.add_argument("--install-timeout", type=float, default=180.0)
    args = ap.parse_args(argv[1:])

    log(f"部署 {args.hap.name} → {args.bundle}")

    if not device_online() and not start_emulator():
        return 1

    if not ensure_installed(args.hap, args.bundle, not args.no_restart, args.install_timeout):
        log("\n[结果] 安装失败")
        return 1

    if not launch(args.bundle, args.ability):
        log("\n[结果] 启动失败")
        return 1

    if args.expect and not wait_ready(args.expect):
        log("\n[结果] 界面没到位")
        return 1

    log("\n[结果] ✓ 已装好、已启动、界面到位")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
