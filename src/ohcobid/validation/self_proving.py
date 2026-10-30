# -*- coding: utf-8 -*-
"""不依赖 `task.expected` 的在线校验器（评审 Gemini 第 7 条）。

## 为什么需要这个模块

现有 Cross-check 的做法是：拿着 `task.expected`（**标准答案**）去调用
`run_validator`，再和离线评分器用的是**同一个函数**。这带来两个问题：

1. **方法论问题**：`validator` 与 `scorer` 同源 ⇒ 「未被发现的错误率 = 0」是恒等式；
2. **架构问题**（更严重）：**真实运行时，系统不可能预先知道标准答案。**
   一个依赖 `task.expected` 的在线 checker 在开放场景下根本跑不起来。

## 这个模块做什么

对每一类任务，用**任务自带的约束信息**（`metadata`）**重新推导**答案是否成立，
**全程不读 `task.expected`**。

| 类别 | 自证依据 | 判定方式 |
|---|---|---|
| `math` | `metadata.operands` + `operator` | **重算**（不是查表）|
| `constraint` | `metadata.equations`（系数 + rhs）| **代入验算** |
| `resource` | `metadata.capacity` + `items` | **检查总重 ≤ 容量**，再核对价值声明 |
| `extraction` | `metadata.source_text` | **检查答案里的值出现在原文** |
| `planning` | `metadata.dependencies` | **检查顺序满足全部依赖** |
| `conflict` | `metadata.rules` | ⚠️ **只能做结构检查** —— 语义冲突需要理解，本模块**不假装能做** |

## 它不能做什么（必须说清）

- **`conflict` 类只能查结构**（是不是 2 个合法规则编号），**判断不了哪两条真的冲突**；
- **`math` 的重算结果与 `expected` 相同**，但**过程不同**：一个查表，一个计算。
  差别在于**开放场景下前者没有表**。
- 它**不是**「比 `expected` 更准的校验器」，它是**在拿不到 `expected` 时唯一能用的那个**。

用法：

    from ohcobid.validation.self_proving import self_prove
    ok, kind, reason = self_prove(task, answer_text)
"""

from __future__ import annotations

import json
import re
from typing import Any

__all__ = ["self_prove", "SELF_PROVABLE", "NOT_SELF_PROVABLE"]

#: 能自证的类别
SELF_PROVABLE = ("math", "constraint", "resource", "extraction", "planning")
#: 只能做结构检查的类别
NOT_SELF_PROVABLE = ("conflict",)


def _parse_json(text: str) -> Any:
    """从模型输出里取出 JSON（容忍 ```json 围栏与前后废话）。"""
    if not isinstance(text, str):
        return text
    s = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", s, re.S)
    if m:
        s = m.group(1).strip()
    try:
        return json.loads(s)
    except Exception:  # noqa: BLE001
        return None


def _numeric(text: str) -> float | None:
    """从输出里取**答案数值**。

    ⚠️ 2026-10-29 修（外部评审实测）：原来直接抓「最后一个数字」，
    会把**标识符里的数字**当成答案 ——
    `["w1","w2","w3","w5"]`（正确，价值 175）会被读成 `5.0`，
    于是报「声明价值 5.0 ≠ 175」，把 43 条正确答案全判错（特异度 0）。

    现在的顺序：
    1. 先看 JSON 对象里的 `value` / `answer` / `result` / `total` 字段；
    2. 否则**剥掉引号内的标识符**（`"w5"`、`'R2'`）再抽数字；
    3. 都没有就返回 None —— 由调用方报「无法核对」。
    """
    if not isinstance(text, str):
        return None

    data = _parse_json(text)
    if isinstance(data, dict):
        for key in ("value", "answer", "result", "total"):
            if key in data:
                try:
                    return float(data[key])
                except (TypeError, ValueError):
                    pass
    if isinstance(data, (int, float)):
        return float(data)

    # 引号里的东西是**标识符**，不是答案
    s = re.sub(r'"[^"]*"', " ", text)
    s = re.sub(r"'[^']*'", " ", s)
    nums = re.findall(r"-?\d+(?:\.\d+)?", s.replace(",", ""))
    if not nums:
        return None
    try:
        return float(nums[-1])
    except ValueError:
        return None


