"""任务生成器：6 类**可自动验证**的任务模板。

对应方案第十三节。模板从原计划的 12 类收敛为 6 类，但每类保留多个独立实例：

| 编号 | 模板 | 校验方式 | validator |
|---|---|---|---|
| T1 | 数学推理 | 数值精确匹配 | ``numeric_exact`` |
| T2 | 约束满足 | 代入线性约束逐条检查 | ``linear_system`` |
| T3 | 资源分配 | 容量合法性 + 最优性 | ``knapsack_selection`` |
| T4 | 结构化数据抽取 | 字段级比对 | ``json_object_match`` |
| T5 | 冲突检测 | 无序集合相等 | ``set_match`` |
| T6 | 简单任务规划 | 偏序（拓扑）检查 | ``topological_order`` |

所有生成器都接收同一个 ``random.Random`` 实例，因此**同一 seed 必得同一数据集**——
这是实验可复现的前提。生成结果里同时记录参考解，供测试与人工复核使用。
"""

from __future__ import annotations

import random

from .schemas import TaskSpec


# --------------------------------------------------------------------- T1 数学推理
def _math(rng: random.Random, index: int) -> TaskSpec:
    left = rng.randint(10, 99)
    right = rng.randint(10, 99)
    operator = rng.choice(["+", "-", "*"])
    answer = {"+": left + right, "-": left - right, "*": left * right}[operator]
    return TaskSpec(
        task_id=f"math_{index:03d}",
        category="math",
        prompt=f"计算 {left} {operator} {right} 的结果。只需输出数字。",
        expected=answer,
        validator="numeric_exact",
        metadata={"operands": [left, right], "operator": operator},
    )


# --------------------------------------------------------------------- T2 约束满足
def _constraint(rng: random.Random, index: int) -> TaskSpec:
    x = rng.randint(1, 9)
    y = rng.randint(1, 9)
    while y == x:  # 保证方程组有唯一整数解
        y = rng.randint(1, 9)
    sum_value = x + y
    diff_value = x - y
    equations = [
        {"label": f"x + y = {sum_value}", "coefficients": {"x": 1, "y": 1}, "rhs": sum_value},
        {"label": f"x - y = {diff_value}", "coefficients": {"x": 1, "y": -1}, "rhs": diff_value},
    ]
    prompt = (
        f"已知约束：x + y = {sum_value}，x - y = {diff_value}。"
        "求同时满足这两条约束的 x 与 y。"
        "输出一个 JSON 对象，包含键 x 和 y，值为整数。"
    )
    return TaskSpec(
        task_id=f"constraint_{index:03d}",
        category="constraint",
        prompt=prompt,
        expected={"x": x, "y": y},
        validator="linear_system",
        metadata={"variables": ["x", "y"], "equations": equations},
    )


# --------------------------------------------------------------------- T3 资源分配
def _best_knapsack(items: list[dict], capacity: int) -> tuple[int, list[str]]:
    """小规模 0/1 背包：暴力枚举求最优（物品数固定为 4，规模可控）。"""
    best_value, best_selection = 0, []
    for mask in range(1 << len(items)):
        selection = [items[i] for i in range(len(items)) if mask & (1 << i)]
        size = sum(item["size"] for item in selection)
        if size > capacity:
            continue
        value = sum(item["value"] for item in selection)
        if value > best_value:
            best_value = value
            best_selection = [item["name"] for item in selection]
    return best_value, best_selection


