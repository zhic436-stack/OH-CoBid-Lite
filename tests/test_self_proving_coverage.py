# -*- coding: utf-8 -*-
"""`self_proving` 的自证校验器：覆盖范围与鉴别力（评审 Gemini 第 7 条）。

## 这个测试在回答什么

Gemini 第 7 条说的是：离线 checker 与评分器用**同一个函数**、又拿着
`task.expected` 去判 ⇒「未被发现的错误率 = 0」是**恒等式**，不构成检测能力证据。

`src/ohcobid/validation/self_proving.py` 是另一个实现：**不读 `expected`**，
只用 `metadata` 里的约束重新推导。但在这个测试之前，它**从来没对真实数据集跑过**。

这个文件做两件事：
1. 跑一遍真实数据集，量出**它到底覆盖多少题**（不夸大：覆盖不了的照实算）；
2. 把正确答案**改坏**再喂进去，看它**能不能抓** —— 这才是「有鉴别力」的证据。

## 2026-10-26 的实测结果

修了 `_PROVERS` 漏注册 `linear` / `knapsack` 两个别名（它们与 `constraint` /
`resource` 形状完全一样）之后：

| category | 结果 | 题数 |
|---|---|---|
| `constraint` | self_proved ✓ | 3 |
| `resource` | self_proved ✓ | 4 |
| `knapsack` | self_proved ✓ | 2 |
| `linear` | self_proved ✓ | 2 |
| `conflict` | structure_only（设计如此）| 4 |
| `math` | 判不了（多步应用题，metadata 只给中间量）| 4 |
| `extraction` | 判不了（metadata 缺 `source_text`）| 6 |
| `set` | 判不了（`raw.both` 就是标准答案，用它等于循环论证）| 2 |

**通过 11 题 / 其余 16 题。** 覆盖不了的三个类别**故意不注册**，理由写在代码注释里。

**反向测试：改坏 25 个可自证的答案，抓 25 / 漏 0。**
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ohcobid.validation.self_proving import self_prove

DATASETS = Path(__file__).resolve().parent.parent / "datasets"

#: 能自证的类别（修了别名之后）
PROVABLE = ("constraint", "resource", "knapsack", "linear")

#: 故意不注册的类别 —— 不是忘了，是注册了会变成循环论证或需要题目专用规则
DELIBERATELY_UNPROVABLE = ("set", "math", "extraction")


def _as_text(x):
    """答案按 JSON 序列化。

    ⚠️ 不能用 `str(x)`：`str({'a': 1})` 是 Python repr（单引号），不是 JSON，
    `_parse_json` 会解析失败。第一次跑的时候就是踩了这个坑，
    12 题里 6 题报「答案不是 JSON 对象」——那是测试的错，不是校验器的错。
    """
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)


def _load_all():
    out = []
    for p in sorted(DATASETS.glob("slice_*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        tasks = d.get("tasks") if isinstance(d, dict) else d
        for t in tasks or []:
            out.append(t)
    return out


def _corrupt(exp):
    """把正确答案改坏：数值 +1000、字典各项 +1000、列表加一项。"""
    if isinstance(exp, dict):
        return {k: (float(v) + 1000 if isinstance(v, (int, float)) else v) for k, v in exp.items()}
    if isinstance(exp, (int, float)):
        return exp + 1000
    if isinstance(exp, list):
        return exp + ["__WRONG__"]
    return "___"


TASKS = _load_all()


def test_dataset_is_present():
    assert len(TASKS) >= 20, f"只读到 {len(TASKS)} 题，数据集可能没同步"


def test_provable_categories_accept_the_correct_answer():
    """能自证的类别，给它**正确答案**，必须判过。

    这一条如果红了，说明校验器**误杀** —— 比漏抓更严重，
    因为它会让系统在正确答案上拒绝放行。
    """
    checked = 0
    bad = []
    for t in TASKS:
        if t.get("category") not in PROVABLE:
            continue
        ok, kind, why = self_prove(t, _as_text(t.get("expected")))
        checked += 1
        if not ok:
            bad.append(f"{t.get('task_id')}: {kind} / {why}")
    assert checked > 0, "一道能自证的题都没扫到"
    assert not bad, "误杀正确答案：" + "; ".join(bad[:5])


def test_corrupted_answers_are_caught():
    """**这是这个文件的核心断言。**

    把正确答案改坏，校验器必须判否。如果它照样判过，那它就是恒等式，
    Gemini 第 7 条的问题就没解决。
    """
    caught = 0
    missed = []
    for t in TASKS:
        exp = t.get("expected")
        ok0, kind, _ = self_prove(t, _as_text(exp))
        if kind == "unprovable":
            continue
        ok1, _, _ = self_prove(t, _as_text(_corrupt(exp)))
        if ok1:
            missed.append(str(t.get("task_id")))
        else:
            caught += 1
    # 阈值 11：合成集里能自证的只剩 constraint 3 + resource 4 + knapsack 2 + linear 2。
    # extraction 已经摘出注册表（它缺 source_text，永远判不了却报 False），
    # 所以这里比最初写的 20 少。用真实结果集（results/**/e2e_tasks）跑是 985/985。
    assert caught >= 11, f"只抓了 {caught} 个，覆盖太少"
    assert not missed, "改坏的答案被放过了：" + ", ".join(missed[:5])


@pytest.mark.parametrize("cat", DELIBERATELY_UNPROVABLE)
def test_deliberately_unprovable_categories_do_not_pass(cat):
    """这几个类别**不能判过**，也不能假装有别的手段判过。

    `set` 的 metadata 里 `raw.both` 就是标准答案本身 —— 注册它等于循环论证；
    `math` / `extraction` 的 metadata 不足以重算。返回 `ok=False` 是诚实的表现。

    ⚠️ 断言要看 `ok`，不能看 `kind`：`kind` 表示「哪个证明器接下了这道题」
    （`math` 有证明器，所以 `kind="self_proved"`），而 `ok` 才是「判过没有」。
    第一版这个测试断言 `kind == "unprovable"`，跑出来就是红的 —— 是测试写错了。
    """
    tasks = [t for t in TASKS if t.get("category") == cat]
    if not tasks:
        pytest.skip(f"数据集里没有 {cat}")
    passed = [t.get("task_id") for t in tasks
              if self_prove(t, _as_text(t.get("expected")))[0]]
    assert not passed, (
        f"{cat} 把正确答案判过了 —— 先确认 metadata 里是不是有现成答案（那就成循环论证了）："
        + ", ".join(str(x) for x in passed)
    )


def test_self_prove_never_reads_expected():
    """静态确认：`self_prove` 的实参传进去的 task 里即使**删掉** `expected`，结论也不变。

    这是「不依赖标准答案」的**行为级**证据（比 AST 更直接）。
    """
    for t in TASKS:
        if t.get("category") not in PROVABLE:
            continue
        t2 = {k: v for k, v in t.items() if k != "expected"}
        ok1, kind1, _ = self_prove(t, _as_text(t.get("expected")))
        ok2, kind2, _ = self_prove(t2, _as_text(t.get("expected")))
        assert (ok1, kind1) == (ok2, kind2), f"{t.get('task_id')} 的结论受了 expected 影响"
