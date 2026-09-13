"""执行顺序测试：默认**交错**，避免外部扰动惩罚后跑的方法。

背景（WORKLOG 第 17 次会话）：早期实现是"方法在外层、任务在内层"——
先跑完 G0 的全部任务，再跑 G1……离线环境下无害，但在真实模型下会出大问题：
外部服务中途劣化时，**后跑的方法独自承担全部失败**。
实测中 G0/G1 正常而 G3 全灭，就是这个顺序造成的假象。

改成"任务在外层"后，网络抖动、服务限流这类扰动会被摊平到各个方法上。
"""

from __future__ import annotations

from ohcobid.baselines import CoBidMethod, IndependentMultiAgentMethod, SingleAgentMethod
from ohcobid.experiments.runner import iter_runs
from ohcobid.tasks import build_dataset


def _methods():
    return [SingleAgentMethod(), IndependentMultiAgentMethod(), CoBidMethod()]


def test_interleaved_order_alternates_methods_within_one_task():
    tasks = build_dataset(instances_per_template=1)  # 6 个任务
    methods = _methods()
    sequence = list(iter_runs(methods, tasks, [0]))

    assert len(sequence) == len(tasks) * len(methods)

    # 前三项应当属于**同一个任务**、三个**不同方法**
    head = sequence[: len(methods)]
    assert {task.task_id for _, _, task in head} == {tasks[0].task_id}
    assert len({method.name for _, method, _ in head}) == len(methods)


def test_grouped_order_keeps_one_method_contiguous():
    tasks = build_dataset(instances_per_template=1)
    methods = _methods()
    sequence = list(iter_runs(methods, tasks, [0], interleave=False))

    first_method = sequence[0][1].name
    leading = [method.name for _, method, _ in sequence[: len(tasks)]]
    assert set(leading) == {first_method}


def test_both_orders_cover_exactly_the_same_combinations():
    tasks = build_dataset(instances_per_template=1)
    methods = _methods()
    seeds = [0, 1]

    interleaved = {
        (seed, method.name, task.task_id)
        for seed, method, task in iter_runs(methods, tasks, seeds)
    }
    grouped = {
        (seed, method.name, task.task_id)
        for seed, method, task in iter_runs(methods, tasks, seeds, interleave=False)
    }

    assert interleaved == grouped
    assert len(interleaved) == len(seeds) * len(tasks) * len(methods)