def _resource(rng: random.Random, index: int) -> TaskSpec:
    names = ["A", "B", "C", "D"]
    items = [
        {"name": name, "size": rng.randint(1, 5), "value": rng.randint(1, 10)}
        for name in names
    ]
    capacity = max(sum(item["size"] for item in items) // 2, 1)
    best_value, best_selection = _best_knapsack(items, capacity)
    item_text = "；".join(
        f"{item['name']}（占用 {item['size']}，价值 {item['value']}）" for item in items
    )
    prompt = (
        f"总容量为 {capacity}。可选物品：{item_text}。"
        "请选出一组物品，使得总价值最大且总占用不超过容量。"
        "输出一个 JSON 数组，元素为被选中物品的名称。"
    )
    return TaskSpec(
        task_id=f"resource_{index:03d}",
        category="resource",
        prompt=prompt,
        expected=best_value,
        validator="knapsack_selection",
        metadata={"capacity": capacity, "items": items, "best_selection": best_selection},
    )


# --------------------------------------------------------------------- T4 结构化抽取
def _extraction(rng: random.Random, index: int) -> TaskSpec:
    order_id = f"SO{rng.randint(10000, 99999)}"
    customer = rng.choice(["张伟", "李娜", "王强", "赵敏", "陈静"])
    amount = rng.randint(100, 9999)
    month = rng.randint(1, 12)
    day = rng.randint(1, 28)
    date = f"2026-{month:02d}-{day:02d}"
    source_text = f"订单号 {order_id}，客户 {customer}，金额 {amount} 元，下单日期 {date}。"
    expected = {
        "order_id": order_id,
        "customer": customer,
        "amount": amount,
        "date": date,
    }
    prompt = (
        "从下面的文本中抽取字段，输出一个 JSON 对象，"
        "包含键 order_id、customer、amount、date。文本：「" + source_text + "」"
    )
    return TaskSpec(
        task_id=f"extraction_{index:03d}",
        category="extraction",
        prompt=prompt,
        expected=expected,
        validator="json_object_match",
        metadata={"source_text": source_text},
    )


# --------------------------------------------------------------------- T5 冲突检测
_CONFLICT_PAIRS = [
    ("电池电量低于 20% 时进入省电模式", "电池电量低于 20% 时保持性能模式"),
    ("连接 Wi-Fi 时允许后台同步", "连接 Wi-Fi 时禁止后台同步"),
    ("收到高优先级通知时响铃提醒", "收到高优先级通知时静音不提醒"),
]


def _conflict(rng: random.Random, index: int) -> TaskSpec:
    pair_index = rng.randrange(len(_CONFLICT_PAIRS))
    conflict_pair = _CONFLICT_PAIRS[pair_index]
    distractors = [
        pair[0] for position, pair in enumerate(_CONFLICT_PAIRS) if position != pair_index
    ]
    chosen_distractors = rng.sample(distractors, 2)

    rules = [conflict_pair[0], conflict_pair[1], chosen_distractors[0], chosen_distractors[1]]
    rng.shuffle(rules)

    conflict_ids = sorted(
        [rules.index(conflict_pair[0]) + 1, rules.index(conflict_pair[1]) + 1]
    )
    numbered = "；".join(f"{number}) {text}" for number, text in enumerate(rules, start=1))
    prompt = (
        "下面 4 条规则中，有两条互相冲突。请找出它们，"
        f"输出一个 JSON 数组，元素为规则编号。规则：{numbered}"
    )
    return TaskSpec(
        task_id=f"conflict_{index:03d}",
        category="conflict",
        prompt=prompt,
        expected=conflict_ids,
        validator="set_match",
        metadata={"rules": rules},
    )


# --------------------------------------------------------------------- T6 任务规划
def _planning(rng: random.Random, index: int) -> TaskSpec:
    tasks = ["T1", "T2", "T3", "T4", "T5"]
    rng.shuffle(tasks)  # 先造一个合法顺序，再由它派生依赖关系

    dependencies: list[list[str]] = []
    for i in range(len(tasks)):
        for j in range(i + 1, len(tasks)):
            if rng.random() < 0.35:
                dependencies.append([tasks[i], tasks[j]])
    if not dependencies:  # 至少留一条依赖，否则"顺序"没有约束意义
        dependencies.append([tasks[0], tasks[1]])

    dependency_text = "；".join(f"{before} 必须在 {after} 之前" for before, after in dependencies)
    prompt = (
        f"有 5 个任务：{'、'.join(tasks)}。依赖关系：{dependency_text}。"
        "请给出一个满足全部依赖的执行顺序，输出 JSON 数组，元素为任务名。"
    )
    return TaskSpec(
        task_id=f"planning_{index:03d}",
        category="planning",
        prompt=prompt,
        expected=list(tasks),
        validator="topological_order",
        metadata={"tasks": list(tasks), "dependencies": dependencies},
    )


GENERATORS = {
    "math": _math,
    "constraint": _constraint,
    "resource": _resource,
    "extraction": _extraction,
    "conflict": _conflict,
    "planning": _planning,
}

CATEGORIES = tuple(GENERATORS)
