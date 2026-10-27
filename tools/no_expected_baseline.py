#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""**不读标准答案的校验器**能发现多少错 —— 并给出 `Single + Validator + Gate` 基线。

## 这个工具回答什么

评审 P1：

> 接入不读取标准答案的在线校验器，增加 `Single＋Validator＋Gate` 基线。

主实验里的「错答进入执行 0/20」是**结构性**的（checker 与评分器共用 `run_validator`，
而它读 `expected`）。所以那个 0 **不说明检出能力**。

本工具拿一个**签名里没有 `expected`** 的校验器（`tasks/no_expected.py`），在一批
受控答案上量出它**真的能发现什么**、**必然漏什么**。

## 方法

对每道背包题，构造 5 类答案（`expected` **只用于给答案打真值标签**，
**绝不传给校验器**）：

| 类别 | 真值 | 说明 |
|---|---|---|
| `optimal` | 正确 | DP 求出的最优解 |
| `suboptimal_feasible` | **错误** | 可行但价值更低 —— **校验器判不了这一类** |
| `over_capacity` | 错误 | 超出预算 |
| `duplicate` | 错误 | 同一功能选两次 |
| `unknown_item` | 错误 | 选了清单里没有的功能 |

然后比三条臂：

    Single                 直接执行，不看校验
    Single + Gate(不读答案)  校验器说不站得住就拦下
    Gate(读答案)            主实验那套（读 expected，能判最优）

最后一行是关键：**读答案的门能到 0，不读答案的门到不了** —— 那个差额就是
「结构性保证」与「检出能力」的区别。

## 输出

一张按类别分的表 + 三条臂的「错答进入执行」统计 + 明确的边界说明。

## 用法

    python tools/no_expected_baseline.py
    python tools/no_expected_baseline.py --json     # 供其它脚本消费
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.tasks.no_expected import knapsack_feasibility  # noqa: E402
from ohcobid.tasks.validators import run_validator  # noqa: E402

# 终端输出不该带 markdown 标记（`**` 与反引号会被原样印出来）。
# 详见 tools/_console.py。
from _console import plain_print as print  # noqa: A001


# ---------------------------------------------------------------- 任务与真值
def load_knapsack_tasks() -> list[dict]:
    fp = ROOT / "datasets" / "tasks_ohos_devices.json"
    data = json.loads(fp.read_text(encoding="utf-8"))
    tasks = data["tasks"] if isinstance(data, dict) else data
    return [t for t in tasks if t.get("validator") == "knapsack_selection"]


def best_value(metadata: dict) -> int:
    """穷举求最优价值 —— **只用来给答案打标签，不参与校验**。"""
    items = metadata["items"]
    cap = int(metadata["capacity"])
    best = 0
    for r in range(len(items) + 1):
        for combo in itertools.combinations(items, r):
            size = sum(int(i["size"]) for i in combo)
            if size <= cap:
                best = max(best, sum(int(i["value"]) for i in combo))
    return best


def optimal_selection(metadata: dict) -> list[str]:
    items = metadata["items"]
    cap = int(metadata["capacity"])
    best, best_combo = -1, []
    for r in range(len(items) + 1):
        for combo in itertools.combinations(items, r):
            size = sum(int(i["size"]) for i in combo)
            if size <= cap:
                v = sum(int(i["value"]) for i in combo)
                if v > best:
                    best, best_combo = v, [i["name"] for i in combo]
    return best_combo


# ---------------------------------------------------------------- 五类答案
def build_answers(task: dict) -> list[tuple[str, list[str], bool]]:
    """返回 ``[(类别, 选择, 真值是否最优)]``。真值只用于打分。"""
    md = task["metadata"]
    items = md["items"]
    cap = int(md["capacity"])
    opt = optimal_selection(md)
    opt_set = set(opt)
    out: list[tuple[str, list[str], bool]] = [("optimal", opt, True)]

    # ① 可行但非最优：去掉最优解里最有价值的一项（若仍非空）
    sub = list(opt)
    if len(sub) > 1:
        richest = max(
            [i for i in items if i["name"] in opt_set], key=lambda i: int(i["value"])
        )
        sub = [n for n in sub if n != richest["name"]]
    else:
        sub = []          # 空选择也是可行的，且价值 0 —— 同样非最优
    if best_value(md) > 0:
        out.append(("suboptimal_feasible", sub, False))

    # ② 超预算：按占用从小到大加，直到超
    acc: list[str] = []
    size = 0
    for it in sorted(items, key=lambda i: int(i["size"])):
        acc.append(it["name"])
        size += int(it["size"])
        if size > cap:
            break
    if size > cap:
        out.append(("over_capacity", acc, False))

    # ③ 重复：最优解 + 重复第一项
    if opt:
        out.append(("duplicate", opt + [opt[0]], False))

    # ④ 未知功能
    out.append(("unknown_item", opt + ["不存在的功能"], False))
    return out


