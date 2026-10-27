# -*- coding: utf-8 -*-
"""不读标准答案的校验器：**它抓得到什么、必然漏什么**。

## 这组测试防的是什么

`tasks/no_expected.py` 存在的全部理由，是它的签名里**没有 `expected`** ——
这样才能量出「没有标准答案时能发现多少错误」。

所以这里测两件事，缺一不可：

1. **它真的抓得到**：超预算 / 重复 / 未知功能 / 结构不对 —— 这些不需要正确答案；
2. **它必然漏**：`suboptimal_feasible`（可行但非最优）—— **这是固有上限**。

只测 1 会让它看起来比实际强；只测 2 会让它看起来没用。**两个一起测才诚实。**

## 还有一个反向保证

`optimal` 那一类**不能被抓** —— 假阳性会让门控变成随机拦截。
"""

from __future__ import annotations

import json

import pytest

from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind
from ohcobid.tasks.no_expected import knapsack_feasibility

META = {
    "capacity": 10,
    "items": [
        {"name": "人脸检测", "size": 4, "value": 40},
        {"name": "车牌识别", "size": 5, "value": 55},
        {"name": "语音唤醒", "size": 6, "value": 60},
        {"name": "手势识别", "size": 3, "value": 25},
    ],
}
#: 最优解：人脸检测(4) + 语音唤醒(6) = 10 TOPS，收益 100
OPTIMAL = ["人脸检测", "语音唤醒"]
BEST = 100


def _check(selection) -> CheckOutcome:
    return knapsack_feasibility(json.dumps(selection, ensure_ascii=False), META)


# ---------------------------------------------------------------- 签名约束
def test_signature_has_no_expected_parameter() -> None:
    """**这是整个模块的存在理由** —— 签名里读不到标准答案。"""
    import inspect

    params = list(inspect.signature(knapsack_feasibility).parameters)
    assert params == ["answer", "metadata"], (
        f"签名必须只有 answer 与 metadata，实际 {params}；"
        "多出 expected 就等于在偷看标准答案"
    )


# ---------------------------------------------------------------- 抓得到的
def test_optimal_selection_passes() -> None:
    """反向保证：正确解**不能**被抓（假阳性会让门控变成随机拦截）。"""
    out = _check(OPTIMAL)
    assert out.ok is True, out.reason


def test_over_capacity_is_caught() -> None:
    out = _check(["人脸检测", "语音唤醒", "车牌识别"])   # 4+6+5 = 15 > 10
    assert out.ok is False
    assert out.kind == FatalErrorKind.F4_VERIFIABLE
    assert "预算" in out.reason or "容量" in out.reason


def test_duplicate_is_caught() -> None:
    out = _check(["人脸检测", "人脸检测"])
    assert out.ok is False
    assert "多次" in out.reason


def test_unknown_item_is_caught() -> None:
    out = _check(OPTIMAL + ["不存在的功能"])
    assert out.ok is False
    assert "没有" in out.reason


def test_non_json_is_caught_as_schema_error() -> None:
    out = knapsack_feasibility("这不是 JSON", META)
    assert out.ok is False
    assert out.kind == FatalErrorKind.F1_SCHEMA


def test_non_list_is_caught_as_schema_error() -> None:
    out = knapsack_feasibility(json.dumps({"a": 1}, ensure_ascii=False), META)
    assert out.ok is False
    assert out.kind == FatalErrorKind.F1_SCHEMA


def test_empty_answer_is_caught() -> None:
    out = knapsack_feasibility("   ", META)
    assert out.ok is False
    assert out.kind == FatalErrorKind.F2_EMPTY


# ---------------------------------------------------------------- 必然漏的
def test_suboptimal_but_feasible_is_NOT_caught() -> None:
    """**固有上限，不是缺陷**：可行但非最优的选择，这个校验器判不了。

    判「最优」需要最优解本身 —— 而本函数的签名里没有 `expected`。

    这条断言如果哪天变红（意即它抓到了），说明有人**往签名里塞了标准答案** ——
    那这个模块就失去了它唯一的用途。
    """
    # 车牌识别(5) + 手势识别(3) = 8 ≤ 10，收益 80 < 100 —— 可行但非最优
    out = _check(["车牌识别", "手势识别"])
    assert out.ok is True, (
        "不读标准答案的校验器**不应该**能判出「非最优」；"
        f"现在它判否了：{out.reason}。检查是不是偷偷读了 expected"
    )


def test_empty_selection_is_feasible_but_suboptimal() -> None:
    """空选择占用 0、不超容量 —— 它「站得住」，但显然不是最优。"""
    out = _check([])
    assert out.ok is True


# ---------------------------------------------------------------- 元数据不全
def test_missing_items_is_not_a_claim_about_the_answer() -> None:
    """任务自己缺 `items` ⇒ 判不了。**要标成不可验证**，不能算在答案头上。"""
    out = knapsack_feasibility("[]", {"capacity": 10})
    assert out.ok is False
    assert out.kind == FatalErrorKind.F3_EXECUTION
    assert out.verifiable is False, (
        "任务缺件是环境问题，不是「这条答案可验证地错了」—— 两者不能混"
    )
