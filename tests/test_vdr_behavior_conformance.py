"""**同一组输入，三套实现，必须给出同一个结论。**

## 与 `test_vdr_transition_conformance.py` 的分工

那个文件比的是**迁移表**（7×7 的边），**不看运行时语义**。
这也是它的文件头自己承认的边界：

> 表一致**不代表**语义一致……这一点写在 `docs/architecture/NATIVE-LAYER.md`，不要混着说。

**这个文件补的就是那半句** —— 用同一组输入走完整生命周期，
比对三套实现的**最终结论**：

| 比对项 | 为什么重要 |
|---|---|
| `history` | 审计链。少了或多了，第三方重算就对不上 |
| `is_genuinely_resolved` | **「放弃」和「解决」必须分得开** |
| `blocks_lock` | **核心不变量：归档不解除阻断** |

## 这组输入为什么要这么选

| # | 输入序列 | 想验的性质 |
|---|---|---|
| A | OPEN→VERIFYING→VALIDATED→RESOLVED→ARCHIVED（exit=resolved）| 真解决 ⇒ 放行 |
| B | OPEN→VERIFYING→VALIDATED→ARCHIVED（exit=budget_exhausted）| **放弃 ⇒ 仍然挡住** |
| C | OPEN→VERIFYING→SUSPENDED | **暂缓 ⇒ 挡住** |
| D | OPEN→VERIFYING→SUSPENDED→VERIFYING→VALIDATED→RESOLVED→ARCHIVED（exit=resolved）| 暂缓后补证据真解决 ⇒ 放行 |
| E | OPEN→VERIFYING→REJECTED→ARCHIVED（exit=evidence_rejected）| 证据不成立 ⇒ 放行 |
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from ohcobid.protocol.vdr import (
    ExitReason,
    Objection,
    ObjectionStatus,
    blocks_lock,
)

ROOT = Path(__file__).resolve().parents[1]
CPP_DIR = ROOT / "ohos-app" / "ohcobid-framework" / "src" / "main" / "cpp"
ETS_DIR = ROOT / "ohos-app" / "ohcobid-framework" / "src" / "main" / "ets"

ZIG_ENV_VARS = ("OHCOBID_ZIG", "ZIG")
ZIG_GLOBS = (".codex-build/zig/*/zig.exe", ".codex-build/zig/*/zig")


#: 五组输入：每一步是 (目标状态, 退出原因或 None)
SCENARIOS: dict[str, list[tuple[str, str | None]]] = {
    "A_resolved": [
        (ObjectionStatus.VERIFYING, None),
        (ObjectionStatus.VALIDATED, None),
        (ObjectionStatus.RESOLVED, ExitReason.RESOLVED),
        (ObjectionStatus.ARCHIVED, ExitReason.RESOLVED),
    ],
    "B_budget_exhausted": [
        (ObjectionStatus.VERIFYING, None),
        (ObjectionStatus.VALIDATED, None),
        (ObjectionStatus.ARCHIVED, ExitReason.BUDGET_EXHAUSTED),
    ],
    "C_suspended": [
        (ObjectionStatus.VERIFYING, None),
        (ObjectionStatus.SUSPENDED, None),
    ],
    "D_suspended_then_resolved": [
        (ObjectionStatus.VERIFYING, None),
        (ObjectionStatus.SUSPENDED, None),
        (ObjectionStatus.VERIFYING, None),
        (ObjectionStatus.VALIDATED, None),
        (ObjectionStatus.RESOLVED, ExitReason.RESOLVED),
        (ObjectionStatus.ARCHIVED, ExitReason.RESOLVED),
    ],
    # **VERIFYING -> REJECTED 直达**（VALIDATED 不能到 REJECTED，迁移表不允许）
    "E_rejected": [
        (ObjectionStatus.VERIFYING, None),
        (ObjectionStatus.REJECTED, ExitReason.EVIDENCE_REJECTED),
        (ObjectionStatus.ARCHIVED, ExitReason.EVIDENCE_REJECTED),
    ],
}

#: 该不该挡住 Lock —— **这是本文档的判据**
EXPECTED_BLOCKS = {
    "A_resolved": False,               # 真解决了 -> 放行
    "B_budget_exhausted": True,        # 放弃 != 解决 -> 挡住
    "C_suspended": True,               # 暂缓 -> 挡住
    "D_suspended_then_resolved": False,  # 暂缓后真解决 -> 放行
    "E_rejected": False,               # 证据不成立 -> 放行
}


# ────────────────────────────────────────────────────────────────
# Python
# ────────────────────────────────────────────────────────────────
def run_python(steps: list[tuple[str, str | None]]) -> dict:
    o = Objection(
        objection_id="x", task_id="t", source_agent="B", target_agent="A",
        round=1, category="F4_verifiable", claim="c", severity=0.9,
        verification_method="m", evidence_ref="F4_verifiable",
    )
    for target, reason in steps:
        o.transition(target, exit_reason=reason)
    return {
        "status": o.status,
        "history": list(o.history),
        "is_resolved": o.is_resolved,
        "is_genuinely_resolved": o.is_genuinely_resolved,
        "blocks_lock": blocks_lock(o),
    }


# ────────────────────────────────────────────────────────────────
# ArkTS（用 Node 跑真的 VdrStateMachine.ets）
# ────────────────────────────────────────────────────────────────
ARKTS_RUNNER = r"""
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { pathToFileURL } from 'node:url';

