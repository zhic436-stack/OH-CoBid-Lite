"""生成任务数据集：``python -m ohcobid.tasks``

输出到 ``datasets/tasks_v1.json``（相对当前工作目录），内容包含 seed，
保证任何人可复现同一份数据集。
"""

from __future__ import annotations

from pathlib import Path

from .registry import DEFAULT_SEED, build_dataset, save_dataset

DEFAULT_OUTPUT = Path("datasets") / "tasks_v1.json"


def main(output: str | Path = DEFAULT_OUTPUT) -> Path:
    tasks = build_dataset(seed=DEFAULT_SEED)
    target = save_dataset(tasks, output, seed=DEFAULT_SEED)
    by_category: dict[str, int] = {}
    for task in tasks:
        by_category[task.category] = by_category.get(task.category, 0) + 1
    summary = "、".join(f"{name}×{count}" for name, count in sorted(by_category.items()))
    print(f"已生成 {len(tasks)} 个任务（{summary}）-> {target.resolve()}")
    return target


if __name__ == "__main__":
    main()
