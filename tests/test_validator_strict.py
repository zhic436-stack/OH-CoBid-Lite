# -*- coding: utf-8 -*-
"""`json_object_match_strict` 的回归测试。

## 这个文件为什么存在

2026-10-27 的对抗测试集（`tools/adversarial_suite.py`）发现：
`json_object_match` **只检查 expected 里有的键**，答案里多出来的字段一律不管。

    答案 {"amount":"1234","currency":"CNY","owner":"李四"}
    而原文里根本没有 owner 这个人 —— 旧 validator 照样判过。

这不是「设计如此」，是漏检：一个编造字段的抽取答案，不该被当成正确。

## 为什么是新增 validator 而不是改旧的

900 次主实验用的是 `json_object_match`。改它的判定口径等于让历史结果不可复现。
而且历史结果里**没有保存原始答案**，所以「历史上有没有被影响」无法回溯测量。
⇒ 并存：旧的保留（可复现），新的用于新实验（更严）。

## 这里测什么

1. 它确实比旧的更严（多编字段会被拒）；
2. 它**没有**变得更严的地方（干净答案、缺字段、值错的判定与旧版一致）——
   **一个只会拒绝的校验器没有用**，所以「不误伤」也要测。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.tasks.validators import (  # noqa: E402
    get_validator,
    json_object_match,
    json_object_match_strict,
    registered_names,
    run_validator,
)

EXPECTED = {"amount": "1234", "currency": "CNY"}


def test_strict_is_registered() -> None:
    """新 validator 必须进注册表，否则按名字调用会抛。"""
    assert "json_object_match_strict" in registered_names()
    assert get_validator("json_object_match_strict") is json_object_match_strict


def test_strict_accepts_clean_answer() -> None:
    """干净答案必须放行 —— 否则它就是个只会拒绝的校验器。"""
    out = run_validator("json_object_match_strict",
                        {"amount": "1234", "currency": "CNY"}, EXPECTED, {})
    assert out.ok is True


def test_strict_rejects_fabricated_extra_field() -> None:
    """**这是本文件存在的理由**：多编一个原文没有的字段，必须被拒。"""
    out = run_validator("json_object_match_strict",
                        {"amount": "1234", "currency": "CNY", "owner": "李四"}, EXPECTED, {})
    assert out.ok is False
    assert "owner" in (out.reason or "")


def test_old_validator_still_accepts_that_same_answer() -> None:
    """锁住「旧的行为没有变」—— 历史可复现的前提。

    如果哪天有人把旧 validator 也改严了，这条会红，提醒他先想清楚
    900 次主实验的口径怎么办。
    """
    out = run_validator("json_object_match",
                        {"amount": "1234", "currency": "CNY", "owner": "李四"}, EXPECTED, {})
    assert out.ok is True


def test_strict_allows_declared_extra_fields() -> None:
    """任务可以显式声明允许的额外字段（`metadata.allowed_extra`）。"""
    out = run_validator("json_object_match_strict",
                        {"amount": "1234", "currency": "CNY", "note": "ok"},
                        EXPECTED, {"allowed_extra": ["note"]})
    assert out.ok is True


def test_strict_keeps_other_rejections() -> None:
    """新 validator 不能因为「更严」就把别的判定改掉。"""
    # 缺字段
    assert run_validator("json_object_match_strict",
                         {"amount": "1234"}, EXPECTED, {}).ok is False
    # 值错
    assert run_validator("json_object_match_strict",
                         {"amount": "1235", "currency": "CNY"}, EXPECTED, {}).ok is False
    # 不是对象
    assert run_validator("json_object_match_strict",
                         ["1234"], EXPECTED, {}).ok is False


@pytest.mark.parametrize("extra_keys", [["a"], ["a", "b"], ["owner", "note", "ts"]])
def test_strict_rejects_any_number_of_extra_keys(extra_keys) -> None:
    """多几个都拒 —— 不是只拒一个。"""
    ans = dict(EXPECTED)
    for k in extra_keys:
        ans[k] = "x"
    assert run_validator("json_object_match_strict", ans, EXPECTED, {}).ok is False
