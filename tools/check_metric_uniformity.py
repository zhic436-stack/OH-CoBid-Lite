#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**同一个指标，在所有文档里必须是同一个值。**

## 这个闸门是两轮人工发现之后加的

| 轮 | 人工发现 | 分类 |
|---|---|---|
| 77 | 同一份 README 里故障注入写「18 条」也写「30 条」 | 同一个文件自相矛盾 |
| 78 | 4 份材料 8 处把「32 条样本（23 缺陷 + 9 正确）」写成「32 条受控缺陷」 | **标签错**，不是数字错 |

两次都是**人工读**出来的。而它们有同一个可自动化的形状：
**同一个指标在不同文档里出现了不同的值。**

所以把它变成闸门：给定「指标名 + 匹配模式」，
把所有文档里抓到的**取值**收集起来，多于一个就报。

## 为什么用「数字+单位+指标名」而不是裸数字

第 78 轮试过裸数字 ±3 邻域扫描 —— **噪音极大**：
`10 个子系统`、`272 个别的什么` 全被打中。加上指标名之后就精确了。

## 白名单：合法的「多值」

有些指标**本来就该有多个值**，比如帧率：

    22,599  设备内、8 连接打满
    74,510  同一个测试在宿主机上
    341     经 hdc fport 的端到端（瓶颈在转发）

三种测量都在 `DEVICE-PERFORMANCE.md` 里写清了「按场景选」。
这类进 `ALLOW_MULTI`，**每条必须写理由** —— 豁免是可见的。

## 它不查什么

- 不查「这个值对不对」（那是 `verify_headline_numbers` 的事 —— 它从原始数据重算）；
- 本闸门只查**一致性**：同一个东西有没有被说成两个样。

## 用法

    python tools/check_metric_uniformity.py
    python tools/check_metric_uniformity.py --strict
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _docs() -> list[Path]:
    """**递归**扫 docs（2026-10-31 起 docs 分了 guide/review/architecture/evidence 四层）。

    原来只 glob 顶层 —— 分层之后移进子目录的文档直接不被检查，
    表面上「一致 = N 处」少了一处，但其实是**整个目录没被扫**。
    """
    out = [ROOT / "README.md"]
    for d in ("docs", "deliverables"):
        p = ROOT / d
        if p.is_dir():
            out.extend(sorted(p.rglob("*.md")))
    return [p for p in out if p.is_file()]


#: 指标名 -> 匹配「数字 + 单位 + 指标名」的正则（第 1 组是值）
METRICS: dict[str, str] = {
    "宿主测试":   r"(\d+)\s*项宿主测试",
    "结构检查":   r"结构检查\s*\**\s*(\d+)\s*项",
    "离线单测":   r"(\d+)\s*项离线单测",
    "子系统":     r"(\d+)\s*个子系统",
    # **必须带上口径限定词。** 第 79 轮第一版写成裸的 `(\d+) 个 API`，
    # 结果把三种**不同范围**的计数混成一处报错：
    #   6 个  = 只有 DSoftBus 相关的
    #   10 个 = 本篇 DSoftBus 文档记录的
    #  18 个 = 全部 9 个子系统合计（这才是「对外 API」的口径）
    # 它们都对，只是范围不同。**不带口径的模式会把「不同问题」当成「同一问题的两个答案」。**
    "对外 API":   r"(\d+)\s*个\s*API\s*家族",
    "对抗样本":   r"(\d+)\s*条样本",
    "可达状态":   r"穷尽\s*([\d,]+)\s*个(?:可达)?状态",
    "原生 C 行数": r"([\d,]+)\s*行\s*C",
    # 测试覆盖率。**必须带「测试/语句/断言」这类限定词** ——
    # 「可执行覆盖率 40%」是另一个指标（安全 vs 可用的定价），不是覆盖率。
    # 第一版写成 `覆盖率[^0-9%]{0,8}(\d+)%`，把 0 / 40 / 100 / 81 混成一个指标。
    "测试覆盖率": r"(?:测试|语句|断言)\s*覆盖率?[^0-9%]{0,10}(\d+)\s*%",
    # 帧率：本来就该有多个值（见 ALLOW_MULTI）—— **但必须真的被检查，
    # 否则那条白名单就是死配置**。2026-10-28 第一版就是这样：白名单写了，指标没进来。
    "设备内帧率": r"([\d,]+)\s*帧/秒",
}

#: 本来就该有多个值的指标 -> 理由（必须写清，否则就是「偷偷跳过」）
ALLOW_MULTI: dict[str, str] = {
    "设备内帧率": "22,599（设备内）/ 74,510（宿主机同一测试）/ 341（经 hdc fport）"
                  "是三个不同测量，DEVICE-PERFORMANCE.md 已写明「按场景选」",
}


def main(argv: list[str]) -> int:
    docs = _docs()
    print("=" * 76)
    print("同一指标是否在所有文档里同值")
    print("=" * 76)
    print(f"  扫了 {len(docs)} 份文档，{len(METRICS)} 个指标")
    print()

    bad: dict[str, dict[str, list[str]]] = {}
    for name, pat in METRICS.items():
        rx = re.compile(pat)
        seen: dict[str, list[str]] = {}
        for fp in docs:
            try:
                text = fp.read_text(encoding="utf-8")
            except OSError:
                continue
            for m in rx.finditer(text):
                # **用相对路径，不是 basename。** 仓里有三个 README.md
                # （根 / docs / deliverables），只印 basename 会让人查错文件 ——
                # 2026-10-28 我自己就被这个坑了一轮。
                seen.setdefault(m.group(1), []).append(
                    fp.relative_to(ROOT).as_posix())
        if len(seen) <= 1:
            continue
        # 归一化：`1,713` 与 `1713` 是同一个数
        norm = {}
        for v, where in seen.items():
            norm.setdefault(int(re.sub(r"[^\d]", "", v)), []).extend(where)
        if len(norm) > 1:
            if name in ALLOW_MULTI:
                continue          # 合法多值，理由在 ALLOW_MULTI 里
            bad[name] = {str(k): v[:3] for k, v in norm.items()}

    if bad:
        print(f"  ✗ {len(bad)} 个指标出现了不同值：")
        for name, values in bad.items():
            print(f"    · {name}")
            for v, where in sorted(values.items()):
                print(f"        {v}   <- {', '.join(sorted(set(where))[:3])}")
        print()
        print("  ⇒ 同一个东西被说成了两个样。两种改法：")
        print("     ① 哪个是错的就改哪个；② 如果它们本来就是**不同测量**，")
        print("        进 `ALLOW_MULTI` 并写清理由（豁免要可见，不要偷偷跳过）。")
        if "--strict" in argv:
            return 2
    else:
        print(f"  ✓ {len(METRICS)} 个指标在所有文档里都只有一个值")

    if ALLOW_MULTI:
        print()
        print(f"  白名单（本就多值，见理由）：{len(ALLOW_MULTI)} 个")
        for k, why in ALLOW_MULTI.items():
            print(f"    · {k}: {why}")

    print()
    print("  局限：只查**一致性**，不查值对不对 —— 后者由 verify_headline_numbers")
    print("        从原始数据重算（32 条）。两个闸门分工不同，别混着说。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
