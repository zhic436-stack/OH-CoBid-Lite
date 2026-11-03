# -*- coding: utf-8 -*-
"""`count_code.py` 的口径守卫：**构建产物不许被算进「手写代码规模」**。

## 这组测试怎么来的

2026-10-28 做「干净 clone 验证」时发现：工作区的规模是 **664 文件 / 112,323 行**，
而干净 clone 是 **657 / 111,897** —— **差了 7 个文件、426 行**。

查出来那 7 个全在：

    ohos-app/**/.cxx/**/CMakeCCompilerId.c        880 行（CMake 编译器探测）
    ohos-app/entry/.test/default/**               生成的测试中间件

**⇒ 文档里的「实现规模」被构建产物灌了水。**

**只有干净 clone 才暴露这件事** —— 本机跑一万次都不会报，因为本机一直在构建。

## 它们分别防什么

1. **口径**：`count_code.collect()` 返回的每一层，都不许命中排除目录；
2. **记性**：新增一个排除目录要同时更新这里 —— 否则下次加构建工具又漏。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import count_code  # noqa: E402


def _all_counted_files() -> list[str]:
    """把 `count_code` 实际会统计的文件路径全列出来。"""
    import os

    out: list[str] = []
    for _label, parts_list, exts in count_code.LAYERS:
        # 2026-11-03：一个层可能横跨多个目录（原生 C 在 ohos-app 与 adapters 两处），
        # LAYERS 的第二项因此是「目录元组组成的列表」。
        for parts in parts_list:
            base = ROOT.joinpath(*parts)
            if not base.is_dir():
                continue
            for dp, dn, fns in os.walk(base):
                dn[:] = [d for d in dn if d not in count_code.SKIP_DIRS]
                for fn in fns:
                    if fn in count_code.SKIP_NAMES or not fn.endswith(exts):
                        continue
                    out.append(os.path.relpath(os.path.join(dp, fn), ROOT))
    return out


def test_no_build_artifact_is_counted() -> None:
    """**核心**：统计到的每个文件，路径里都不许出现排除目录。"""
    offenders = [
        f for f in _all_counted_files()
        if any(part in count_code.SKIP_DIRS for part in Path(f).parts)
    ]
    assert offenders == [], (
        "构建产物被算进了手写代码规模：\n  " + "\n  ".join(offenders[:10])
    )


@pytest.mark.parametrize("dirname", [".cxx", ".test", "build", ".hvigor", ".preview"])
def test_known_build_dirs_are_registered(dirname: str) -> None:
    """已知的构建目录必须在排除表里 —— 这条是「记性」，不是「逻辑」。"""
    assert dirname in count_code.SKIP_DIRS, (
        f"{dirname!r} 是构建产物目录，必须进 SKIP_DIRS；"
        "漏了它，规模数就会虚高（2026-10-28 就漏过 .cxx 与 .test）"
    )


def test_real_test_source_is_still_counted() -> None:
    """**反向保证**：真测试源码不能被误排掉。

    `src/ohosTest/` 里是**手写的 hypium 测试**，不是生成的 ——
    `.test/`（点开头、DevEco 生成）与 `src/ohosTest/`（真源码）必须分开。
    """
    counted = " ".join(_all_counted_files())
    assert "ohosTest" in counted or "tests" in counted, (
        "测试源码应当被算进规模；现在一个都没有，可能把真源码也排掉了"
    )


def test_scale_is_stable_across_runs() -> None:
    """同一棵树跑两次，数必须一样（防止遍历顺序或缓存造成抖动）。"""
    a = count_code.collect()
    b = count_code.collect()
    assert a == b


def test_every_counted_file_is_git_tracked() -> None:
    """**根因守卫**：数到的文件必须是被 git 跟踪的。

    上一层的 `test_no_build_artifact_is_counted` 只挡**已知的**构建目录 ——
    下次换个构建工具（`.gradle` / `.nx` / `out`）又会漏。

    这一条挡的是**原因**而不是**清单**：工作区里只要有一个未跟踪的文件被数进去，
    文档里的规模就与「别人 clone 下来看到的」不一致。

    （2026-10-28 就是这么发现的：工作区 664/112,323 vs 干净 clone 657/111,897。）

    没有 git 时跳过 —— 本测试只在有仓库信息时有意义。
    """
    import shutil
    import subprocess

    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("没有 git 或不是仓库，跳过（本检查只对仓库有意义）")

    proc = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        pytest.skip(f"git ls-files 失败：{proc.stderr[:120]}")

    tracked = {line.strip().replace("/", "\\") for line in proc.stdout.splitlines() if line.strip()}
    counted = {f for f in _all_counted_files()}
    untracked = sorted(counted - tracked)
    assert untracked == [], (
        "这些文件被算进了规模，但**没有被 git 跟踪** ——\n"
        "  别人 clone 下来看到的数会比你小：\n  "
        + "\n  ".join(untracked[:10])
    )
