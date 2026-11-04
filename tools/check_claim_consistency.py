# -*- coding: utf-8 -*-
"""对外表述一致性检查：拦住"同一句话在不同文档里说法不同"的问题。

背景
----
同一张表、同一个数字曾经散落在多份文档里，改一份不等于改完。
实例：``correct 显著优于 G0`` 曾在 ``项目文档.md`` 与 ``EXPERIMENT-SPEC.md`` 各出现一次；
``10 道多步推理题`` 曾在 README、PPT、提交表单三处共存。

本脚本用**模式匹配**把这些被明确否证过的表述找出来，供 CI 与人工评审拦截。

注意
----
* 它只做**文本模式**匹配，不理解语义；命中不等于一定错（见 ``ALLOW`` 白名单注释）；
* 它**不改文件**，只报告并以退出码表示结果；
* 新增规则时应同时在 ``tests/test_claim_consistency.py`` 里加一个用例。
"""

from __future__ import annotations

import os
import re
import sys

#: 扫描范围（相对仓库根）
SCAN_EXTS = (".md",)
SKIP_DIRS = {".git", "node_modules", "oh_modules", "__pycache__", "build", ".hvigor",
             "engine", "results", "media"}

#: 被明确否证过的表述。每条 = (正则, 为什么错, 建议改法)
RULES = [
    (r"归因(是|很)干净",
     "「归因干净」已被否证：交叉检查不提升成功率，且 0 漏检是同函数恒等式",
     "改为「归因要拆开说：选择收益来自校准/探索，检测收益来自交叉检查」"),
    (r"零漏检来自|漏检.{0,8}来自交叉检查",
     "漏检 0 是 checker 与评分器同函数的恒等式",
     "改指 docs/results/CORRECTION-UNDETECTED-RATE.md"),
    (r"显著优于\s*G[012]|显著地?优于",
     "correct 与 G0/G1 的差值 CI 含 0，统计不显著",
     "改为「数值上高于，但统计不显著」"),
    (r"`?correct`?[^\n]{0,12}显著\s*✅",
     "correct 不显著（复算 ci_low=0.0）",
     "改为「不显著」"),
    (r"10\s*道多步推理",
     "难题集已扩到 20 道",
     "改为「20 道多步推理题」"),
    # 只拦「10 题旧口径」的典型写法；hard-20 的漏检率 0.6000 是正确值，不拦
    (r"10\s*道[^\n]{0,40}0\.6000|0\.6000[^\n]{0,20}(10\s*道|旧口径)",
     "10 题旧口径是 0.6000，新口径（20 题）是 0.65/0.55/0.60",
     "改为「0.65 / 0.55 / 0.60」"),
    (r"108\.6|478\.8|111\.3",
     "旧 token 值；仓库消融表为 109.0 / 531.7 / 117.2",
     "改为仓库消融表的真实值"),
    # **前面不能是数字**：`270 项` 里含「70 项」，不加断言会误报。
    (r"(?<!\d)70\s*/\s*70|(?<!\d)70\s*项",
     "结构检查实测 87 项",
     "改为 87"),
    (r"尚未编译|尚未安装运行",
     "鸿蒙端已真编真装（2026-10-21）",
     "改为「已编译/已安装」并注明来源"),
    (r"900\s*次[^\n]{0,12}(功效|独立样本|样本量)",
     "temperature=0 下有效样本是 30 个任务，不是 900",
     "改为「900 次运行对应 30 个独立任务样本」"),
]

#: 允许出现的上下文（正则）：行内匹配到这些就跳过
ALLOW = (
    r"不等于",           # 正确表述："900 次不等于 900 个独立样本"
    r"原文写",           # 更正文档里引用原文
    r"已按实跑结果更正",
    r"曾经|旧版|此前",
    # 修正稿里「引用坏句子 + 说明要删」的场景，属于正当引用
    r"必须删|要删|不能出现|不能写|改成|替换|辟谣|原话|同上",
)


def iter_files(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.endswith(SCAN_EXTS):
                yield os.path.join(dirpath, name)


def check(root: str) -> list[dict]:
    findings = []
    allow_res = [re.compile(a) for a in ALLOW]
    for path in iter_files(root):
        rel = os.path.relpath(path, root).replace("\\", "/")
        try:
            lines = open(path, encoding="utf-8", errors="ignore").read().splitlines()
        except OSError:
            continue
        for lineno, line in enumerate(lines, 1):
            if any(a.search(line) for a in allow_res):
                continue
            for pattern, why, fix in RULES:
                if re.search(pattern, line):
                    findings.append({
                        "file": rel, "line": lineno, "pattern": pattern,
                        "why": why, "fix": fix, "text": line.strip()[:160],
                    })
    return findings


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    findings = check(root)
    if not findings:
        print("claim_consistency_ok=True（0 处不一致表述）")
        return 0
    print(f"claim_consistency_ok=False（{len(findings)} 处）")
    for f in findings:
        print(f"\n  {f['file']}:{f['line']}")
        print(f"    命中: {f['text']}")
        print(f"    原因: {f['why']}")
        print(f"    建议: {f['fix']}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
