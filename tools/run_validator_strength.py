#!/usr/bin/env python3
"""一键入口：A3 验证器强度消融（H3）。默认只做配置检查；--real 跑四格真实层。"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from ohcobid.experiments.validator_strength import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
