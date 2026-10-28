#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""App 从快照 JSON 里读的字段，**在那个 JSON 里真的存在吗**。

## 这个闸门怎么来的（2026-10-28）

`ohos-app/entry/src/main/ets/pages/Index.ets` 读 `cost-snapshot.json`：

    const toks = Number(m.mean_tokens ?? m.tokens ?? 0);

而那个 JSON 里每个方法的键是（实测）：

    runs / task_success_rate / error_rate / undetected_error_rate /
    mean_messages_sent / mean_bytes_sent / mean_llm_calls / mean_total_tokens /
    mean_duration_ms / mean_broadcast_drops / objection_rate

**`mean_tokens` 和 `tokens` 都不存在。** 于是 `toks = 0` ——
**成本表每一行都显示 `0.0`**。

## 为什么这个 bug 危险

它在设备上**不崩、不报错**：表格有行、有方法名、调用次数也对，**只有 token 那列是 0.0**。
看着像「这份数据没带 token」，而不是「代码读错了字段」。

**⇒ 而没有任何闸门检查「App 读的键在 JSON 里存在吗」** —— UI 渲染没法在无设备时测，
但**字段名对不对是静态可查的**。

## 它查什么

从 `.ets` 里抽出 `m.<字段> ?? m.<字段> ?? …` 这样的**回退链**，
要求**链里至少有一个字段**真的存在于快照 JSON。整条链全落空就报。

## 它不查什么

- 不查值对不对（那是数据的问题）；
- 不查 UI 排版（那要设备或渲染）。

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

#: `m.a ?? m.b ?? m.c ?? 0` 这种回退链
CHAIN_RE = re.compile(r"m\.(\w+)(?:\s*\?\?\s*m\.(\w+))*")


def main(argv: list[str]) -> int:
    print("=" * 74)
    print("App 读的 JSON 字段，在快照里存在吗")
    print("=" * 74)

    if not ETS.is_file():
        print(f"  ✗ 找不到 {ETS.relative_to(ROOT)}")
        return 1
    src = ETS.read_text(encoding="utf-8")

    snap_path = RAW / "cost-snapshot.json"
    if not snap_path.is_file():
        print(f"  ✗ 找不到 {snap_path.relative_to(ROOT)}")
        return 1
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    methods = snap.get("methods", snap)
    keys: set[str] = set()
    for v in methods.values():
        if isinstance(v, dict):
            keys.update(v.keys())
    print(f"  {snap_path.name} 的方法字段：{len(keys)} 个")

    # ---- 抽回退链 ----
    #
    # **先去掉注释再扫。** 2026-10-28 第一版没去注释，结果抓到
    # 我自己写的说明「原来写的是 `mean_tokens ?? m.tokens`」——
    # 注释里提到旧字段名，被当成代码了。
    # （这已经是闸门「把说明当事实」的第三次，前两次是命令闸门与指标闸门。）
    clean_lines: list[str] = []
    in_block = False
    for raw in src.splitlines():
        ln = raw
        if in_block:
            end = ln.find("*/")
            if end < 0:
                clean_lines.append("")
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
        clean_lines.append(ln)

    chains: list[tuple[int, list[str]]] = []
    for i, line in enumerate(clean_lines, 1):
        fields = re.findall(r"m\.(\w+)", line)
        if len(fields) >= 1 and "??" in line:
            # 去重保序
            seen: list[str] = []
            for f in fields:
                if f not in seen:
                    seen.append(f)
            chains.append((i, seen))

    print(f"  在 {ETS.name} 里找到 {len(chains)} 条字段回退链")
    print()

    bad: list[tuple[int, list[str]]] = []
    for ln, fields in chains:
        if not any(f in keys for f in fields):
            bad.append((ln, fields))

    if bad:
        print(f"  ✗ {len(bad)} 条链**整条都落空**（最终会取默认值 0）：")
        for ln, fields in bad:
            print(f"    {ETS.name}:{ln}  候选 {fields} —— 快照里一个都没有")
        print()
        print("  ⇒ 后果是**界面显示 0 而不报错**：表格有行、名字对、只有那个数字是 0，")
        print("     看着像「数据里没这一项」，其实读错了键名。")
        print(f"     快照里真实的键是：{sorted(keys)}")
        return 2 if "--strict" in argv else 0

    print(f"  ✓ {len(chains)} 条链都至少命中一个真实字段")
    print()
    print("  局限：只查字段名存在，不查值对不对、也不查 UI 排版。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
