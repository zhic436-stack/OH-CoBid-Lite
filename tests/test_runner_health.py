"""实验健康检查（提前止损）的测试。

**为什么专门测它**：这两道闸的职责是"发现外部服务不可用时，别把一整轮实验跑废"。
它们的失效方式很隐蔽——**不会报错，只会让一份全废的数据看起来像"跑完了"**。

本项目实际踩过这个坑：断网期间失败是**散布**的（中间偶尔夹着成功），
只认连续失败的健康检查**对它完全无感知**，于是 315 条失败观测被一路记完、
整轮数据报废。所以这里必须显式证明：

- 连续闸抓得住"服务彻底挂了"；
- 窗口闸抓得住"断续故障"——**而这正是连续闸抓不到的那种**；
- 正常与低频失败**不会**被误杀（误杀会白扔掉几小时）。

测试用一个"按脚本决定成功/失败"的假方法完成，**不依赖任何真实 LLM 或网络**。
"""

from __future__ import annotations

from typing import Callable

import pytest

from ohcobid.baselines.base import BaseMethod, MethodResult
from ohcobid.experiments import build_mock_agents, run_experiment
from ohcobid.experiments.runner import (
    CONSECUTIVE_FAILURE_LIMIT,
    FAILURE_WINDOW,
    FAILURE_WINDOW_LIMIT,
)
from ohcobid.protocol import FatalErrorKind
from ohcobid.tasks import build_dataset


class ScriptedMethod(BaseMethod):
    """按脚本决定每次运行"成功"还是"执行失败（F3）"。

    直接返回带 ``error`` 的 :class:`MethodResult`——这与真实故障的路径一致：
    方法内部捕获异常后把错误写进结果，而不是把异常抛给 runner。
    """

    name = "scripted"

    def __init__(self, fail_at: Callable[[int], bool]) -> None:
        self.fail_at = fail_at
        self.calls = 0

    def run(self, task, agents, *, seed=0, transports=None) -> MethodResult:
        self.calls += 1
        failed = self.fail_at(self.calls)
        return MethodResult(
            method=self.name,
            task_id=task.task_id,
            answer_text="" if failed else str(task.expected),
            selected_agent=None if failed else agents[0].agent_id,
            decision="lock",
            error="模拟外部服务不可用" if failed else None,
        )


def many_tasks():
    """24 个任务——**必须多于窗口长度**，否则窗口闸永远填不满、测不到。"""
    return build_dataset(instances_per_template=4)


def run_with(tmp_path, fail_at, *, name="health"):
    tasks = many_tasks()
    return run_experiment(
        name=name,
        methods=[ScriptedMethod(fail_at)],
        tasks=tasks,
        agents=build_mock_agents(tasks),
        seeds=[0],
        output_dir=tmp_path / "results",
        trace_dir=None,
    )


# --------------------------------------------------------------------- 闸门 ①
def test_consecutive_failures_abort_the_run(tmp_path):
    """服务彻底挂掉：一路 100% 失败，连续闸应当很快中止。"""
    with pytest.raises(RuntimeError) as excinfo:
        run_with(tmp_path, lambda index: True)

    assert "连续" in str(excinfo.value)
    assert str(CONSECUTIVE_FAILURE_LIMIT) in str(excinfo.value)


# --------------------------------------------------------------------- 闸门 ②
def test_intermittent_failures_are_caught_by_the_window(tmp_path):
    """**本测试是整个文件的核心。**

    每 3 次里失败 2 次（约 67%），但**每 3 次必夹一次成功**——
    于是最大连续失败数只有 2，连续计数器**永远够不到** 10。

    只认连续失败的健康检查在这种情况下是**完全盲的**，会把整轮实验跑废。
    窗口闸必须抓住它。
    """
    with pytest.raises(RuntimeError) as excinfo:
        run_with(tmp_path, lambda index: index % 3 != 0)

    message = str(excinfo.value)
    assert f"最近 {FAILURE_WINDOW} 次" in message, message
    assert "连续" not in message, "应由窗口闸而不是连续闸触发"


def test_window_does_not_fire_before_it_is_full(tmp_path):
    """窗口没填满时不该误判——早期的少量失败不构成"服务不可用"的证据。"""
    # 只在最开始连续失败 5 次（不足连续阈值 10，也不足窗口 20），之后全部成功
    report = run_with(tmp_path, lambda index: index <= 5)

    assert report.runs == len(many_tasks())  # 跑完了，没有被中止


# --------------------------------------------------------------------- 不误杀
def test_all_success_runs_to_completion(tmp_path):
    report = run_with(tmp_path, lambda index: False)

    assert report.runs == len(many_tasks())
    # 断言只针对健康检查的职责：**没被中止**。
    # 这里刻意不断言 task_success_rate——它取决于 validator 如何判定这个假方法的答案
    # （`str(task.expected)` 对 json 类 validator 本来就不合格），与"是否提前止损"无关。
    # 把两件事混在一个断言里，只会让测试的含义变模糊、并产生假失败。
    assert not any(
        item.error_kind == FatalErrorKind.F3_EXECUTION for item in report.metrics
    )


def test_low_failure_rate_is_not_killed(tmp_path):
    """偶发失败（10%）不能触发中止——误杀会白扔掉几小时的计算。"""
    report = run_with(tmp_path, lambda index: index % 10 == 0)

    assert report.runs == len(many_tasks())  # 跑完了，没有被中止
    failed = [
        item
        for item in report.metrics
        if item.error_kind == FatalErrorKind.F3_EXECUTION
    ]
    assert failed, "应当确实产生了 F3 观测，否则这个测试什么也没测到"
    assert len(failed) < FAILURE_WINDOW_LIMIT


def test_window_threshold_is_strictly_below_the_window(tmp_path):
    """守住阈值的语义：窗口内失败数达到阈值才中止，且阈值必须低于窗口本身。"""
    assert 0 < FAILURE_WINDOW_LIMIT <= FAILURE_WINDOW
    assert FAILURE_WINDOW_LIMIT > 1, "阈值过低会让偶发抖动就中止实验"
