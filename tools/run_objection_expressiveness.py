#!/usr/bin/env python3
"""一键入口：A2 异议信息密度实验（H2）。默认离线；--real 跑两臂真实层。"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from ohcobid.experiments.objection_expressiveness import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
