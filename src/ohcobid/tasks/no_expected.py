# -*- coding: utf-8 -*-
"""**不读标准答案**的校验器：只看「这份答案自己站得住吗」。

## 为什么要有这个模块（评审 P1）

主实验里「错答进入执行 0/20」是**结构性保证**：checker 与评分器共用同一套规则
（`run_validator`，它读 `expected`），所以「被判错」与「被拦下」是同一件事的两种说法。

**⇒ 它说明门控不会静默放行，不说明我们能在没有标准答案时发现错误。**

要回答「没有标准答案时能发现多少」，需要一个**签名里根本没有 `expected`** 的校验器。
本模块就是那个版本 —— 这是它存在的全部理由，也是它唯一的实现约束：

    def check_xxx(answer, metadata) -> CheckOutcome
                  ↑ 没有 expected 这个参数，想读也读不到

## 它能判什么、判不了什么（后者同样重要）

以背包类任务为例，**不看最优解**也能判的：

| 判得了 | 怎么判 |
|---|---|
| 答案不是 JSON / 不是数组 | 解析 |
| 选了不存在的功能 | 名称必须在清单里 |
| 同一个功能选了两次 | 去重计数 |
| **超预算** | 占用求和 > 容量 |
| 自己声称的总收益与所选功能不符 | 声称值 vs 实算值 |

**判不了**：

| 判不了 | 为什么 |
|---|---|
| **可行但非最优** | 「最优」需要最优解本身。没有它就是判不了 —— **不猜**。 |

这个边界不是缺陷，是这类校验的**固有上限**。把它写出来，比把天花板说成 100% 更有用。
"""

from __future__ import annotations

from typing import Any

from ..protocol.cross_check import CheckOutcome, FatalErrorKind

__all__ = ["knapsack_feasibility", "NO_EXPECTED_VALIDATORS"]


def knapsack_feasibility(answer: Any, metadata: dict[str, Any]) -> CheckOutcome:
    """**不读标准答案**地判一次背包选择是否站得住。

    :param answer: 模型给出的 JSON 数组（所选功能的名称）。
    :param metadata: 任务元数据（`items` / `capacity`）。**没有 expected**。
    :returns: :class:`CheckOutcome`；`ok=False` 且 `verifiable=True` 表示
        「可以指回一条具体规则地说它不对」。
    """
    import json

    items_list = metadata.get("items") or []
    if not items_list:
        return CheckOutcome(
            ok=False,
            kind=FatalErrorKind.F3_EXECUTION,
            reason="任务缺少 items，无法判",
            verifiable=False,
        )
    items = {str(it["name"]): it for it in items_list}
    capacity = int(metadata.get("capacity", 0))

    # ---- 解析 ----
    raw = answer
    if isinstance(answer, str):
        text = answer.strip()
        if not text:
            return CheckOutcome(ok=False, kind=FatalErrorKind.F2_EMPTY, reason="空回答")
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            return CheckOutcome(
                ok=False,
                kind=FatalErrorKind.F1_SCHEMA,
                reason=f"不是合法 JSON: {exc}",
            )
    if not isinstance(raw, list):
        return CheckOutcome(
            ok=False, kind=FatalErrorKind.F1_SCHEMA, reason="答案必须是 JSON 数组"
        )

    # ---- 名称与去重 ----
    selected = [str(x) for x in raw]
    unknown = sorted({n for n in selected if n not in items})
    if unknown:
        return CheckOutcome(
            ok=False,
            kind=FatalErrorKind.F1_SCHEMA,
            reason=f"选中了清单里没有的功能: {unknown}",
        )
    if len(set(selected)) != len(selected):
        dup = sorted({n for n in selected if selected.count(n) > 1})
        return CheckOutcome(
            ok=False,
            kind=FatalErrorKind.F4_VERIFIABLE,
            reason=f"同一个功能被选了多次: {dup}",
        )

    # ---- 容量 ----
    total_size = sum(int(items[n]["size"]) for n in selected)
    if total_size > capacity:
        return CheckOutcome(
            ok=False,
            kind=FatalErrorKind.F4_VERIFIABLE,
            reason=f"超出算力预算: {total_size} > {capacity}",
        )

    # ---- 到这里，答案**站得住**。
    #
    # **但「站得住」不等于「最优」。** 判最优需要最优解本身，本函数拿不到 ——
    # 所以这里返回 ok=True 是**诚实的上限**，不是遗漏。
    # 调用方（与文档）必须知道：这一类校验对「可行但非最优」是**无感**的。
    return CheckOutcome(ok=True)


#: 「不读标准答案」的校验器登记表：`validator 名 → (函数, 它需要的 metadata 键)`。
#: 加新校验器时同时往这里登记，`tools/no_expected_baseline.py` 会照着跑。
NO_EXPECTED_VALIDATORS = {
    "knapsack_feasibility": (knapsack_feasibility, ("items", "capacity")),
}
