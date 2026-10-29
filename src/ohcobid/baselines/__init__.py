"""对照方法：G0 / G1 / G2 / G3 及其消融变体。

正式主实验只保留两个核心消融（方案第十二节）：

- ``Full``：Bid + Calibration + Cross-check + Lock
- ``-Cross-check``：Bid + Calibration + Lock
- ``-Calibration``：Raw Bid + Cross-check + Lock

``-Bid`` 属可选扩展实验，不作为主逻辑，故不在此提供。
"""

from .base import BaseMethod, MethodResult
from .cobid import CoBidMethod
from .debate import DebateMethod
from .independent import IndependentMultiAgentMethod, majority_vote
from .single import SingleAgentMethod
# G0 + 门：**把「多 Agent」拿掉，只留「门」** —— 用来隔离门控的贡献（外部评审 P1）
from .single_validator_gate import SingleValidatorGateMethod

DEBATE = "G2_debate"
FULL = "G3_ohcobid_full"
NO_CROSS_CHECK = "G3_ohcobid_no_cross_check"
NO_CALIBRATION = "G3_ohcobid_no_calibration"


def cobid_variants(**kwargs) -> list[CoBidMethod]:
    """返回 Full 与两个消融变体。"""
    return [
        CoBidMethod(name=FULL, use_calibration=True, use_cross_check=True, **kwargs),
        CoBidMethod(name=NO_CROSS_CHECK, use_calibration=True, use_cross_check=False, **kwargs),
        CoBidMethod(name=NO_CALIBRATION, use_calibration=False, use_cross_check=True, **kwargs),
    ]


def main_methods() -> list[BaseMethod]:
    """四组正式对照方法：G0 / G1 / G2 / G3。"""
    return [
        SingleAgentMethod(),
        # **`SingleValidatorGateMethod` 故意不在这里。**
        #
        # 2026-10-30（外部评审）：它已经实现、有 5 条测试，但**900 次主实验里没有它的数据**。
        # 挂进 `main_methods()` 会让人以为「门就够了」有数据支撑 —— 而那是暗示，不是证据。
        #
        # **撤出，等重跑后再挂。** 用 `single_validator_gate_baselines()` 显式取。
        IndependentMultiAgentMethod(),
        DebateMethod(),
        CoBidMethod(name=FULL),
    ]


def single_validator_gate_baselines() -> list[BaseMethod]:
    """**已实现但未跑主实验**的那条基线。

    `G0_single_gate` 用来隔离「门」的贡献（单 Agent + 同一校验器 + 同一道门）。
    它不进 `main_methods()`，因为**900 次主实验没有它的数据** ——
    文档里不能出现「它与 G3 对比」的任何数字。

    **⇒ 要用它出数字，必须先重跑整套实验（要 API key），再挂进 `main_methods()`。**
    """
    return [SingleValidatorGateMethod()]


__all__ = [
    "BaseMethod",
    "MethodResult",
    "CoBidMethod",
    "DebateMethod",
    "IndependentMultiAgentMethod",
    "SingleAgentMethod",
    "SingleValidatorGateMethod",
    "majority_vote",
    "cobid_variants",
    "main_methods",
    "single_validator_gate_baselines",
    "DEBATE",
    "FULL",
    "NO_CROSS_CHECK",
    "NO_CALIBRATION",
]
