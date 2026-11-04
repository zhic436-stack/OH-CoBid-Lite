# -*- coding: utf-8 -*-
"""生成 `datasets/tasks_hard_v1.json`：10 道需要多步推理的题。

设计原则（针对「题集太简单」这条批评）：
- 每道题都不是单步算术，至少要串联 2~3 步推理，或者需要在若干可行解里挑最优；
- 部分题故意带"看起来对"的陷阱（单位不一致、先除后乘、性价比高但挤掉更优组合）；
- expected 全部由本脚本用独立实现算出来，再用仓库自带 validator 自检一遍，
  避免"题目与标准答案不匹配"这种自己给自己挖的坑。

校验器（来自 src/ohcobid/tasks/validators.py 的注册表）：
  numeric_exact / json_object_match / linear_system / knapsack_selection / set_match
"""
import json
import os
import sys

# 仓库根 = 本文件所在目录的上一级。**不要写死绝对路径** —— 别人 clone 到别的盘就失效。
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "datasets", "tasks_hard_v1.json")
sys.path.insert(0, os.path.join(ROOT, "src"))

from ohcobid.tasks import validators as V  # noqa: E402

tasks = []

# ---------------------------------------------------------------- 1
# 三步：总量 → 按比例分 → 取整规则（先乘后四舍五入，不是先四舍五入再乘）
total_a, total_b = 437, 913
ratio_num, ratio_den = 3, 7            # A:B = 3:7
share_a = total_a * ratio_num / (ratio_num + ratio_den)
share_b = total_b * ratio_num / (ratio_num + ratio_den)
# 规则：分别四舍五入到整数后相加
ans1 = round(share_a) + round(share_b)
tasks.append({
    "task_id": "hard_math_01",
    "category": "math",
    "prompt": (
        f"【答案格式】只输出一个 JSON 对象：{{\"answer\": <整数>}}，不要写计算过程。\n"
        f"某仓库有两批货物，A 批 {total_a} 件、B 批 {total_b} 件。"
        f"对每一批，先按 {ratio_num}:{ratio_den} 的比例算出其中的「合格候选」数量（合格候选 = 该批件数 × {ratio_num}/({ratio_num}+{ratio_den})），"
        "再把两批的合格候选数各自四舍五入到整数后相加。"
        "问：两批合格候选数合计是多少？**只输出最终那个整数本身，不要写任何计算过程或中间数字**。"
    ),
    "expected": {"answer": ans1},
    "validator": "json_object_match",
    "metadata": {
        "steps": ["按比例分配", "分别四舍五入", "相加"],
        "trap": "若先相加再四舍五入，结果会差 1",
        "raw": {"share_a": share_a, "share_b": share_b},
    },
})

# ---------------------------------------------------------------- 2
# 两次折扣 + 税 + 分位四舍五入
price = 1288.00
d1, d2 = 0.15, 0.10          # 先打 85 折再打 9 折（顺序无关但很多人会算成 25% off）
tax = 0.06
final = price * (1 - d1) * (1 - d2) * (1 + tax)
ans2 = round(final + 1e-9, 2)
tasks.append({
    "task_id": "hard_math_02",
    "category": "math",
    "prompt": (
        f"一件商品标价 {price:.2f} 元。先打 {int(d1*100)}% off，再在折后价上打 {int(d2*100)}% off，"
        f"最后在第二次折后价上加 {int(tax*100)}% 的税。"
        "问：最终价格是多少元？**只输出一个 JSON 对象：{\"answer\": <数字，四舍五入到分>}，不要写计算过程**。"
    ),
    "expected": {"answer": ans2},
    "validator": "json_object_match",
    "metadata": {
        "steps": ["两次折扣是连乘不是相加", "税在折后价上加"],
        "trap": "把两次折扣合并成 25% off 会得到错误答案",
        "raw": {"before_tax": price * (1 - d1) * (1 - d2)},
    },
})

