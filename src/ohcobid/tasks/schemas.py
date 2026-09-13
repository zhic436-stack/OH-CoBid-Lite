"""任务规格：数据集的基本单元。

一个任务必须同时具备三样东西（方案第十三、十四节）：

- 给 Agent 的输入（``prompt``）；
- **标准答案或可验证的判定依据**（``expected`` / ``metadata``）；
- 一个**程序化 validator**，能自动判定 ``Correct / Incorrect``，
  不允许用另一个 LLM 做主观评价。

注意：``expected`` 属于评测方资产，**绝不能下发给 Agent**——对外暴露的视图由
:meth:`TaskSpec.to_public_dict` 提供，它只包含 ``task_id`` / ``category`` / ``prompt``。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TaskSpec:
    """一个任务实例。"""

    task_id: str
    category: str
    prompt: str
    expected: Any
    validator: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """完整视图（落盘用，含标准答案）。"""
        return {
            "task_id": self.task_id,
            "category": self.category,
            "prompt": self.prompt,
            "expected": self.expected,
            "validator": self.validator,
            "metadata": self.metadata,
        }

    def to_public_dict(self) -> dict[str, Any]:
        """下发视图：**不含 expected 与 metadata**。"""
        return {
            "task_id": self.task_id,
            "category": self.category,
            "prompt": self.prompt,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskSpec":
        missing = [
            name
            for name in ("task_id", "category", "prompt", "expected", "validator")
            if name not in data
        ]
        if missing:
            raise ValueError(f"任务缺少字段: {missing}")
        return cls(
            task_id=str(data["task_id"]),
            category=str(data["category"]),
            prompt=str(data["prompt"]),
            expected=data["expected"],
            validator=str(data["validator"]),
            metadata=dict(data.get("metadata", {})),
        )