# ---------------------------------------------------------------- 三条臂
def evaluate() -> dict:
    tasks = load_knapsack_tasks()
    rows: list[dict] = []

    for task in tasks:
        md = task["metadata"]
        truth_best = best_value(md)
        for kind, selection, is_optimal in build_answers(task):
            payload = json.dumps(selection, ensure_ascii=False)

            # 臂 1：Single —— 直接执行
            single_ok = is_optimal

            # 臂 2：Single + Gate（**不读标准答案**）
            verdict = knapsack_feasibility(payload, md)
            gate_no_expected_blocks = not verdict.ok

            # 臂 3：Gate（读 expected，主实验那套）
            expected_verdict = run_validator(
                task["validator"], payload, expected=truth_best, metadata=md
            )
            gate_with_expected_blocks = not expected_verdict.ok

            rows.append({
                "task_id": task["task_id"],
                "kind": kind,
                "is_optimal": is_optimal,
                "single_error_enters": not single_ok,
                "no_expected_catches": gate_no_expected_blocks,
                "no_expected_reason": verdict.reason or "",
                "with_expected_catches": gate_with_expected_blocks,
            })
    return {"rows": rows, "tasks": len(tasks)}


def summarise(rows: list[dict]) -> dict:
    kinds = ["optimal", "suboptimal_feasible", "over_capacity", "duplicate", "unknown_item"]
    per_kind = {}
    for k in kinds:
        sub = [r for r in rows if r["kind"] == k]
        if not sub:
            continue
        wrong = [r for r in sub if not r["is_optimal"]]
        per_kind[k] = {
            "n": len(sub),
            "wrong_n": len(wrong),
            "no_expected_caught": sum(1 for r in sub if r["no_expected_catches"]),
            "with_expected_caught": sum(1 for r in sub if r["with_expected_catches"]),
        }

    def arm(fn) -> int:
        return sum(1 for r in rows if fn(r))

    return {
        "per_kind": per_kind,
        "total": len(rows),
        "single_error_enters": arm(lambda r: r["single_error_enters"]),
        "no_expected_error_enters": arm(
            lambda r: (not r["is_optimal"]) and (not r["no_expected_catches"])
        ),
        "with_expected_error_enters": arm(
            lambda r: (not r["is_optimal"]) and (not r["with_expected_catches"])
        ),
    }


def main(argv: list[str]) -> int:
    result = evaluate()
    rows = result["rows"]
    s = summarise(rows)

    if "--json" in argv:
        print(json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=2))
        return 0

    print("=" * 78)
    print("不读标准答案的校验器：能发现什么，必然漏什么")
    print("=" * 78)
    print(f"  题材  {result['tasks']} 道背包题 × 每道最多 5 类答案 = {s['total']} 条")
    print(f"  关键约束：校验器签名是 `knapsack_feasibility(answer, metadata)` —— **没有 expected 参数**")
    print()

    print(f"  {'类别':24} {'n':>3} {'其中错':>7} {'不读答案·抓到':>13} {'读答案·抓到':>12}")
    print("  " + "-" * 66)
    for k, v in s["per_kind"].items():
        print(f"  {k:24} {v['n']:3} {v['wrong_n']:7} "
              f"{v['no_expected_caught']:>13} {v['with_expected_caught']:>12}")

    print()
    print(f"  {'臂':32} {'错答进入执行':>12}")
    print("  " + "-" * 50)
    print(f"  {'Single（无门）':32} {s['single_error_enters']:>12}")
    print(f"  {'Single + Gate（不读标准答案）':32} {s['no_expected_error_enters']:>12}")
    print(f"  {'Gate（读 expected，主实验那套）':32} {s['with_expected_error_enters']:>12}")

    print()
    print("  " + "-" * 74)
    print("  **怎么读这张表**")
    print("  · 不读答案的门**抓得到**：超预算 / 重复 / 未知功能 / 结构不对 —— 这些都是")
    print("    「答案自己站不住」，不需要知道正确答案。")
    print("  · 不读答案的门**必然漏**：`suboptimal_feasible`（可行但非最优）。")
    print("    判「最优」必须拿到最优解本身 —— 那是这类校验的固有上限，不是实现缺陷。")
    print("  · **主实验的 0 是结构性的**（checker 与评分器共用 run_validator），")
    print("    它衡量的是「门控不静默放行」，**不是**「没有标准答案时也能发现错误」。")
    print("  · 这两件事在本表里第一次被分开量了出来。")

    # 断言式自检：如果「不读答案」比「读答案」还强，说明代码有问题
    if s["no_expected_error_enters"] < s["with_expected_error_enters"]:
        print()
        print("  ✗ [失败] 不读答案的门竟然比读答案的门更严 —— 逻辑有问题")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
