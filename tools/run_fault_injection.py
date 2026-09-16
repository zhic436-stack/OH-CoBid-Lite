#!/usr/bin/env python3
"""一键入口：VDR 定向故障注入实验（C 阶段）。默认离线；--real 追加真实 Agent 修正层。"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from ohcobid.experiments.fault_injection import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
