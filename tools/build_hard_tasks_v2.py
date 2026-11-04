# -*- coding: utf-8 -*-
"""把难题集从 10 题扩到 20 题：新增 `datasets/tasks_hard_v2.json`。

原则与 v1 一致：
- 每题至少 2~3 步推理，或需要在若干可行解里挑最优；
- 部分题带"看起来对"的陷阱（顺序、单位、性价比）；
- expected 全部由本脚本独立实现算出，再用仓库自带 validator 自检一遍，
  避免"题目与标准答案不匹配"。

输出：datasets/tasks_hard_v2.json（v1 的 10 题 + 新增 10 题，共 20 题）
"""
import json
import os
import sys
from math import gcd

# 仓库根 = 本文件所在目录的上一级。**不要写死绝对路径** —— 别人 clone 到别的盘就失效。
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from ohcobid.tasks import validators as V  # noqa: E402

OUT = os.path.join(ROOT, "datasets", "tasks_hard_v2.json")

base = json.load(open(os.path.join(ROOT, "datasets", "tasks_hard_v1.json"), encoding="utf-8"))
tasks = list(base["tasks"]) if isinstance(base, dict) else list(base)
new = []
J = '【答案格式】只输出一个 JSON 对象：'


# ---------------------------------------------------------------- 比例 + 取整（陷阱：先取整再相加）
a, b = 348, 762
r_n, r_d = 5, 8
part_a = a * r_n / (r_n + r_d)
part_b = b * r_n / (r_n + r_d)
ans = round(part_a) + round(part_b)
new.append(dict(
    task_id="hard_math_03", category="math",
    prompt=J + '{"answer": <整数>}，不要写计算过程。\n'
           f"仓库 A 有 {a} 箱、B 有 {b} 箱。对每一批，先按 {r_n}:{r_d} 取其中较小的一份，"
           "再分别四舍五入到整数箱。问：两份合计多少箱？",
    expected={"answer": ans}, validator="json_object_match",
    metadata={"steps": ["按比例取较小份", "分别四舍五入", "相加"],
              "trap": "把两批先相加再一次性取比例，结果会差整数箱",
              "raw": {"part_a": part_a, "part_b": part_b}},
))

# ---------------------------------------------------------------- 复合折扣 + 税（陷阱：折扣叠加当成加法）
price = 2680.00
p1 = price * 0.88
p2 = p1 * 0.93
final = round(p2 * 1.05, 2)
new.append(dict(
    task_id="hard_math_04", category="math",
    prompt=J + '{"answer": <数字，四舍五入到分>}，不要写计算过程。\n'
        f"设备标价 {price:.2f} 元。先打 12% 折扣，再在折后价上打 7% 折扣，最后加 5% 税。"
        "问：最终价格是多少元？",
    expected={"answer": final}, validator="json_object_match",
    metadata={"steps": ["两次折扣连乘", "税加在折后价上"],
              "trap": "把两次折扣并成 19% 会得到错误答案",
              "raw": {"after_first": p1, "after_second": p2}},
))

# ---------------------------------------------------------------- 三元一次方程组
import numpy as np
A = np.array([[3, -1, 2], [1, 4, -2], [2, 3, 1]], dtype=float)
bvec = np.array([9, 1, 14], dtype=float)
sol = np.linalg.solve(A, bvec)
new.append(dict(
    task_id="hard_lin_03", category="linear",
    prompt=J + '{"x": <数字>, "y": <数字>, "z": <数字>}，不要写过程。\n'
        "求解方程组：\n3x - y + 2z = 9\nx + 4y - 2z = 1\n2x + 3y + z = 14",
    expected={"x": float(sol[0]), "y": float(sol[1]), "z": float(sol[2])},
    validator="linear_system",
    metadata={"steps": ["列方程", "消元或求逆", "验算"], "raw": {"solution": sol.tolist()},
              "variables": ["x", "y", "z"],
              "equations": [
                  {"label": "eq1", "coefficients": {"x": 3, "y": -1, "z": 2}, "rhs": 9},
                  {"label": "eq2", "coefficients": {"x": 1, "y": 4, "z": -2}, "rhs": 1},
                  {"label": "eq3", "coefficients": {"x": 2, "y": 3, "z": 1}, "rhs": 14},
              ]},
))

