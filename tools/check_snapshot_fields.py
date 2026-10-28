#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""App 从快照 JSON 里读的字段，**在那个 JSON 里真的存在吗**。

## 这个闸门怎么来的（2026-10-28）

`ohos-app/entry/src/main/ets/pages/Index.ets` 读 `cost-snapshot.json`：

    const toks = Number(m.mean_tokens ?? m.tokens ?? 0);

而那个 JSON 里每个方法的键是（实测 11 个）：

    runs / task_success_rate / error_rate / undetected_error_rate /
    mean_messages_sent / mean_bytes_sent / mean_llm_calls / **mean_total_tokens** /
    mean_duration_ms / mean_broadcast_drops / objection_rate

**`mean_tokens` 和 `tokens` 都不存在。** 于是 `toks = 0` ——
**成本表每一行都显示 `0.0`**。

## 为什么这个 bug 危险

它在设备上**不崩、不报错、不刷日志**：表格有行、方法名对、调用次数也对，
**只有 token 那列是 0.0**。看着像「这份数据没带 token」，而不是「代码读错了字段」。

**⇒ 而没有任何闸门检查「App 读的键在 JSON 里存在吗」。**
UI 渲染在无设备时没法测，但**字段名对不对是静态可查的**。

## 为什么是「多点」而不是只查一处

第一版只查 `cost-snapshot`（因为 bug 在那里）。但同一份 `.ets` 里
`loadOffline()` 还读 `overview-snapshot.json`，用的是 **`o.` 前缀** ——
**同一个坑换一个变量名就漏掉**。所以做成 `SURFACES` 表，每个读方各查一遍。

## 它查什么

对每个 `<快照, 变量前缀>`：
从**去注释后**的 `.ets` 里抽 `<前缀>.<字段> ?? <前缀>.<字段> ?? …` 回退链，
要求**链里至少一个字段**真的存在于那个 JSON。整条链全落空就报。

## 它不查什么

- 不查值对不对（那是数据的问题）；
- 不查 UI 排版（那要设备或渲染）；
- 只覆盖 `SURFACES` 里登记过的组合 —— 新加的快照读方要自己登记。

## 用法

    python tools/check_snapshot_fields.py
    python tools/check_snapshot_fields.py --strict
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ETS = ROOT / "ohos-app" / "entry" / "src" / "main" / "ets" / "pages" / "Index.ets"
RAW = ROOT / "ohos-app" / "entry" / "src" / "main" / "resources" / "rawfile"

#: (快照文件名, 代码里用的变量前缀)。加新的读方就往这里加一行。
SURFACES: tuple[tuple[str, str], ...] = (
    ("cost-snapshot.json", "m"),
    ("overview-snapshot.json", "o"),
)


def _strip_comments(src: str) -> list[str]:
    """去掉 `//` 与 `/* */` 注释，保留行号。

    **必须先去注释**：2026-10-28 第一版没去，结果抓到我自己写的说明
    「原来写的是 `mean_tokens ?? m.tokens`」—— 注释在讲旧写法，被当成代码。
    （这已经是闸门「把说明当事实」的第三次。）
    """
    out: list[str] = []
    in_block = False
    for raw in src.splitlines():
        ln = raw
        if in_block:
            end = ln.find("*/")
            if end < 0:
                out.append("")
                continue
            ln = ln[end + 2:]
            in_block = False
        while True:
            start = ln.find("/*")
            if start < 0:
                break
            end = ln.find("*/", start + 2)
            if end < 0:
                ln = ln[:start]
                in_block = True
                break
            ln = ln[:start] + ln[end + 2:]
        slash = ln.find("//")
        if slash >= 0:
            ln = ln[:slash]
        out.append(ln)
    return out


def _keys_of(snap_path: Path) -> set[str]:
    """把一个快照里**所有出现过**的字段名收集起来（含嵌套）。"""
    data = json.loads(snap_path.read_text(encoding="utf-8"))
    keys: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            keys.update(node.keys())
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return keys


def main(argv: list[str]) -> int:
    print("=" * 74)
    print("App 读的 JSON 字段，在快照里存在吗")
    print("=" * 74)

    if not ETS.is_file():
        print(f"  ✗ 找不到 {ETS.relative_to(ROOT)}")
        return 1

    lines = _strip_comments(ETS.read_text(encoding="utf-8"))
    problems: list[str] = []
    checked = 0

    for snap_name, prefix in SURFACES:
        snap_path = RAW / snap_name
        if not snap_path.is_file():
            problems.append(f"找不到快照 {snap_name}")
            continue
        keys = _keys_of(snap_path)

        chain_re = re.compile(rf"\b{re.escape(prefix)}\.(\w+)")
        chains: list[tuple[int, list[str]]] = []
        for i, line in enumerate(lines, 1):
            if "??" not in line:
                continue
            fields = chain_re.findall(line)
            if not fields:
                continue
            seen: list[str] = []
            for f in fields:
                if f not in seen:
                    seen.append(f)
            chains.append((i, seen))

        if not chains:
            print(f"  · {snap_name}: 没找到 `{prefix}.` 回退链（跳过）")
            continue

        checked += len(chains)
        bad = [(ln, fs) for ln, fs in chains if not any(f in keys for f in fs)]
        status = "✓" if not bad else "✗"
        print(f"  {status} {snap_name}: {len(chains)} 条链，字段 {len(keys)} 个")
        for ln, fs in bad:
            problems.append(
                f"{ETS.name}:{ln}  候选 {fs} —— {snap_name} 里一个都没有"
            )

    print()
    if problems:
        print(f"  ✗ {len(problems)} 条不对：")
        for p in problems:
            print(f"    · {p}")
        print()
        print("  ⇒ 后果是**界面显示 0 而不报错**：表格有行、名字对、只有那个数字是 0，")
        print("     看着像「数据里没这一项」，其实读错了键名。")
        return 2 if "--strict" in argv else 0

    print(f"  ✓ {checked} 条链都至少命中一个真实字段")
    print()
    print("  局限：只查字段名存在，不查值对不对、不查 UI 排版；")
    print("        只覆盖 SURFACES 里登记的组合，新读方要自己登记。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
