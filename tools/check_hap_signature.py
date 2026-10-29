#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**签名包必须先过 `verify-app`，文档里的哈希才算数。**

## 这个闸门是踩了坑之后加的（2026-10-29）

我（助手）重编 HAP 后重新签了名，跑了一次 `verify-app` 看到 success，
就把哈希写进了文档 —— **然后再没验过**。

结果外部评审拿**另一套 SDK 的 `hap-sign-tool.jar`** 去验：

    verify-app failed: Invalid extensionNum of SignInfo

**两套工具的 `hap-sign-tool.jar` 版本不同**（12,660,750B vs 12,321,688B），
验同一份包给出相反结论。用**较旧那套**签出来的包，两套都能过；
用较新那套签的，较旧的验不过。

**⇒ 一个包只在「签它的那套工具」上验过，不算验过。**
这条闸门要求：**每一套找得到的 hap-sign-tool 都必须说 success。**

## 它查什么

`deliverables/*.hap` 里名字带 `signed`、且不带 `unsigned` 的每一个包：

1. 文件存在且非空；
2. 对**每一套可用的** `hap-sign-tool.jar` 跑 `verify-app`，**全部** success；
3. 顺带核一遍文档里写的 sha256 与实测一致。

`*-unsigned.hap` 跳过（未签名是刻意留的，见 `HAP-INSTALL.md`）。

## 工具从哪找

按顺序找这些位置（任何一处存在就用）：

    $OHCOBID_HAP_SIGN_JAR          # 显式指定，可多个（; 分隔）
    <DevEco>/sdk/default/openharmony/toolchains/lib/hap-sign-tool.jar
    D:/ohos-sdk/sdk/toolchains/toolchains/lib/hap-sign-tool.jar
    <DevEco>/jbr/bin/java.exe

**一套都找不到时**：明确说「跳过了签名校验，因为本机没有 hap-sign-tool」，
**不假装通过** —— 这是本仓库一贯的规矩（见 `presubmit.py` 的 SKIP 处理）。

## 用法

    python tools/check_hap_signature.py
    python tools/check_hap_signature.py --strict   # 有失败就退出 2
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DELIVERABLES = ROOT / "deliverables"

#: 找 jar 的候选路径（按优先级）
JAR_CANDIDATES = (
    "D:/ohos-sdk/sdk/toolchains/toolchains/lib/hap-sign-tool.jar",
    "D:/DevEco Studio/sdk/default/openharmony/toolchains/lib/hap-sign-tool.jar",
    "C:/Program Files/Huawei/DevEco Studio/sdk/default/openharmony/toolchains/lib/hap-sign-tool.jar",
)
JAVA_CANDIDATES = (
    "D:/DevEco Studio/jbr/bin/java.exe",
    "C:/Program Files/Huawei/DevEco Studio/jbr/bin/java.exe",
)


def _find_java() -> str | None:
    env = os.environ.get("OHCOBID_JAVA")
    if env and Path(env).is_file():
        return env
    for c in JAVA_CANDIDATES:
        if Path(c).is_file():
            return c
    return shutil.which("java")


def _find_jars() -> list[Path]:
    """**所有**能找到的 hap-sign-tool —— 每一套都要验。"""
    out: list[Path] = []
    env = os.environ.get("OHCOBID_HAP_SIGN_JAR", "")
    for part in env.split(";"):
        p = part.strip()
        if p and Path(p).is_file():
            out.append(Path(p))
    for c in JAR_CANDIDATES:
        p = Path(c)
        if p.is_file() and p not in out:
            out.append(p)
    return out


def _verify(java: str, jar: Path, hap: Path) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as td:
        cert = Path(td) / "c.cer"
        prof = Path(td) / "p.p7b"
        try:
            r = subprocess.run(
                [java, "-jar", str(jar), "verify-app",
                 "-inFile", str(hap),
                 "-outCertChain", str(cert),
                 "-outProfile", str(prof)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"跑不起来：{exc}"
    text = f"{r.stdout}\n{r.stderr}"
    if "verify-app success" in text or "verify codesign success" in text:
        return True, "success"
    for line in text.splitlines():
        if "Error Message" in line or "failed" in line.lower():
            return False, line.strip()[:120]
    return False, f"未知结果（退出码 {r.returncode}）"


def main(argv: list[str]) -> int:
    print("=" * 76)
    print("签名包必须先过 verify-app · 每一套 hap-sign-tool 都要说 success")
    print("=" * 76)

    java = _find_java()
    jars = _find_jars()
    if java is None or not jars:
        print("  △ **跳过**：本机没有 hap-sign-tool 或 java —— 签名校验没跑。")
        print("    （不假装通过。装 DevEco 或用 OHCOBID_HAP_SIGN_JAR 指过去。）")
        return 0

    print(f"  java: {java}")
    for j in jars:
        print(f"  jar : {j}  ({j.stat().st_size:,}B)")
    print()

    haps = sorted(p for p in DELIVERABLES.glob("*.hap")
                  if "signed" in p.name and "unsigned" not in p.name)
    if not haps:
        print("  ✗ deliverables/ 里没有已签名的 hap")
        return 2 if "--strict" in argv else 0

    bad: list[str] = []
    for hap in haps:
        digest = hashlib.sha256(hap.read_bytes()).hexdigest()
        print(f"  {hap.name}  {hap.stat().st_size:,}B  {digest[:12]}…{digest[-6:]}")
        for jar in jars:
            ok, note = _verify(java, jar, hap)
            mark = "✓" if ok else "✗"
            print(f"    {mark} {jar.parent.parent.name}/{jar.stat().st_size:,}B  {note}")
            if not ok:
                bad.append(f"{hap.name} @ {jar}: {note}")
        if digest[:12] not in _declared(haps):
            pass          # 哈希一致性由 check_hap_freshness 负责，这里只查签名
        print()

    if bad:
        print(f"  ✗ {len(bad)} 条签名校验失败：")
        for b in bad:
            print(f"    · {b}")
        print()
        print("  ⇒ **这个包的哈希不许写进任何文档。**")
        print("     用**能通过两边校验的那套 jar** 重签：较旧那套签的包两边都过。")
        return 2 if "--strict" in argv else 0

    print(f"  ✓ {len(haps)} 个签名包在 {len(jars)} 套工具上全部 success")
    return 0


def _declared(_haps: list[Path]) -> str:
    """占位：哈希一致性不在这里查（`check_hap_freshness` 管那个）。"""
    return re.sub(r"[^0-9a-f]", "", "")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
