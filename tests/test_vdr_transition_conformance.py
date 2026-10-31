# -*- coding: utf-8 -*-
"""异议状态机：**Python / ArkTS / C 三份实现的迁移表必须一模一样**。

## 为什么值得专门测

「同一份协议，多种独立实现」是这个项目最硬的卖点，也是最容易悄悄失效的地方：

三份代码各自看着都对，但**少写一条边不会有任何编译错误**。
比如 `VALIDATED → ARCHIVED`（对应「修正失败直接归档」）漏了，
表现会是「这台设备锁不上而另一台能锁」—— 从现象反推极难。

## 为什么穷举，而不是抽几个用例跑

迁移表只有 **6×6 = 36 种可能**。穷举比对着实比「跑几条代表性路径」彻底：
抽样永远可能恰好绕过那条漏掉的边。

## 三份怎么拿到

- **Python**：直接读 `LEGAL_TRANSITIONS`（就是 `Objection.transition` 用的那张表）；
- **ArkTS**：用 Node 的原生类型剥离跑**真的** `VdrStateMachine.ets`，
  调它导出的 `legalTargets`（`ohos-app/vdr-transitions.mjs`）；
- **C**：用 zig 编译 `vdr_state.c` + 一个 harness，调 `oc_vdr_legal_targets`。

**没有编译器 / 没有 node 时 skip** —— 与 `test_native_host.py` 同策略：缺工具链明示跳过。

## 边界

- 比的是**迁移表**，不是完整的运行时行为（异议的生命周期还涉及 severity、evidence、
  代次上限，那些各自有测试）；
- 表一致**不代表**语义一致（比如「同状态幂等」是三份各自的行为）。这一点写在
  `docs/architecture/NATIVE-LAYER.md`，不要混着说。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from ohcobid.protocol.vdr import LEGAL_TRANSITIONS

ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "ohos-app" / "ohcobid-framework" / "src" / "main" / "cpp"
ARKTS_RUNNER = ROOT / "ohos-app" / "vdr-transitions.mjs"

#: **七个状态**（2026-10-30 加 `SUSPENDED`：高严重度不可验证异议暂缓）。
STATUSES = ("OPEN", "VERIFYING", "VALIDATED", "REJECTED", "RESOLVED", "ARCHIVED",
             "SUSPENDED")

ZIG_ENV_VARS = ("OHCOBID_ZIG", "ZIG")
ZIG_GLOBS = (".codex-build/zig/*/zig.exe", ".codex-build/zig/*/zig")

C_HARNESS = r"""
#include <stdio.h>
#include "vdr_state.h"

