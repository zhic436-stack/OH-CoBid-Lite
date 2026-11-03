"""实验资产与「冻结通信底座」的最小绑定。

2026-09-16：通信底座验收通过并冻结为 tag ``bridge-channel-v1.0-verified``（commit
``cb285c3``，六项预登记判据全 PASS，见 docs/TRANSPORT-BASE-FREEZE-V1.0.md）。此后任何实验
数据都必须能自证「跑在哪个版本上」，否则跨设备能力的主张不可追溯。

这里刻意只做四字段绑定，不做环境采集系统 / 容器信息 / 硬件拓扑——项目是比赛工程，
不是论文复现平台。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

#: 冻结的通信底座。改动底座必须同步改这里，否则实验结果会声称跑在一个
#: 并不存在的版本上——那正是本项目最不能容忍的一类过头话。
COMMUNICATION_BASELINE: dict[str, str] = {
    "tag": "bridge-channel-v1.0-verified",
    "commit": "cb285c3",
    # 被实际部署、实际跑通六项判据的那一份桥二进制自报的构建标识。
    "build_id": "cb285c3",
}


def repo_commit(default: str = "unknown") -> str:
    """当前实验代码的 git 提交，用于把数据钉在源码版本上。"""
    try:
        proc = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return default
    out = (proc.stdout or "").strip()
    return out if proc.returncode == 0 and out else default


def experiment_meta(transport: str) -> dict[str, str]:
    """写进结果文件顶层的最小版本绑定。"""
    return {
        "git_commit": repo_commit(),
        "bridge_tag": COMMUNICATION_BASELINE["tag"],
        "bridge_build_id": COMMUNICATION_BASELINE["build_id"],
        "transport": transport,
    }