# ------------------------------------------------------------------ 各类自证
def _prove_math(task: dict, answer: str) -> tuple[bool, str]:
    md = task.get("metadata") or {}
    ops = md.get("operands")
    op = md.get("operator")
    if not ops or not op:
        return False, "metadata 缺 operands/operator，无法重算"
    got = _numeric(answer)
    if got is None:
        return False, "答案里没有数字"
    a, b = ops[0], ops[1]
    table = {"+": a + b, "-": a - b, "*": a * b, "/": (a / b if b else None)}
    want = table.get(op)
    if want is None:
        return False, f"不支持的 operator: {op}"
    return (abs(got - want) < 1e-9), f"重算 {a} {op} {b} = {want}，答案 {got}"


def _prove_constraint(task: dict, answer: str) -> tuple[bool, str]:
    md = task.get("metadata") or {}
    eqs = md.get("equations") or []
    # ⚠️ 空集合恒真 —— 没有方程就等于「全满足」，于是**任何格式合法的答案都会被放行**。
    # 2026-10-26 实测踩过：把 `input`（只有 category/prompt/task_id，没有 metadata）
    # 直接喂进来，`constraint_001` 返回了 `ok=True, "0 条方程全部满足"`，
    # 而那个答案恰好也是对的 —— 差一点就看不出这条路径是坏的。
    # 校验器在**没法判**的时候必须说「没法判」，不能说「判过了」。
    if not eqs:
        return False, "metadata 缺 equations，无法重算（不是通过，是判不了）"
    data = _parse_json(answer)
    if not isinstance(data, dict):
        return False, "答案不是 JSON 对象"
    for eq in eqs:
        coeffs = eq.get("coefficients") or {}
        rhs = eq.get("rhs")
        try:
            total = sum(float(coeffs[v]) * float(data[v]) for v in coeffs)
        except (KeyError, TypeError, ValueError):
            return False, f"答案缺变量或值非数值（方程 {eq.get('label')}）"
        if abs(total - float(rhs)) > 1e-9:
            return False, f"代入 {eq.get('label')} 得 {total}，应为 {rhs}"
    return True, f"{len(eqs)} 条方程全部满足"


def _best_knapsack(items: list[dict], cap: int) -> int:
    """用 DP 自己算最优价值 —— **不查 `expected`，是重新推导**。"""
    dp = [0] * (cap + 1)
    for it in items:
        size, value = int(it["size"]), int(it["value"])
        for c in range(cap, size - 1, -1):
            dp[c] = max(dp[c], dp[c - size] + value)
    return dp[cap]