# ---------------------------------------------------------------- 二元一次方程组（整数解）
A2 = np.array([[4, 3], [2, -5]], dtype=float)
b2 = np.array([23, -9], dtype=float)
s2 = np.linalg.solve(A2, b2)
new.append(dict(
    task_id="hard_lin_04", category="linear",
    prompt=J + '{"x": <数字>, "y": <数字>}，不要写过程。\n'
        "求解方程组：\n4x + 3y = 23\n2x - 5y = -9",
    expected={"x": float(s2[0]), "y": float(s2[1])},
    validator="linear_system",
    metadata={"steps": ["消元", "回代"], "raw": {"solution": s2.tolist()},
              "variables": ["x", "y"],
              "equations": [
                  {"label": "eq1", "coefficients": {"x": 4, "y": 3}, "rhs": 23},
                  {"label": "eq2", "coefficients": {"x": 2, "y": -5}, "rhs": -9},
              ]},
))

# ---------------------------------------------------------------- 背包最优（陷阱：单件性价比最高的组合不一定最优）
items = [
    {"name": "A", "cost": 12, "value": 40},
    {"name": "B", "cost": 7, "value": 25},
    {"name": "C", "cost": 5, "value": 16},
    {"name": "D", "cost": 9, "value": 33},
]
cap = 20
best = (0, [])
for mask in range(1 << len(items)):
    c = sum(items[i]["cost"] for i in range(len(items)) if mask >> i & 1)
    v = sum(items[i]["value"] for i in range(len(items)) if mask >> i & 1)
    if c <= cap and v > best[0]:
        best = (v, [items[i]["name"] for i in range(len(items)) if mask >> i & 1])
new.append(dict(
    task_id="hard_knap_03", category="knapsack",
    prompt=J + '{"value": <整数>, "items": [<选中的物品名>]}，不要写过程。\n'
        "有一个容量 20 的背包，物品如下（名称/占用/价值）："
        "A 12/40、B 7/25、C 5/16、D 9/33。请输出能装下的最优物品**名称列表**（JSON 数组）。",
    expected=best[0],
    validator="knapsack_selection",
    metadata={"steps": ["枚举可行组合", "取最大价值"], "raw": {"best": best},
              "capacity": cap,
              "items": [{"name": x["name"], "size": x["cost"], "value": x["value"]} for x in items]},
))

# ---------------------------------------------------------------- 背包（预算分配，含必须项）
items2 = [
    {"name": "P", "cost": 6, "value": 20},
    {"name": "Q", "cost": 8, "value": 26},
    {"name": "R", "cost": 4, "value": 11},
    {"name": "S", "cost": 10, "value": 34},
]
cap2 = 18
best2 = (0, [])
for mask in range(1 << len(items2)):
    c = sum(items2[i]["cost"] for i in range(len(items2)) if mask >> i & 1)
    v = sum(items2[i]["value"] for i in range(len(items2)) if mask >> i & 1)
    if c <= cap2 and v > best2[0]:
        best2 = (v, [items2[i]["name"] for i in range(len(items2)) if mask >> i & 1])
new.append(dict(
    task_id="hard_knap_04", category="knapsack",
    prompt=J + '{"value": <整数>, "items": [<选中的物品名>]}，不要写过程。\n'
        "预算 18。项目如下（名称/花费/收益）：P 6/20、Q 8/26、R 4/11、S 10/34。"
        "请输出收益最优的项目**名称列表**（JSON 数组）。",
    expected=best2[0],
    validator="knapsack_selection",
    metadata={"steps": ["枚举", "取最大收益"], "raw": {"best": best2},
              "capacity": cap2,
              "items": [{"name": x["name"], "size": x["cost"], "value": x["value"]} for x in items2]},
))

# ---------------------------------------------------------------- 结构化抽取
doc = "订单号 ORD-2026-0917，客户赵敏，购买 3 件 A 型（单价 128.5 元）与 2 件 B 型（单价 76.0 元），运费 12 元，已付定金 100 元。"
total = 3 * 128.5 + 2 * 76.0 + 12
due = round(total - 100, 2)
new.append(dict(
    task_id="hard_json_03", category="extraction",
    prompt=J + '{"order_id": <字符串>, "customer": <字符串>, "amount_due": <数字>}，不要写过程。\n' + doc,
    expected={"order_id": "ORD-2026-0917", "customer": "赵敏", "amount_due": due},
    validator="json_object_match",
    metadata={"steps": ["抽订单号", "抽客户名", "算应付 = 合计 - 定金"],
              "trap": "把运费漏掉，或忘记减定金", "raw": {"total": total}},
))

