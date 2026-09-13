"""任务数据集：构建、落盘与加载。

**规模收敛决定**（2026-09-13 与用户确认）：原方案的 6 类 × 20 实例 = 120 tasks
在"1 人 + 剩余工期"条件下不可达，收敛为 **6 类 × 5 实例 = 30 tasks**，
对齐方案自身设定的 30-Task E2E Gate。

真正参与统计的样本量（N）由 W3 的 power analysis 决定；本模块只负责
按模板确定性地生成任务，**不在这里做样本量决策**。
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Iterable

from .generators import CATEGORIES, GENERATORS
from .schemas import TaskSpec

DEFAULT_SEED = 20260913
DEFAULT_INSTANCES_PER_TEMPLATE = 5


def build_dataset(
    instances_per_template: int = DEFAULT_INSTANCES_PER_TEMPLATE,
    seed: int = DEFAULT_SEED,
) -> list[TaskSpec]:
    """按 6 类模板生成数据集；同一 seed 必得同一结果。"""
    if instances_per_template < 1:
        raise ValueError("instances_per_template 至少为 1")
    rng = random.Random(seed)
    tasks: list[TaskSpec] = []
    for category in CATEGORIES:
        generate = GENERATORS[category]
        for index in range(1, instances_per_template + 1):
            tasks.append(generate(rng, index))
    return tasks


def save_dataset(tasks: Iterable[TaskSpec], path: str | Path, *, seed: int = DEFAULT_SEED) -> Path:
    """把数据集写成 JSON（含 seed，便于复现）。"""
    task_list = list(tasks)
    payload = {
        "seed": seed,
        "count": len(task_list),
        "categories": list(CATEGORIES),
        "tasks": [task.to_dict() for task in task_list],
    }
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_dataset(path: str | Path) -> list[TaskSpec]:
    """从 JSON 读回数据集。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return [TaskSpec.from_dict(item) for item in payload["tasks"]]