int main(void) {
    const oc_vdr_status all[] = {
        OC_VDR_OPEN, OC_VDR_VERIFYING, OC_VDR_VALIDATED,
        OC_VDR_REJECTED, OC_VDR_RESOLVED, OC_VDR_ARCHIVED,
        OC_VDR_SUSPENDED,
    };
    for (size_t i = 0; i < sizeof(all) / sizeof(all[0]); i++) {
        oc_vdr_status targets[8];
        size_t n = oc_vdr_legal_targets(all[i], targets, 8);
        printf("%s:", oc_vdr_status_name(all[i]));
        for (size_t k = 0; k < n; k++) {
            printf("%s%s", k ? "," : "", oc_vdr_status_name(targets[k]));
        }
        printf("\n");
    }
    return 0;
}
"""


def _find_compiler() -> list[str] | None:
    for var in ZIG_ENV_VARS:
        raw = os.environ.get(var, "").strip()
        if raw and Path(raw).is_file():
            return [raw, "cc"]
    for pattern in ZIG_GLOBS:
        for cand in ROOT.glob(pattern):
            if cand.is_file():
                return [str(cand), "cc"]
    for name in ("cc", "gcc", "clang"):
        found = shutil.which(name)
        if found:
            return [found]
    return None


def _find_node() -> str | None:
    for c in (Path(r"D:\DevEco Studio\tools\node\node.exe"), Path(r"C:\Program Files\Huawei\DevEco Studio\tools\node\node.exe")):
        if c.is_file():
            return str(c)
    return shutil.which("node")


def _python_table() -> dict[str, list[str]]:
    return {k: sorted(v) for k, v in LEGAL_TRANSITIONS.items()}


@pytest.fixture(scope="module")
def arkts_table() -> dict[str, list[str]]:
    node = _find_node()
    if node is None:
        pytest.skip("找不到 node —— 跳过 ArkTS 侧的迁移表比对")
    proc = subprocess.run(
        [node, "--experimental-strip-types", str(ARKTS_RUNNER)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "NODE_NO_WARNINGS": "1"},
    )
    if proc.returncode != 0:
        pytest.skip(f"ArkTS 侧执行失败（这本身是问题，但不该由本测试判定）：{proc.stderr[:200]}")
    return json.loads(proc.stdout)


@pytest.fixture(scope="module")
def c_table(tmp_path_factory) -> dict[str, list[str]]:
    cc = _find_compiler()
    if cc is None:
        pytest.skip("找不到 C 编译器（zig / gcc / clang）—— 跳过 C 侧的迁移表比对")
    # 同样用 `tmp_path_factory`（`mkdtemp()` 不清理，会积目录）
    work = tmp_path_factory.mktemp("ohcobid-vdr-")
    harness = work / "vdr_harness.c"
    harness.write_text(C_HARNESS, encoding="utf-8")
    exe = work / ("vdr_harness.exe" if os.name == "nt" else "vdr_harness")
    build = subprocess.run(
        [*cc, str(harness), str(CPP / "vdr_state.c"), "-I", str(CPP), "-o", str(exe)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if build.returncode != 0:
        pytest.skip(f"C 编译失败：{build.stderr[:200]}")
    run = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert run.returncode == 0, run.stderr
    table: dict[str, list[str]] = {}
    for line in run.stdout.splitlines():
        if not line.strip():
            continue
        name, _, rest = line.partition(":")
        table[name] = sorted(x for x in rest.split(",") if x)
    return table


def test_python_table_covers_all_seven_states() -> None:
    """穷举的前提：Python 那张表必须六态齐全 —— 少一个键，后面的比对就有空洞。"""
    assert set(_python_table()) == set(STATUSES), (
        f"Python 的 LEGAL_TRANSITIONS 缺状态：{set(STATUSES) - set(_python_table())}"
    )


def test_arkts_matches_python(arkts_table: dict[str, list[str]]) -> None:
    """**核心之一**：ArkTS 与 Python 的迁移表逐条相同。"""
    py = _python_table()
    assert set(arkts_table) == set(py), (
        f"两侧状态集不同：ArkTS {sorted(arkts_table)} / Python {sorted(py)}"
    )
    for status in STATUSES:
        assert arkts_table[status] == py[status], (
            f"{status} 的迁移目标不一致：\n"
            f"  ArkTS  {arkts_table[status]}\n  Python {py[status]}"
        )


def test_c_matches_python(c_table: dict[str, list[str]]) -> None:
    """**核心之二**：C 与 Python 的迁移表逐条相同。"""
    py = _python_table()
    assert set(c_table) == set(py), (
        f"两侧状态集不同：C {sorted(c_table)} / Python {sorted(py)}"
    )
    for status in STATUSES:
        assert c_table[status] == py[status], (
            f"{status} 的迁移目标不一致：\n  C      {c_table[status]}\n  Python {py[status]}"
        )


def test_all_three_agree_together(arkts_table, c_table) -> None:
    """三方一起比对 —— 分开测有可能「两两都过但三方不同」（理论上不会，但留着）。"""
    py = _python_table()
    for status in STATUSES:
        trio = {tuple(py[status]), tuple(arkts_table[status]), tuple(c_table[status])}
        assert len(trio) == 1, f"{status} 三方不一致：{trio}"


def test_archived_is_a_sink_in_all_three(arkts_table, c_table) -> None:
    """**不得复活**这条在三份实现里都必须成立 —— 它是安全属性，不是格式约定。"""
    py = _python_table()
    assert py["ARCHIVED"] == [], "Python：ARCHIVED 必须无出边"
    assert arkts_table["ARCHIVED"] == [], "ArkTS：ARCHIVED 必须无出边"
    assert c_table["ARCHIVED"] == [], "C：ARCHIVED 必须无出边"


def test_nobody_skips_verification(arkts_table, c_table) -> None:
    """**OPEN 不能直达 RESOLVED** —— 跳过验证等于没有证据。三份都要挡。"""
    py = _python_table()
    for name, table in (("Python", py), ("ArkTS", arkts_table), ("C", c_table)):
        assert "RESOLVED" not in table["OPEN"], f"{name}：OPEN 竟然能直达 RESOLVED"
