"""实验层：runner、Agent 组装与命令行入口。"""

from .factory import build_mock_agents
from .runner import profile_snapshot, run_experiment, warmup_calibration

__all__ = [
    "build_mock_agents",
    "run_experiment",
    "warmup_calibration",
    "profile_snapshot",
]
