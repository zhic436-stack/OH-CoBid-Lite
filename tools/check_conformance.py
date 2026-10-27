#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**跨实现一致性**：同一条规则、同一份答案，Python 与 ArkTS 是否得到同一个结论。

## 为什么需要这个

项目主张「**同一份协议，多种独立实现**」。`Bid / Allocation` 有 `diff=0` 的逐位比对，
但**判定规则（validator）从来没被跨实现比过** —— 「两边都有代码」不等于「两边行为一致」。

2026-10-28 一比就发现 `numeric_exact` 已经**分叉**了：

    Python `numeric_exact("答案是 42")` → 抽出 42 → 通过
    ArkTS  旧版 `Number("答案是 42")`  → NaN     → 判 F4「数值不相等」

**同一条规则、两个实现、两个结论。** 已把 ArkTS 对齐到 Python 的三段抽取优先级。

## 它怎么工作

读 `ohos-app/conformance-vectors.json`，两边各跑一次：

- **Python**：`ohcobid.tasks.validators.run_validator(<rule>, answer, expected, {})`
- **ArkTS**：`ohos-app/conformance-run.mjs`（Node 原生类型剥离，直接执行真的 `.ets`）

逐条比 `verdict`（`ok` 或错误类型）。

## 判定

向量里每条都有 `expect`：

- `agree` —— 两边**必须**一致，不一致就退出 2（这是回归防线）；
- `unmapped` —— 另一边**没有对应规则**（`string_exact` / `json_keys`），只记录不判。

## 用法

    python tools/check_conformance.py
    python tools/check_conformance.py --json
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.protocol.cross_check import evaluate_answer  # noqa: E402
from ohcobid.tasks.validators import run_validator  # noqa: E402

# 终端输出不该带 markdown 标记（`**` 与反引号会被原样印出来）。
# 详见 tools/_console.py。
from _console import plain_print as print  # noqa: A001

VECTORS = ROOT / "ohos-app" / "conformance-vectors.json"
RUNNER = ROOT / "ohos-app" / "conformance-run.mjs"

#: 只在 Python 侧有对应实现的规则。其余（string_exact / json_keys）标记 unmapped。
MAPPED_RULES = {"numeric_exact"}

CANDIDATES = [
    Path(r"D:\DevEco Studio\tools\node\node.exe"),
    Path(r"C:\Program Files\Huawei\DevEco Studio\tools\node\node.exe"),
]


def _node() -> str | None:
    for c in CANDIDATES:
        if c.is_file():
            return str(c)
    return shutil.which("node")


def _arkts_results() -> dict[str, str] | None:
    node = _node()
    if node is None:
        print("[跳过] 找不到 node（DevEco 自带的或 PATH 里的都没有）")
        return None
    proc = subprocess.run(
        [node, "--experimental-strip-types", str(RUNNER)],
        cwd=ROOT, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
        env={**os.environ, "NODE_NO_WARNINGS": "1"},
    )
    if proc.returncode != 0:
        print("[失败] ArkTS 侧执行失败：")
        print((proc.stderr or proc.stdout or "")[-800:])
        return None
    try:
        rows = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        print(f"[失败] ArkTS 侧输出不是 JSON：{exc}")
        return None
    return {r["id"]: r["arkts"]["verdict"] for r in rows}


def _python_verdict(rule: str, answer: str, expected: str) -> str:
    """**必须比同一层。**

    ArkTS 的 `verifyAnswer(rule, answer)` 会先判空答（返回 `F2_empty`），
    再进规则 —— 它对应的不是裸的 `run_validator`，而是
    `evaluate_answer(answer, validator)`（那个函数同样先做空答/异常的前置检查）。

    第一版直接比 `run_validator`，于是空答被 Python 判成 F1（「未找到数字」）、
    ArkTS 判成 F2 —— **制造出两条假分歧**。
    """
    def _validator(a):
        return run_validator(rule, a, expected=expected, metadata={})

    outcome = evaluate_answer(answer, _validator)
    return "ok" if outcome.ok else (outcome.kind or "unknown")


def main(argv: list[str]) -> int:
    vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases = vectors["cases"]

    arkts = _arkts_results()
    if arkts is None:
        return 2

    rows: list[dict] = []
    mismatches: list[dict] = []
    for c in cases:
        cid = c["id"]
        py_verdict = (
            _python_verdict(c["rule"], c["answer"], str(c.get("expected", "")))
            if c["rule"] in MAPPED_RULES
            else None
        )
        a_verdict = arkts.get(cid)
        status = c.get("expect", "agree")
        agree = (py_verdict == a_verdict) if py_verdict is not None else None
        rows.append({
            "id": cid,
            "rule": c["rule"],
            "expect": status,
            "python": py_verdict,
            "arkts": a_verdict,
            "agree": agree,
        })
        if status == "agree" and agree is False:
            mismatches.append(rows[-1])

    if "--json" in argv:
        print(json.dumps({"rows": rows, "mismatches": mismatches},
                         ensure_ascii=False, indent=2))
        return 0 if not mismatches else 2

    print("=" * 82)
    print("跨实现一致性：Python 与 ArkTS 对同一条规则、同一份答案的结论")
    print("=" * 82)
    print(f"  {'用例':20} {'规则':16} {'Python':18} {'ArkTS':18} {'':4}")
    print("  " + "-" * 78)
    for r in rows:
        py = r["python"] if r["python"] is not None else "（无对应）"
        mark = "✓" if r["agree"] else ("·" if r["agree"] is None else "✗")
        print(f"  {r['id']:20} {r['rule']:16} {py:18} {str(r['arkts']):18} {mark}")

    mapped = [r for r in rows if r["python"] is not None]
    agree_n = sum(1 for r in mapped if r["agree"])
    print()
    print(f"  有对应规则的用例：{len(mapped)} 条，一致 {agree_n} 条")
    unmapped = [r for r in rows if r["python"] is None]
    if unmapped:
        rules = sorted({r["rule"] for r in unmapped})
        print(f"  未映射（另一边没有对应规则）：{len(unmapped)} 条 —— {', '.join(rules)}")
        print("    ⇒ 这几条**不构成一致性主张**，只记录。")

    if mismatches:
        print()
        print(f"  ✗ {len(mismatches)} 条不一致：")
        for m in mismatches:
            print(f"    · {m['id']}: Python={m['python']} / ArkTS={m['arkts']}")
        print("  ⇒ 同一条规则的两个实现给出了不同结论。要么对齐，要么在向量里标 unmapped。")
        return 2

    print()
    print("  ✓ 所有已映射规则的两个实现结论一致")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