# ---------------------------------------------------------------- 时间/单位换算
start_h, start_m = 9, 40
duration_min = 155
end_total = start_h * 60 + start_m + duration_min
end_h, end_m = divmod(end_total, 60)
new.append(dict(
    task_id="hard_json_04", category="extraction",
    prompt=J + '{"end_time": "<HH:MM>", "elapsed_minutes": <整数>}，不要写过程。\n'
        f"会议从 {start_h:02d}:{start_m:02d} 开始，持续 {duration_min} 分钟。问：结束时刻与已过分钟数。",
    expected={"end_time": f"{end_h:02d}:{end_m:02d}", "elapsed_minutes": duration_min},
    validator="json_object_match",
    metadata={"steps": ["换算成分钟", "相加", "再换回时分"], "raw": {"end_total": end_total}},
))

# ---------------------------------------------------------------- 集合运算
group_a = {"张伟", "李娜", "王强", "刘敏", "陈静"}
group_b = {"李娜", "陈静", "赵磊", "周涛"}
both = group_a & group_b
only_a = group_a - group_b
new.append(dict(
    task_id="hard_set_03", category="set",
    prompt="A 组成员：" + "、".join(sorted(group_a)) + "。\n"
        "B 组成员：" + "、".join(sorted(group_b)) + "。\n"
        "请输出一个 JSON 数组：两组成员**都有**的人名（按字典序），不要写过程。",
    expected=sorted(both),
    validator="set_match",
    metadata={"steps": ["求交集"], "raw": {"both": sorted(both), "only_a": sorted(only_a)}},
))

# ---------------------------------------------------------------- 排期冲突
slots = [
    {"name": "设计评审", "start": 9 * 60 + 30, "end": 10 * 60 + 30},
    {"name": "开发同步", "start": 10 * 60 + 15, "end": 11 * 60},
    {"name": "客户电话", "start": 11 * 60 + 30, "end": 12 * 60},
]
conflicts = []
for i in range(len(slots)):
    for j in range(i + 1, len(slots)):
        if slots[i]["start"] < slots[j]["end"] and slots[j]["start"] < slots[i]["end"]:
            conflicts.append(sorted([slots[i]["name"], slots[j]["name"]]))
new.append(dict(
    task_id="hard_set_04", category="set",
    prompt=J + '{"conflicts": [[冲突的两个会议名]]}，不要写过程。\n'
        "日程：设计评审 09:30-10:30、开发同步 10:15-11:00、客户电话 11:30-12:00。"
        "找出所有时间重叠的会议对。",
    expected={"conflicts": [sorted(c) for c in conflicts]},
    validator="json_object_match",
    metadata={"steps": ["时间交叉判定", "枚举两两组合"], "raw": {"conflicts": conflicts}},
))

tasks.extend(new)
out = {"version": 2, "generated_by": "tools/build_hard_tasks_v2.py",
       "note": "在 tasks_hard_v1.json 的 10 题基础上新增 10 题，共 20 题", "tasks": tasks}
json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

# ---------------- 自检：每道新题用仓库自带 validator 判一遍
print("新增题目自检（用仓库 validator 判定自己构造的正确答案）:")
ok = 0
for t in new:
    fn = getattr(V, t["validator"], None)
    if fn is None:
        print(f"  ? {t['task_id']}: 校验器 {t['validator']} 未找到")
        continue
    meta = t.get("metadata") or {}
    # 每个校验器需要"正确答案"的实际形态不同：
    if t["validator"] == "knapsack_selection":
        answer = sorted(meta["raw"]["best"][1])      # 物品名列表
    elif t["validator"] == "set_match":
        answer = t["expected"]                        # 已经是列表
    else:
        answer = t["expected"]                        # JSON 对象/数字
    outcome = fn(answer, t["expected"], meta)
    mark = "✓" if outcome.ok else "✗"
    if outcome.ok:
        ok += 1
    print(f"  {mark} {t['task_id']:16} {t['validator']:22} {outcome.reason or ''}")
print(f"\n总题数: {len(tasks)} | 新增: {len(new)} | 自检通过: {ok}/{len(new)}")
print("输出:", OUT)
