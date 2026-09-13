"""参考答案库：把任务集转换成 mock 模型可用的"提示词 -> 答案"映射。

这里**不是**在给 Agent 泄露答案：答案库只交给 ``ScriptedMockLLM`` 用于模拟
模型能力，Agent 侧收到的仍然是 :meth:`TaskSpec.to_public_dict` 的公开视图。

真实模型接入后本模块不再需要。
"""

from __future__ import annotations

import json
from typing import Iterable, Mapping

from ..tasks.schemas import TaskSpec


def reference_answer_text(task: TaskSpec) -> str:
    """把任务的标准答案渲染成文本形态（模型输出格式）。"""
    if task.validator == "knapsack_selection":
        selection = task.metadata.get("best_selection", [])
        return json.dumps(list(selection), ensure_ascii=False)
    if isinstance(task.expected, (dict, list)):
        return json.dumps(task.expected, ensure_ascii=False)
    return str(task.expected)


def build_answer_bank(tasks: Iterable[TaskSpec]) -> dict[str, str]:
    """构建 prompt -> 参考答案 的映射。"""
    return {task.prompt: reference_answer_text(task) for task in tasks}


def tasks_by_id(tasks: Iterable[TaskSpec]) -> Mapping[str, TaskSpec]:
    return {task.task_id: task for task in tasks}