# ---------------------------------------------------------------- 3
# 三元一次方程组（唯一解）
# x + 2y + 3z = 26
# 2x - y + z   = 8
# 3x + y - 2z  = 5
eq3 = [[1, 2, 3], [2, -1, 1], [3, 1, -2]]
rhs3 = [26, 8, 5]


def solve3(A, b):
    import numpy as np
    return np.linalg.solve(np.array(A, dtype=float), np.array(b, dtype=float))


sol3 = solve3(eq3, rhs3)
ans3 = {"x": float(sol3[0]), "y": float(sol3[1]), "z": float(sol3[2])}
tasks.append({
    "task_id": "hard_lin_01",
    "category": "constraint",
    "prompt": (
        "求解下面的三元一次方程组，并只输出一个 JSON 对象，键为 x/y/z：\n"
        "  x + 2y + 3z = 26\n"
        "  2x - y + z = 8\n"
        "  3x + y - 2z = 5"
    ),
    "expected": ans3,
    "validator": "linear_system",
    "metadata": {
        "variables": ["x", "y", "z"],
        "equations": [
            {"label": "eq1", "coefficients": {"x": 1, "y": 2, "z": 3}, "rhs": 26},
            {"label": "eq2", "coefficients": {"x": 2, "y": -1, "z": 1}, "rhs": 8},
            {"label": "eq3", "coefficients": {"x": 3, "y": 1, "z": -2}, "rhs": 5},
        ],
    },
})

# ---------------------------------------------------------------- 4
# 带单位换算的线性约束（陷阱：分钟/小时混用）
# 甲乙两人合作，甲每小时做 a 件，乙每小时做 b 件；
# 甲做 90 分钟 + 乙做 150 分钟 = 5 件；
# 甲做 3 小时  + 乙做 1 小时   = 6 件。
eq4 = [[1.5, 2.5], [3.0, 1.0]]
rhs4 = [5.0, 6.0]
sol4 = solve3(eq4, rhs4)
ans4 = {"a": float(sol4[0]), "b": float(sol4[1])}
tasks.append({
    "task_id": "hard_lin_02",
    "category": "constraint",
    "prompt": (
        "甲每小时完成 a 件，乙每小时完成 b 件（两人的效率是常数）。已知：\n"
        "  甲工作 90 分钟、乙工作 150 分钟，合计完成 5 件；\n"
        "  甲工作 3 小时、乙工作 1 小时，合计完成 6 件。\n"
        "求 a 与 b，只输出 JSON 对象，键为 a/b。"
    ),
    "expected": ans4,
    "validator": "linear_system",
    "metadata": {
        "variables": ["a", "b"],
        "equations": [
            {"label": "eq1", "coefficients": {"a": 1.5, "b": 2.5}, "rhs": 5.0},
            {"label": "eq2", "coefficients": {"a": 3.0, "b": 1.0}, "rhs": 6.0},
        ],
        "trap": "90 分钟必须换算成 1.5 小时，150 分钟是 2.5 小时",
    },
})

# ---------------------------------------------------------------- 5
# 背包：唯一最优，且有一个"性价比最高但会挤掉更优组合"的陷阱项
items5 = [
    {"name": "alpha", "value": 60, "size": 10},   # 性价比最高 6.0
    {"name": "beta", "value": 100, "size": 20},   # 5.0
    {"name": "gamma", "value": 120, "size": 30},  # 4.0
    {"name": "delta", "value": 80, "size": 20},   # 4.0
    {"name": "eps", "value": 55, "size": 10},     # 5.5
]
cap5 = 50
best5, bestset5 = 0, None
for mask in range(1 << len(items5)):
    w = sum(items5[i]["size"] for i in range(len(items5)) if mask >> i & 1)
    v = sum(items5[i]["value"] for i in range(len(items5)) if mask >> i & 1)
    if w <= cap5 and v > best5:
        best5 = v
        bestset5 = [items5[i]["name"] for i in range(len(items5)) if mask >> i & 1]