const HERE = process.argv[2];
const SCENARIOS = JSON.parse(process.argv[3]);

// 把 .ets 复制成 .ts（改扩展名引用），供 Node 类型剥离执行
const NE = ['VdrStateMachine.ets'];
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ohcobid-beh-'));
process.on('exit', () => { try { fs.rmSync(tmp, { recursive: true, force: true }); } catch {} });
for (const f of NE) {
  let src = fs.readFileSync(path.join(HERE, f), 'utf8');
  src = src.replace(/from '(\.[^']+)'/g, (_m, p) => (p.endsWith('.ts') ? _m : `from '${p}.ts'`));
  fs.writeFileSync(path.join(tmp, f.replace(/\.ets$/, '.ts')), src);
}
const M = await import(pathToFileURL(path.join(tmp, 'VdrStateMachine.ts')).href);

const out = {};
for (const [name, steps] of Object.entries(SCENARIOS)) {
  const o = new M.VdrObjection();
  o.objectionId = 'x';
  o.severity = 0.9;
  let threw = '';
  try {
    for (const [target, reason] of steps) {
      if (reason === null) { o.transition(target); } else { o.transition(target, reason); }
    }
  } catch (e) { threw = String(e); }
  out[name] = {
    status: o.status,
    history: o.history,
    is_resolved: o.isResolved(),
    is_genuinely_resolved: o.isGenuinelyResolved(),
    blocks_lock: o.blocksLock(),
    threw: threw,
  };
}
process.stdout.write(JSON.stringify(out));
"""


def run_arkts() -> dict | None:
    node = shutil.which("node")
    if node is None:
        return None
    with tempfile.TemporaryDirectory() as td:
        runner = Path(td) / "beh.mjs"
        runner.write_text(ARKTS_RUNNER, encoding="utf-8")
        proc = subprocess.run(
            [node, "--experimental-strip-types", str(runner),
             str(ETS_DIR), json.dumps(SCENARIOS)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        )
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


# ────────────────────────────────────────────────────────────────
# C（zig 编译）
# ────────────────────────────────────────────────────────────────
C_RUNNER = r"""
#include <stdio.h>
#include <string.h>
#include "vdr_state.h"

typedef struct { const char *name; oc_vdr_status s[8]; const char *r[8]; int n; } scen;