def _prove_resource(task: dict, answer: str) -> tuple[bool, str]:
    """两种形态都支持：

    - 答案给出**物品名**：检查总重不超容量 + 声明的价值与所选一致；
    - 答案只给**一个数字**：用 DP **重新算最优价值**再比 —— 这是真正的自证，
      因为最优值是从 `items` + `capacity` 推出来的，不是从 `expected` 查出来的。
    """
    md = task.get("metadata") or {}
    cap = md.get("capacity")
    items_list = md.get("items") or []
    items = {it["name"]: it for it in items_list}

    # ⚠️ 2026-10-29 重写（外部评审离线重放实测）。
    #
    # 原来用 `re.search` 在**整段自由文本**里找物品名 —— 于是 G2 的长答案
    # 在推理里列出了 alpha/beta/gamma/delta/eps，正则全部命中，
    # 总重 90 > 50，**把正确答案判成错**（43 条正确答案全灭，特异度 0）。
    #
    # **只认 JSON 数组**：答案形状不对就说「无法核对」，而不是猜。
    # 这正是本模块 docstring 反复强调的那条：判不了要说判不了。
    data = _parse_json(answer)

    def _validate_selection(names: list) -> tuple[list[str] | None, str | None]:
        """物品名数组 -> (picked, 错误)。**未知/重复/空 都算判错。**"""
        picked: list[str] = []
        for raw in names:
            name = raw if isinstance(raw, str) else str(raw)
            if name not in items:
                return None, f"答案里的物品 {name!r} 不在 items 里（未知物品）"
            if name in picked:
                return None, f"物品 {name!r} 重复选取"
            picked.append(name)
        if not picked:
            return None, "答案给了空数组，什么都没选"
        return picked, None

    picked: list[str] = []
    declared: float | None = None

    if isinstance(data, list):
        # 形态 ①：裸物品数组 `["w1","w2"]`
        picked, err = _validate_selection(data)
        if err:
            return False, err
        # **数组形态里没有「声明价值」这回事** —— 只有 dict 形态才有。
        #
        # 2026-10-29 修（外部评审在 ablation 468 条上实测）：这里原来无条件调
        # `_numeric(answer)`，于是「fenced JSON 数组 + 解释文字」的答案
        # 会从**解释文字**里抓到数字（比如 10.0），报「声明 10 ≠ 15」——
        # 2 条正确答案因此被判错。
        declared = None

    elif isinstance(data, dict) and isinstance(data.get("items"), list):
        # 形态 ②：`{"value": 175, "items": ["w1","w2"]}`
        #
        # 2026-10-29 修（外部评审构造用例查出的**假放行**）：
        # 原来 dict 落进「只给数字」分支，**items 根本没查** ——
        # `{"value": 175, "items": ["w1","w2"]}`（实际 115）会被判对。
        # **答对了数字、选错了东西，直接放行** —— 比假杀更难看的漏洞。
        picked, err = _validate_selection(data["items"])
        if err:
            return False, err
        declared = _numeric(answer)   # 先取 dict 的 value/value 等字段

    elif data is not None:
        picked = []
        declared = _numeric(answer)
    else:
        return False, "无法核对：答案不是 JSON 数组（也取不到数值），形状判不了"

    if picked:
        total_size = sum(items[n]["size"] for n in picked)
        total_value = sum(items[n]["value"] for n in picked)
        if cap is not None and total_size > cap:
            return False, f"超出容量：{total_size} > {cap}"
        got = declared
        if got is not None and abs(got - total_value) > 1e-9:
            return False, f"声明的价值 {got} 与所选物品之和 {total_value} 不符"
        # ⚠️ 检查**最优性**，不能只检查可行性。
        #
        # 2026-10-26 用真实结果查出来的漏洞：原来这里只做「总重 ≤ 容量 + 自洽」就返回 True，
        # 于是**任何装得下的子集都算对**。实测 resource 类别里 97 条错误答案因此被判过 ——
        # 例如 capacity=6、最优 15，模型答 ["B","C"]（总价值 13），自证说「总重 4 ≤ 6，通过」，
        # 而离线评分器判 F4（13 ≠ 15）。**判别的东西不算验证。**
        #
        # 最优值用 `_best_knapsack` 从 items + capacity **重新推导**，仍然不读 expected。
        if cap is not None and items_list:
            best = _best_knapsack(items_list, int(cap))
            if abs(total_value - best) > 1e-9:
                # **`F6_suboptimal`：满足约束但非最优。**
                #
                # 与 `F4_verifiable`（违反约束：超容 / 数值不符 / 重复）**性质不同**。
                # 答辩时会被问「可验证错误和没通过是一回事吗」——**「违法」和「不够好」是两件事**。
                #
                # 为什么编号是 F6：错误分类按**严重度与语义**排，不是按编号顺延。
                #   F1_schema 0.3 / F2_empty 0.5 / F3_execution 0.6
                #   F4_verifiable 0.8 / **F5_unreachable 1.0（传输问题，必须阻断）**
                #   F6_suboptimal 0.8 —— 有效但非最优
                # `F5` 是传输问题、不是答案问题；`F6` 是答案问题、但没违法。**不同类。**
                return False, (f"F6_suboptimal：所选 {picked} 总价值 {total_value}"
                               f"（总重 {total_size} ≤ {cap}），"
                               f"但 DP 重算最优是 {best} —— 装得下不等于最优")
        return True, f"所选 {picked} 总重 {total_size} ≤ {cap}，总价值 {total_value}（= DP 最优）"

    # 只有数字：DP 重算最优
    got = _numeric(answer)
    if got is None:
        return False, "无法核对：答案里取不到物品数组，也取不到数值"
    if cap is None or not items_list:
        return False, "无法核对：metadata 缺 capacity/items"
    best = _best_knapsack(items_list, int(cap))
    return (abs(got - best) < 1e-9), f"DP 重算最优价值 = {best}（容量 {cap}），答案 {got}"


