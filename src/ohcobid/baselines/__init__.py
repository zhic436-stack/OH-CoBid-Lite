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
        SingleValidatorGateMethod(),
        IndependentMultiAgentMethod(),
        DebateMethod(),
        CoBidMethod(name=FULL),
    ]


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
    "DEBATE",
    "FULL",
    "NO_CROSS_CHECK",
    "NO_CALIBRATION",
]
