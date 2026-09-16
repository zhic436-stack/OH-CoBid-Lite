"""L4 跨设备最小 G3 的一键入口。

判据预登记写在 :mod:`ohcobid.experiments.cross_device` 里（跑之前就存在，跑完不改）；
本文件只是把那个模块挂到命令行上。

用法：
    python tools/run_cross_device_g3.py                      # 环回（默认，离线）
    python tools/run_cross_device_g3.py --transport dsoftbus # 经设备侧桥（需先配好环境）
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ohcobid.experiments.cross_device import main

if __name__ == "__main__":
    raise SystemExit(main())