def _prove_extraction(task: dict, answer: str) -> tuple[bool, str]:
    md = task.get("metadata") or {}
    src = md.get("source_text") or ""
    data = _parse_json(answer)
    if not isinstance(data, dict):
        return False, "答案不是 JSON 对象"
    if not src:
        return False, "metadata 缺 source_text，无法核对"
    bad = []
    for k, v in data.items():
        vs = str(v)
        if vs and vs not in src:
            bad.append(f"{k}={vs}")
    if bad:
        return False, f"这些值在原文里找不到：{bad}"
    return True, f"{len(data)} 个字段的值都在原文里出现"


def _prove_planning(task: dict, answer: str) -> tuple[bool, str]:
    md = task.get("metadata") or {}
    tasks = md.get("tasks") or []
    deps = md.get("dependencies") or []
    data = _parse_json(answer)
    if not isinstance(data, list):
        return False, "答案不是 JSON 数组"
    if sorted(data) != sorted(tasks):
        return False, f"顺序里的任务集合与题目不符：{data} vs {tasks}"
    pos = {t: i for i, t in enumerate(data)}
    for before, after in deps:
        if before not in pos or after not in pos:
            return False, f"依赖里的任务不在顺序中：{before}→{after}"
        if pos[before] >= pos[after]:
            return False, f"依赖被违反：{before} 应在 {after} 之前"
    return True, f"{len(deps)} 条依赖全部满足"


def _prove_conflict(task: dict, answer: str) -> tuple[bool, str]:
    md = task.get("metadata") or {}
    rules = md.get("rules") or []
    data = _parse_json(answer)

    # ⚠️ 2026-10-29 修（外部评审实测）：原来「形状不对」一律返回 ok=False，
    # 而 `sp_judged` 把 structure_only 当可判 —— 于是 hard_set_01 答 ["甲","乙"]、
    # hard_set_02 答 ["R2"] 都被算成**判错**，36 条假杀。
    #
    # 按本模块的规矩：**形状判不了就说「无法核对」**，由 `self_prove` 降到 unprovable。
    if not isinstance(data, list):
        return False, "无法核对：答案不是 JSON 数组"
    if not rules:
        return False, "无法核对：metadata 缺 rules，没有编号可对照"

    ids = []
    for x in data:
        try:
            ids.append(int(x))
        except (TypeError, ValueError):
            # label 形式的答案（"甲"/"乙"/"R2"）不是编号 —— **判不了，不是判错**
            return False, f"无法核对：元素 {x!r} 不是规则编号（label 形式的答案判不了）"
    if len(set(ids)) != 2:
        return False, f"应给出 2 个不同的规则编号，实际 {ids}"
    if any(not (1 <= i <= len(rules)) for i in ids):
        return False, f"规则编号越界：{ids}（共 {len(rules)} 条）"
    # 语义冲突判断不了 —— 这一点必须显式返回，不能假装通过
    return True, (
        f"结构合法（{ids}）；⚠️ 但**「这两条是否真的冲突」本模块判断不了** —— "
        "它需要语义理解，只能由持有标准答案的离线评分器判"
    )


