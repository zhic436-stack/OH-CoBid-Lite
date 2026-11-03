# -*- coding: utf-8 -*-
"""一致性检查器自身的回归测试。

保证：
1. 仓库当前是干净的（0 处命中）；
2. 每条规则真的能命中它该命中的坏句子（防止规则写错却静默通过）；
3. 白名单里的正确表述不会被误报。
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from check_claim_consistency import ALLOW, RULES, check  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_repository_is_clean():
    findings = check(ROOT)
    assert findings == [], "仓库里存在不一致表述：\n" + "\n".join(
        f"{f['file']}:{f['line']} {f['text']}" for f in findings
    )


@pytest.mark.parametrize("bad_text", [
    "归因是干净的：交叉检查这一项",
    "零漏检来自交叉检查这一项",
    "G3 显著优于 G0",
    "`correct` | G0 | 显著 ✅",
    "10 道多步推理题，3 个种子",
    "10 道多步推理题，单 Agent 未被发现的错误率 0.6000",
    "平均 token 108.6 478.8 111.3",
    "结构检查 70 / 70 通过",
    "本机尚未编译过",
    "900 次运行等于 900 个独立样本量",
])
def test_each_rule_catches_its_bad_sentence(bad_text, tmp_path):
    f = tmp_path / "bad.md"
    f.write_text(bad_text + "\n", encoding="utf-8")
    findings = check(str(tmp_path))
    assert findings, f"规则没命中：{bad_text}"


@pytest.mark.parametrize("good_text", [
    "900 次运行不等于 900 个独立样本。",   # 正确表述，必须放行
    "原文写「correct vs G0 显著 ✅」是错的，已按实跑结果更正。",
    "数值上高于 G0（0.933），但统计不显著。",
])
def test_allowlist_does_not_flag_correct_statements(good_text, tmp_path):
    (tmp_path / "good.md").write_text(good_text + "\n", encoding="utf-8")
    assert check(str(tmp_path)) == []


def test_rules_have_three_fields():
    for pattern, why, fix in RULES:
        assert pattern and why and fix
    assert len(ALLOW) >= 2