tasks.append({
    "task_id": "hard_knap_01",
    "category": "resource",
    "prompt": (
        f"预算上限 {cap5} 单位。五个项目各自（名称, 收益, 成本）："
        + "、".join(f"({i['name']}, {i['value']}, {i['size']})" for i in items5)
        + "。每个项目最多选一次，求总成本不超过预算时收益总和的最大值，"
        "并只输出达到该最大值的项目名 JSON 数组（顺序不限）。"
    ),
    "expected": best5,
    "validator": "knapsack_selection",
    "metadata": {"items": items5, "capacity": cap5, "note": "陷阱：性价比最高的 alpha 未必在最优解里"},
    "_answer_for_check": bestset5,
})

# ---------------------------------------------------------------- 6
items6 = [
    {"name": "w1", "value": 45, "size": 12},
    {"name": "w2", "value": 70, "size": 18},
    {"name": "w3", "value": 35, "size": 9},
    {"name": "w4", "value": 90, "size": 24},
    {"name": "w5", "value": 25, "size": 6},
    {"name": "w6", "value": 60, "size": 15},
    {"name": "w7", "value": 55, "size": 14},
]
cap6 = 45
best6, bestset6 = 0, None
for mask in range(1 << len(items6)):
    w = sum(items6[i]["size"] for i in range(len(items6)) if mask >> i & 1)
    v = sum(items6[i]["value"] for i in range(len(items6)) if mask >> i & 1)
    if w <= cap6 and v > best6:
        best6 = v
        bestset6 = [items6[i]["name"] for i in range(len(items6)) if mask >> i & 1]
tasks.append({
    "task_id": "hard_knap_02",
    "category": "resource",
    "prompt": (
        f"容量上限 {cap6}。七件物品（名称, 价值, 重量）："
        + "、".join(f"({i['name']}, {i['value']}, {i['size']})" for i in items6)
        + "。每件最多取一次，求不超容量时价值总和的最大值，并只输出取到的物品名 JSON 数组。"
    ),
    "expected": best6,
    "validator": "knapsack_selection",
    "metadata": {"items": items6, "capacity": cap6},
    "_answer_for_check": bestset6,
})

# ---------------------------------------------------------------- 7
# 结构化抽取（陷阱：单位是"万"，且有一个干扰数字）
doc7 = (
    "2026 年第三季度经营简报：华东区营收 3.2 亿元，同比增长 18%；"
    "华南区营收 1.85 亿元，同比下降 4%。全公司研发投入 9 千万元，占营收 8%。"
    "员工总数 4,120 人，其中研发 1,236 人。注意：去年同期华东区为 2.7 亿元。"
)
ans7 = {
    "east_revenue_yi": 3.2,
    "south_revenue_yi": 1.85,
    "rd_spend_yi": 0.9,
    "rd_headcount": 1236,
}
tasks.append({
    "task_id": "hard_json_01",
    "category": "extraction",
    "prompt": (
        "从下面的简报里抽取四个字段，只输出一个 JSON 对象，键为 "
        "east_revenue_yi / south_revenue_yi / rd_spend_yi / rd_headcount（金额单位统一为亿元）：\n\n"
        + doc7
    ),
    "expected": ans7,
    "validator": "json_object_match",
    "metadata": {"trap": "研发投入写成 9 千万 = 0.9 亿；去年同期 2.7 亿是干扰项"},
})