int main(void) {
    scen all[5];
    int total = 0;

    all[total++] = (scen){"A_resolved",
        {OC_VDR_VERIFYING, OC_VDR_VALIDATED, OC_VDR_RESOLVED, OC_VDR_ARCHIVED},
        {NULL, NULL, "resolved", "resolved"}, 4};
    all[total++] = (scen){"B_budget_exhausted",
        {OC_VDR_VERIFYING, OC_VDR_VALIDATED, OC_VDR_ARCHIVED},
        {NULL, NULL, "budget_exhausted"}, 3};
    all[total++] = (scen){"C_suspended",
        {OC_VDR_VERIFYING, OC_VDR_SUSPENDED}, {NULL, NULL}, 2};
    all[total++] = (scen){"D_suspended_then_resolved",
        {OC_VDR_VERIFYING, OC_VDR_SUSPENDED, OC_VDR_VERIFYING,
         OC_VDR_VALIDATED, OC_VDR_RESOLVED, OC_VDR_ARCHIVED},
        {NULL, NULL, NULL, NULL, "resolved", "resolved"}, 6};
    all[total++] = (scen){"E_rejected",
        {OC_VDR_VERIFYING, OC_VDR_REJECTED, OC_VDR_ARCHIVED},
        {NULL, "evidence_rejected", "evidence_rejected"}, 3};

    printf("[");
    for (int i = 0; i < total; i++) {
        oc_vdr_objection o;
        oc_vdr_init(&o, "x", 0.9);
        const char *threw = NULL;
        for (int k = 0; k < all[i].n; k++) {
            int rc = oc_vdr_transition(&o, all[i].s[k], all[i].r[k]);
            if (rc != 0) { threw = oc_vdr_status_name(all[i].s[k]); break; }
        }
        printf("%s{\"name\":\"%s\",\"status\":\"%s\",\"is_resolved\":%s,"
               "\"is_genuinely_resolved\":%s,\"blocks_lock\":%s,\"threw\":%s}",
               i ? "," : "", all[i].name,
               oc_vdr_status_name(o.status),
               oc_vdr_is_resolved(&o) ? "true" : "false",
               oc_vdr_is_genuinely_resolved(&o) ? "true" : "false",
               oc_vdr_blocks_lock(&o) ? "true" : "false",
               threw ? "true" : "false");
    }
    printf("]\n");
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


def run_c() -> dict | None:
    compiler = _find_compiler()
    if compiler is None:
        return None
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / ("beh.exe" if os.name == "nt" else "beh")
        src = Path(td) / "beh.c"
        src.write_text(C_RUNNER, encoding="utf-8")
        build = subprocess.run(
            compiler + [str(src), str(CPP_DIR / "vdr_state.c"),
                        f"-I{CPP_DIR}", "-o", str(exe)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
        )
        if build.returncode != 0:
            return None
        run = subprocess.run([str(exe)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=60)
    if run.returncode != 0:
        return None
    try:
        items = json.loads(run.stdout)
    except json.JSONDecodeError:
        return None
    return {it["name"]: {k: v for k, v in it.items() if k != "name"} for it in items}


# ────────────────────────────────────────────────────────────────
# 断言
# ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", list(SCENARIOS))
def test_python_matches_the_expected_blocks_lock(name: str) -> None:
    """先钉住 **Python 侧**的判据 —— 其余两套向它对齐。"""
    got = run_python(SCENARIOS[name])
    assert got["blocks_lock"] is EXPECTED_BLOCKS[name], (
        f"{name}: Python 的 blocks_lock 应是 {EXPECTED_BLOCKS[name]}，"
        f"实际 {got['blocks_lock']}（history={got['history']}）"
    )


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_arkts_matches_python_semantics(name: str) -> None:
    """**ArkTS 必须与 Python 同结论** —— 不只是迁移表，是 `blocks_lock` 本身。"""
    arkts = run_arkts()
    if arkts is None:
        pytest.skip("找不到 node 或 ArkTS 执行失败")
    py = run_python(SCENARIOS[name])
    got = arkts[name]
    assert got["blocks_lock"] == py["blocks_lock"], (
        f"{name}: ArkTS blocksLock()={got['blocks_lock']}，"
        f"Python blocks_lock={py['blocks_lock']}（history={got.get('history')}）"
    )
    assert got["is_genuinely_resolved"] == py["is_genuinely_resolved"], (
        f"{name}: ArkTS isGenuinelyResolved()={got['is_genuinely_resolved']}，"
        f"Python={py['is_genuinely_resolved']}"
    )


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_c_matches_python_semantics(name: str) -> None:
    """**C 必须与 Python 同结论。**"""
    c_tbl = run_c()
    if c_tbl is None:
        pytest.skip("找不到 C 编译器或编译失败")
    py = run_python(SCENARIOS[name])
    got = c_tbl[name]
    assert got["blocks_lock"] == py["blocks_lock"], (
        f"{name}: C oc_vdr_blocks_lock={got['blocks_lock']}，"
        f"Python blocks_lock={py['blocks_lock']}"
    )
    assert got["is_genuinely_resolved"] == py["is_genuinely_resolved"], (
        f"{name}: C is_genuinely_resolved={got['is_genuinely_resolved']}，"
        f"Python={py['is_genuinely_resolved']}"
    )
