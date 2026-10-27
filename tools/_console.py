# -*- coding: utf-8 -*-
"""把 markdown 标记从**终端输出**里去掉。

## 为什么要

2026-10-28，逐字读 `python tools/no_expected_baseline.py` 的输出时看到：

    关键约束：校验器签名是 `knapsack_feasibility(answer, metadata)` —— **没有 expected 参数**

**反引号和星号原样印在终端里。** 评委跑这几条命令（PPT 上写着「三件能当场核对的事」）
看到的是一行没渲染的 markdown。

这和 PPT 里 `**` 印在纸上是同一个毛病，只是换了个出口：
**写的时候是给人读的，读的时候是给终端看的。**

## 为什么是「屏蔽 print」而不是逐句改

全仓扫下来有 **24 处** `print` 字面量带 markdown 标记，散在 20 个文件里。
逐句改是 24 次编辑、24 次可能改错；而在每个工具顶部把 `print` 遮一层，
是**一个文件两行**，且以后新加的 print 自动受益。

    from _console import plain_print as print   # noqa: A001

## 去掉什么、留下什么

- 去掉：`**`（粗体标记）、`` ` ``（行内代码标记）
- 保留：`-` `·` `⇒` `⚠️` `✓` `✗` 这些**真的能看**的符号

只对 `str` 参数生效；非字符串原样传给真正的 `print`。
"""

from __future__ import annotations

import builtins

__all__ = ["plain", "plain_print"]

_real_print = builtins.print


def plain(value: object) -> object:
    """去掉 markdown 标记；非字符串原样返回。"""
    if not isinstance(value, str):
        return value
    return value.replace("**", "").replace("`", "")


def plain_print(*args: object, **kwargs: object) -> None:
    """与 `print` 同签名，但会先洗掉 markdown 标记。"""
    _real_print(*[plain(a) for a in args], **kwargs)  # type: ignore[arg-type]
