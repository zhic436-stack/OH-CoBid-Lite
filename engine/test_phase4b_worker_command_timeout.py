"""Phase 4B correctness：worker 的命令执行必须有界（超时不得让 run 永久挂住）。

真实事故复现：worker 执行命令时，Windows 上 shell=True 的孙进程继承 stdout 管道，
只 kill cmd.exe 会让 communicate() 永久阻塞 —— 一个真实 run 因此卡住 20 分钟。
本测试断言：超时后返回**有界失败**（timed_out=True、exit_code 非零），且不阻塞。
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import worker_runtime as wr          # noqa: E402


class _WS:
    def __init__(self, root):
        self.root = root

    def _declared_ok(self, rel):
        return True


def test_hanging_command_is_bounded_and_returns_timeout(tmp_path):
    rt = wr.WorkerRuntime.__new__(wr.WorkerRuntime)      # 只测 _run，不建整机
    rt.ws = _WS(str(tmp_path))
    rt.command_timeout = 3
    t0 = time.time()
    obs = rt._run('python -c "import time; time.sleep(120)"')
    dt = time.time() - t0
    assert dt < 60, "有界执行失效：耗时 %.1fs" % dt
    assert obs.get("timed_out") is True, obs
    assert obs["exit_code"] != 0, obs


def test_normal_command_still_returns_zero(tmp_path):
    rt = wr.WorkerRuntime.__new__(wr.WorkerRuntime)
    rt.ws = _WS(str(tmp_path))
    rt.command_timeout = 30
    obs = rt._run('python -c "print(1)"')
    assert obs["exit_code"] == 0, obs
    assert obs.get("timed_out") is False
    assert "1" in obs["stdout"]
