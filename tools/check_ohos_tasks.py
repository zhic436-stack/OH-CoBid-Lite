# -*- coding: utf-8 -*-
"""鸿蒙多设备任务集的结构自检。

## 这个脚本做什么

对 `datasets/tasks_ohos_devices.json` 逐题检查：

1. **字段完整性** —— 每个类别需要的 `metadata` 字段齐不齐；
2. **用 `self_prove` 验正确解** —— 把 `expected` 当成答案喂进去，
   **能自证的类别必须放行**（放行不了说明题或 `expected` 错了）；
3. **验一个受控错误解** —— 改一个值，**能自证的类别必须拒绝**
   （拒绝不了说明这题没有约束力）；
4. **统计哪些类别判不了** —— 如实报 `unprovable`，不假装。

## 为什么需要它

这套题是**新写的、没跑过模型**（没有 API key）。
所以在没有实验数据之前，能做的只有「**结构自证**」：
题目的约束是否足以判定对错。

**这不等于「实验跑过了」。** 脚本最后一行会明确说这一点。

## 用法

    python tools/check_ohos_tasks.py            # 摘要
    python tools/check_ohos_tasks.py --verbose  # 逐题
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.validation.self_proving import self_prove  # noqa: E402

DATASET = ROOT / "datasets" / "tasks_ohos_devices.json"

#: 每个类别必需的 metadata 键（对着 self_prove 的实现写）
REQUIRED = {
    "constraint": ["variables", "equations"],
    "linear": ["variables", "equations"],
    "resource": ["capacity", "items"],
    "knapsack": ["capacity", "items"],
    "conflict": ["rules"],
    "math": ["operands", "operator"],          # ⚠️ 多步题满足不了，会被标 unprovable
    "extraction": ["source_text"],
}


def _answer_text(task: dict) -> str:
    """把 expected 变成「正确答案的文本形态」。"""
    return json.dumps(task["expected"], ensure_ascii=False)


def _wrong_answer_text(task: dict) -> str:
    """构造一个受控错误：改掉 expected 里的第一个值。"""
    exp = task["expected"]
    if isinstance(exp, dict):
        bad = dict(exp)
        k = next(iter(bad))
        v = bad[k]
        if isinstance(v, bool):
            bad[k] = not v
        elif isinstance(v, (int, float)):
            bad[k] = v + 7
        else:
            bad[k] = str(v) + "X"
        return json.dumps(bad, ensure_ascii=False)
    if isinstance(exp, list):
        bad = list(exp)
        if bad:
            bad[0] = bad[0] + 1 if isinstance(bad[0], int) else "X"
        return json.dumps(bad, ensure_ascii=False)
    if isinstance(exp, (int, float)):
        return json.dumps({"best_value": exp + 7}, ensure_ascii=False)
    return json.dumps(exp, ensure_ascii=False)


def main(argv: list[str]) -> int:
    verbose = "--verbose" in argv
    if not DATASET.is_file():
        print(f"[失败] 找不到 {DATASET}")
        return 1

    data = json.loads(DATASET.read_text(encoding="utf-8"))
    tasks = data.get("tasks") or []
    if not tasks:
        print("[失败] 任务集是空的")
        return 1

    print("=" * 74)
    print(f"鸿蒙多设备任务集 · 结构自检（{len(tasks)} 题）")
    print("=" * 74)

    problems: list[str] = []
    provable = unprovable = 0
    good_pass = good_reject = 0

    for t in tasks:
        tid = t.get("task_id", "?")
        cat = t.get("category", "?")
        md = t.get("metadata") or {}

        # ① 字段完整性
        need = REQUIRED.get(cat, [])
        missing = [k for k in need if k not in md]
        # math 的多步题有意缺 operands/operator —— 那会判 unprovable，不算问题
        if missing and not (cat == "math" and "_unprovable_reason" in md):
            problems.append(f"{tid}: 缺 metadata 字段 {missing}")
            if verbose:
                print(f"  ! {tid:16} 缺字段 {missing}")
            continue

        # ② 正确答案必须放行（能自证的类别）
        ok_right, kind_right, why_right = self_prove(t, _answer_text(t))
        if kind_right == "unprovable":
            unprovable += 1
            if verbose:
                print(f"  ~ {tid:16} unprovable（{why_right[:50]}）")
            continue

        provable += 1
        if ok_right:
            good_pass += 1
        else:
            problems.append(f"{tid}: 正确答案被自证校验器拒了 — {why_right}")
            if verbose:
                print(f"  ✗ {tid:16} 正确解被拒: {why_right[:60]}")

        # ③ 错误答案必须被拒
        ok_wrong, kind_wrong, why_wrong = self_prove(t, _wrong_answer_text(t))
        if kind_wrong == "unprovable":
            continue
        if ok_wrong:
            problems.append(f"{tid}: 受控错误解被放行 — {why_wrong}")
            if verbose:
                print(f"  ✗ {tid:16} 错误解被放行: {why_wrong[:60]}")
        else:
            good_reject += 1

    print(f"\n  题数           {len(tasks)}")
    print(f"  能自证         {provable}")
    print(f"  判不了         {unprovable}（如实报，不算问题）")
    print(f"  正确解放行     {good_pass}/{provable}")
    print(f"  错误解被拒     {good_reject}/{provable}")
    print()

    if problems:
        print(f"  发现 {len(problems)} 个问题：")
        for p in problems:
            print(f"    ✗ {p}")
    else:
        print("  ✓ 结构自检全部通过")

    print()
    print("  ⚠️ **这只是结构自检。** 本任务集**没有跑过模型**（本环境没有 API key），")
    print("     所以没有任何新的实验数据。它能说明的是「题目本身有约束力」，")
    print("     不能说明「系统在这些题上的表现」。两者不是一回事。")
    return 0 if not problems else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
