#!/usr/bin/env python3
"""一键入口：G4_objection_loop 小规模实验（默认只做配置隔离检查）。"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from ohcobid.experiments.objection import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
