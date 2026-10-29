#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档里写的 HAP sha256，必须是**当前真实存在**的某个包。

## 这个闸门是踩了两次之后加的

**第一次（2026-10-29 白天）**：我重编 HAP 后重新签名，把哈希写进文档 ——
而那两个包 `verify-app` 是 fail 的。哈希描述了一个坏产物。

**第二次（同一天夜里）**：我用外部评审给的脚本重签，包好了，
但文档里还有**别处**的旧哈希。评审扫全仓发现有 4 处对不上。

**⇒ 手工改 N 处，永远会漏。这类事就该机器扫。**

## 它查什么

1. 读 `deliverables/*.hap` 的**实际** sha256（每个包一条）；
2. 扫 `README.md` / `docs/*.md` / `deliverables/*.md` 里所有 **64 位十六进制串**；
3. 判定「这个串是不是在说某个 HAP」：
   - 同一行出现 `.hap` 或 `sha256` 或 `HAP` 字样，**或者**
   - 紧邻上下 2 行里出现 `.hap`
4. 如果是，它**必须等于当前某个 `.hap` 的 sha256** —— 否则报错。

**⇒ 关键**：它**不要求**等于「某一个特定的包」。仓库里同时存在
未签名包与两个签名包，它们的哈希各不相同，**每个都合法**。
规则只有一条：**文档里写的哈希得是真的**。

## 为什么不只查「最新那版」

因为未签名包的哈希在 `HAP-INSTALL.md` 的校验命令里是有用的
（谁想复现构建，就该拿它核对）—— 把它也删掉会让那条命令失去意义。

## 它不查什么

- 不查「这个哈希描述的是哪个包」的语义（那要人读上下文）；
- 不查签名有效性（那是 `check_hap_signature.py` 的事）。

## 用法

    python tools/check_hap_hashes.py
    python tools/check_hap_hashes.py --strict   # 有不匹配就退出 2
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DELIVERABLES = ROOT / "deliverables"

HEX64 = re.compile(r"\b[0-9a-f]{64}\b")
#: **必须同行或紧邻出现 `.hap`** —— 只凭「sha256」会把数据集哈希、rootfs 哈希也抓进来
HAP_HINT = re.compile(r"\.hap", re.IGNORECASE)
#: 历史记录豁免标记：这一行明说是「当时的包」，且指向当前文档
HISTORICAL = re.compile(r"(当时|历史|旧包|HISTORICAL|at the time)")


def _actual() -> dict[str, str]:
    """包名 -> sha256。"""
    out: dict[str, str] = {}
    for p in sorted(DELIVERABLES.glob("*.hap")):
        out[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def _docs() -> list[Path]:
    files = [ROOT / "README.md"]
    for d in ("docs", "deliverables"):
        p = ROOT / d
        if p.is_dir():
            files.extend(sorted(p.glob("*.md")))
    return [f for f in files if f.is_file()]


def main(argv: list[str]) -> int:
    print("=" * 76)
    print("文档里的 HAP 哈希，必须是当前真实存在的某个包")
    print("=" * 76)

    actual = _actual()
    if not actual:
        print("  ✗ deliverables/ 里没有 .hap")
        return 1
    print(f"  deliverables/ 里有 {len(actual)} 个包：")
    for name, h in actual.items():
        print(f"    {name:44} {h[:12]}…{h[-6:]}")
    valid = set(actual.values())
    print()

    bad: list[tuple[str, int, str, str]] = []
    checked = 0
    exempt = 0
    for fp in _docs():
        try:
            lines = fp.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        rel = fp.relative_to(ROOT).as_posix()
        for i, line in enumerate(lines):
            for m in HEX64.finditer(line):
                digest = m.group(0)
                # 是不是在说某个 HAP？**本行或紧邻两行必须有 `.hap`**
                ctx = "\n".join(lines[max(0, i - 2):min(len(lines), i + 3)])
                if not HAP_HINT.search(ctx):
                    continue
                # **历史记录豁免**：明说是当时的包，且指向当前文档
                if HISTORICAL.search(ctx) and "当前" in ctx:
                    checked += 1
                    exempt += 1
                    continue
                checked += 1
                if digest not in valid:
                    bad.append((rel, i + 1, digest, line.strip()[:70]))

    print(f"  「像 HAP 哈希」的 64 位串：{checked} 处（其中 {exempt} 处是历史记录，豁免）")
    if bad:
        print(f"  ✗ {len(bad)} 处指向**不存在**的包：")
        for rel, ln, digest, snippet in bad:
            print(f"    {rel}:{ln}  {digest[:12]}…{digest[-6:]}")
            print(f"      {snippet}")
        print()
        print("  ⇒ 三种改法：① 重新签/重编后更新；② 如果那个包已经不交，删掉这行；")
        print("     ③ 如果它是**另一个包**的哈希，改成那个包的。")
        print("     **别猜 —— 用 `Get-FileHash` / `sha256sum` 现算。**")
        return 2 if "--strict" in argv else 0

    print(f"  ✓ 全部对得上（{len(valid)} 个包的哈希都在允许集合里）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