_PROVERS = {
    "math": _prove_math,
    "constraint": _prove_constraint,
    "resource": _prove_resource,
    "planning": _prove_planning,
    "conflict": _prove_conflict,
    # ── 2026-10-26 补：数据集里有这两个 category，形状与上面两个**完全一样**，
    #    但之前没注册，于是 4 道题被判成「未知类别 unprovable」。
    #
    #    linear  的 metadata 与 constraint 同形：{variables, equations:[{label,coefficients,rhs}]}
    #    knapsack 的 metadata 与 resource   同形：{items:[{name,size,value}], capacity}
    #
    #    核实过真实数据（datasets/slice_*.json）之后才加的，不是猜的。
    "linear": _prove_constraint,
    "knapsack": _prove_resource,
    # ── 下面这几个**故意不注册**：
    #
    #    set：metadata 只有 {steps, raw:{both:[...]}} —— raw.both 就是标准答案换个名字，
    #         拿它去「证明」答案是循环论证。留成 unprovable 才诚实。
    #
    #    extraction：**2026-10-26 从注册表里摘掉的。**
    #         它的 metadata 缺 `source_text`，所以 `_prove_extraction` 每次都在
    #         "metadata 缺 source_text，无法核对" 上返回 False。
    #         拿真实结果一跑就看出来了：122 条被它判否、而离线评分器判对 ——
    #         它把**正确答案**全否了（该类一致率只有 10.9%）。
    #         `ok=False` 加上 `kind=self_proved`，等于告诉调用方「我判了，答案是错的」——
    #         而它其实**根本没判**。摘掉之后 `kind=unprovable`，调用方就知道该回落到离线评分器。
    #         **判不了要说判不了，不能报一个假的 False。**
    #
    #    math：metadata 的 raw 只给中间量（share_a/share_b），要判对错得写题目专用规则 ——
    #         太脆，不做。它会照常返回 unprovable，不假装能判。
}


def self_prove(task: dict, answer: str) -> tuple[bool, str, str]:
    """**不读 `task.expected`**，只用任务自带约束判断答案是否成立。

    :param task: 任务 spec（需要 `category` 与 `metadata`）
    :param answer: 模型输出的原始文本
    :return: ``(ok, kind, reason)``；``kind`` 是 ``"self_proved"`` /
        ``"structure_only"`` / ``"unprovable"``

    ## 2026-10-27 修的一个根因 bug

    **prover 说「我判不了」时，不能把它报成「答案是错的」。**

    修之前：只要 prover 返回 ``ok=False``，`kind` 就一律是
    ``self_proved`` / ``structure_only`` —— 于是调用方看到的是
    「我判了，答案是错的」。而真实情况常常是
    「metadata 缺字段，我**根本没法判**」。

    这不是理论问题。`extraction` 就是因为这个被整个从注册表里摘掉的
    （真实数据里 122 条正确答案被判否，一致率只有 10.9%）。
    **但摘掉只是绕开，`math` 上同样的问题还留着** ——
    多步计算题没有 `operands`/`operator`，`_prove_math` 每次都返回
    ``(False, "metadata 缺 operands/operator，无法重算")``，
    而在 `SELF-PROVING-EXPERIMENT.md` 里它被记成「误杀」。

    ⇒ 修法是在**一个地方**统一处理：prover 的 reason 如果是
    「没法判」这一类，就把 `kind` 降为 ``unprovable``，
    让调用方知道该回落到离线评分器。各个 prover 的措辞不同，
    所以下面按**语义标记**识别，而不是精确匹配某一句。
    """
    cat = str(task.get("category") or "")
    fn = _PROVERS.get(cat)
    if fn is None:
        return False, "unprovable", f"未知类别 {cat!r}，没有自证规则"
    try:
        ok, reason = fn(task, answer or "")
    except Exception as exc:  # noqa: BLE001 - 校验器自身坏了不该中断实验
        return False, "unprovable", f"自证规则抛异常: {exc}"

    # 「判不了」的四类措辞（见各 prover 的返回）：不能重算 / 无法核对 /
    # metadata 缺字段 / 任务定义不足以判定。
    _CANNOT_JUDGE = ("无法重算", "无法核对", "无法判定", "metadata 缺",
                     "任务缺少", "没有自证规则")
    if not ok and any(mark in reason for mark in _CANNOT_JUDGE):
        # **判不了要说判不了。** 这里的 `ok=False` 只表示「没有通过验证」，
        # 不表示「答案是错的」——后者需要真的判过。
        return False, "unprovable", reason

    kind = "structure_only" if cat in NOT_SELF_PROVABLE else "self_proved"
    return ok, kind, reason