# ---------------------------------------------------------------- 8
doc8 = (
    "采购单：\n"
    "  服务器 A × 4 台，单价 12,800 元；\n"
    "  交换机 B × 2 台，单价 3,450 元；\n"
    "  存储 C × 1 套，单价 56,000 元。\n"
    "折扣：服务器与交换机合计满 50,000 元减 3,000 元；存储不参与折扣。"
)
servers = 4 * 12800
switches = 2 * 3450
storage = 1 * 56000
discountable = servers + switches
discount = 3000 if discountable >= 50000 else 0
ans8 = {
    "servers_total": servers,
    "switches_total": switches,
    "storage_total": storage,
    "discount_applied": discount,
    "grand_total": discountable - discount + storage,
}
tasks.append({
    "task_id": "hard_json_02",
    "category": "extraction",
    "prompt": (
        "根据下面的采购单计算并只输出 JSON 对象，键为 "
        "servers_total / switches_total / storage_total / discount_applied / grand_total（单位元，整数）：\n\n"
        + doc8
    ),
    "expected": ans8,
    "validator": "json_object_match",
    "metadata": {"trap": "折扣门槛只算服务器+交换机，存储不参与"},
})

# ---------------------------------------------------------------- 9
# 集合匹配：三条规则推出唯一"违规名单"
facts = [
    "所有 A 类都要求有人复核",
    "有人复核的只有甲、乙、丙、戊",
    "A 类条目为：甲、丙、丁、戊、己",
]
violators = sorted(set(["甲", "丙", "丁", "戊", "己"]) - set(["甲", "乙", "丙", "戊"]))
tasks.append({
    "task_id": "hard_set_01",
    "category": "conflict",
    "prompt": (
        "已知：\n  1) 所有 A 类条目都必须有人复核；\n"
        "  2) 实际上有人复核的条目只有：甲、乙、丙、戊；\n"
        "  3) A 类条目为：甲、丙、丁、戊、己。\n"
        "问：哪些 A 类条目「本应复核但实际没有人复核」？只输出这些条目名的 JSON 数组（顺序不限）。"
    ),
    "expected": violators,
    "validator": "set_match",
    "metadata": {"note": "需要先求集合差，再与 A 类求交集；乙不在 A 类里，不能算违规"},
})

# ---------------------------------------------------------------- 10
# 集合匹配：冲突检测（两个规则互斥时，指出必须被推翻的那一条）
facts10 = [
    "规则 R1：同一资源同一时刻只能被一个任务占用",
    "规则 R2：任务 3 与任务 5 都必须占用资源 G，且时间完全重叠",
    "规则 R3：任务 3 与任务 5 都必须执行",
]
tasks.append({
    "task_id": "hard_set_02",
    "category": "conflict",
    "prompt": (
        "有以下三条规则：\n"
        "  R1：同一资源在同一时刻只能被一个任务占用；\n"
        "  R2：任务 3 与任务 5 都必须占用资源 G，且两者时间完全重叠；\n"
        "  R3：任务 3 与任务 5 都必须执行。\n"
        "这三条不可能同时成立。问：若要保留 R1 与 R3，必须放弃或修改哪一条？"
        "只输出被放弃/修改的规则名 JSON 数组。"
    ),
    "expected": ["R2"],
    "validator": "set_match",
    "metadata": {"note": "R1+R3 与 R2 冲突，二者不可同时成立"},
})

# ---------------------------------------------------------------- 自检
def check(t):
    ans = t.get("_answer_for_check", t["expected"])
    res = V.run_validator(t["validator"], ans, t["expected"], t["metadata"])
    if hasattr(res, "ok"):
        return bool(res.ok), getattr(res, "reason", "")
    if isinstance(res, tuple):
        return bool(res[0]), (res[1] if len(res) > 1 else "")
    return bool(res), ""


print("== 自检：把 expected 喂给 validator ==")
bad = 0
for t in tasks:
    ok, reason = check(t)
    print("  %-14s %-20s %s %s" % (t["task_id"], t["validator"], "OK" if ok else "FAIL", "" if ok else reason))
    if not ok:
        bad += 1

if bad:
    print("\n有 %d 道题的自检失败，不写文件。" % bad)
    sys.exit(1)

payload = {"seed": 20261020, "count": len(tasks),
           "categories": sorted({t["category"] for t in tasks}), "tasks": tasks}
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)
print("\n写入:", OUT, os.path.getsize(OUT), "bytes,", len(tasks), "题")
