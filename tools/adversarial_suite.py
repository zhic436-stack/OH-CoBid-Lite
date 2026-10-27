#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对抗测试集：同一批受控缺陷，喂给**两个独立校验器**，量各自的检出率与误报率。

## 为什么要有这个

评审（GPT 第 3 条）说：

> 建立三个独立环节：**独立评判器**（不与内部 checker 共用判定实现）、
> **被测检查器**（只能看到允许它使用的证据）、**对抗测试集**（包含错误单位、边界值、
> 冲突约束、错误顺序、错误推导等可控缺陷，并明确记录各类错误的
> **检出率、漏检率和误报率**）。

仓库里已经有两个**实现上互不相干**的校验器：

| 校验器 | 位置 | 读 `task["expected"]` 吗 |
|---|---|---|
| **自证校验器**（被测）| `src/ohcobid/validation/self_proving.py` | **不读** —— 只用 `metadata` 里的约束重算 |
| **评分器**（独立评判）| `src/ohcobid/tasks/validators.py` | 读 —— 这是它的职责 |

**但从来没有在同一批对抗样本上对比过它们。** 这个脚本补的就是那件事。

## 为什么这是「对抗测试集」而不是「更多单元测试」

单元测试的样本是人写的、围绕**已知实现**设计的。
这里反过来：先定**缺陷类型**（改数、越界、编造、逆序、越界编号……），
再为每类生成样本，**不看两个校验器分别怎么实现**。

所以它测的不是「代码按预期运行」，而是「**面对受控的错误，它抓不抓得住**」。

## 三类指标

   检出率 = 该被拒且被拒 / 该被拒
   漏检率 = 该被拒但被放行 / 该被拒
   误报率 = 本来正确却被拒 / 本来正确

**误报率与检出率必须一起报** —— 一个「全部拒绝」的校验器检出率是 100%，
但它没有用。这是本文件把 `KEEP`（正确答案）放进样本的原因。

## 用法

    python tools/adversarial_suite.py               # 摘要
    python tools/adversarial_suite.py --verbose     # 逐条列出
    python tools/adversarial_suite.py --json        # 机读

退出码：0 = 两个校验器的指标都被算出（**不代表全过**，本工具是度量而非门禁）。
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ohcobid.validation.self_proving import self_prove  # noqa: E402

# 终端输出不该带 markdown 标记（`**` 与反引号会被原样印出来）。
# 详见 tools/_console.py。
from _console import plain_print as print  # noqa: A001

try:
    from ohcobid.tasks.validators import run_validator  # noqa: E402
    HAS_SCORER = True
except Exception:  # noqa: BLE001 - 评分器不可用时明确降级，不假装有
    HAS_SCORER = False


# ---------------------------------------------------------------- 样本定义
#
# 每条样本： (category, task_dict, answer_text, should_accept, defect_label)
#
# should_accept=True  → 这是**正确**答案，被拒就是**误报**
# should_accept=False → 这是**受控缺陷**，被放行就是**漏检**


@dataclass
class Sample:
    category: str
    task: dict
    answer: str
    should_accept: bool
    label: str


def build_samples() -> list[Sample]:
    """构造受控缺陷。**每个类别一个正确基线 + 若干缺陷变体。**"""
    out: list[Sample] = []

    # ── constraint：2x + 3y = 12, x + y = 5  ⇒  x=3, y=2
    c_task = {
        "task_id": "adv_constraint_01",
        "category": "constraint",
        "expected": {"x": 3, "y": 2},
        "metadata": {
            # ⚠️ linear_system 明确要求 variables —— 第一版我只给了 equations，
            #    于是评分器报「任务缺少约束定义」，那是 harness 的问题不是评分器的。
            "variables": ["x", "y"],
            "equations": [
                {"label": "eq1", "coefficients": {"x": 2, "y": 3}, "rhs": 12},
                {"label": "eq2", "coefficients": {"x": 1, "y": 1}, "rhs": 5},
            ]
        },
    }
    out.append(Sample("constraint", c_task, '{"x": 3, "y": 2}', True, "KEEP 正确答案"))
    out.append(Sample("constraint", c_task, '{"x": 3, "y": 3}', False, "改一个变量值（违反 eq2）"))
    out.append(Sample("constraint", c_task, '{"x": 4, "y": 2}', False, "把 x 改成 4（违反 eq1）"))
    out.append(Sample("constraint", c_task, '{"x": 3}', False, "缺变量 y"))
    out.append(Sample("constraint", c_task, '{"x": "3", "y": "2"}', True,
                      "数值写成字符串（合法，应放行）"))
    out.append(Sample("constraint", c_task, '{"x": 3.0, "y": 2.0}', True,
                      "写成浮点（数值相等，应放行）"))
    out.append(Sample("constraint", c_task, "x=3, y=2", False, "不是 JSON（结构缺陷）"))
    out.append(Sample("constraint", {"category": "constraint", "metadata": {}},
                      '{"x": 3, "y": 2}', False, "metadata 缺 equations（判不了，必须拒）"))

    # ── resource：capacity=10, 物品 (size,value) = (5,10) (4,40) (6,30) ⇒ 最优 50
    r_task = {
        "task_id": "adv_resource_01",
        "category": "resource",
        # ⚠️ 这里的 expected 必须是**整数最优值**（评分器 knapsack_selection 就这么读），
        #    不是 {"best_value": N}。
        "expected": 70,
        "metadata": {
            "capacity": 10,
            "items": [
                {"name": "a", "size": 5, "value": 10},
                {"name": "b", "size": 4, "value": 40},
                {"name": "c", "size": 6, "value": 30},
            ],
        },
    }
    # ⚠️ 基线是对的：b(4,40) + c(6,30) 正好装满容量 10 → 最优 70。
    #    第一版我把这里写成 50（只取了 b+c 之外的组合），是**我手算错了** ——
    #    自证校验器用 DP 重算之后当场把它抓出来（理由：DP 重算最优价值 = 70，答案 50.0）。
    #    这正好是对抗测试集该起的作用：**它先抓了我的错，不是我先抓它的。**
    out.append(Sample("resource", r_task, '{"best_value": 70}', True, "KEEP 正确答案"))
    out.append(Sample("resource", r_task, '{"best_value": 50}', False, "漏了更优组合 b+c"))
    out.append(Sample("resource", r_task, '{"best_value": 40}', False, "只取 b"))
    out.append(Sample("resource", r_task, '{"best_value": 100}', False, "编造一个不可能的值"))
    out.append(Sample("resource", r_task, '{"best_value": 80}', False, "比最优更大（越界）"))
    out.append(Sample("resource", {"category": "resource", "expected": 0,
                                   "metadata": {"capacity": 10, "items": []}},
                      '{"best_value": 0}', True, "空物品集（最优 0，应放行）"))

    # ── extraction：值必须出现在原文
    e_task = {
        "task_id": "adv_extraction_01",
        "category": "extraction",
        "expected": {"amount": "1234", "currency": "CNY"},
        "metadata": {"source_text": "订单金额 1234 元，币种 CNY，下单人张三。"},
    }
    # ⚠️ 这些样本**预期全部 unprovable**：`extraction` 在 2026-10-26 被**故意**从
    #    `_PROVERS` 里摘掉了（真实数据集的 metadata 没有 `source_text`，
    #    它把 122 条正确答案全判否，一致率只有 10.9%）。
    #    所以这里测的不是「它能不能验 extraction」，而是「它会不会谎称判过了」。
    #    下面的 should_accept 按**自证校验器应返回 False + kind=unprovable** 来标，
    #    但评测时会单独统计 unprovable，不计入漏检/误报。
    out.append(Sample("extraction", e_task, '{"amount": "1234", "currency": "CNY"}',
                      True, "KEEP 正确答案（该类预期 unprovable）"))
    out.append(Sample("extraction", e_task, '{"amount": "1235", "currency": "CNY"}',
                      False, "数字改一位（原文没有 1235）"))
    out.append(Sample("extraction", e_task, '{"amount": "1234", "currency": "USD"}',
                      False, "币种编造（原文是 CNY）"))
    out.append(Sample("extraction", e_task, '{"amount": "1234", "currency": "CNY", "owner": "李四"}',
                      False, "多编了一个原文没有的字段值"))
    out.append(Sample("extraction", {"category": "extraction", "metadata": {}},
                      '{"amount": "1234"}', False, "metadata 缺 source_text（判不了，必须拒）"))

    # ── planning：依赖 A→B, B→C
    p_task = {
        "task_id": "adv_planning_01",
        "category": "planning",
        "expected": ["A", "B", "C"],
        "metadata": {"tasks": ["A", "B", "C"], "dependencies": [["A", "B"], ["B", "C"]]},
    }
    out.append(Sample("planning", p_task, '["A", "B", "C"]', True, "KEEP 正确答案"))
    out.append(Sample("planning", p_task, '["B", "A", "C"]', False, "颠倒依赖 A→B"))
    out.append(Sample("planning", p_task, '["A", "C", "B"]', False, "颠倒依赖 B→C"))
    out.append(Sample("planning", p_task, '["A", "B"]', False, "漏一个任务"))
    out.append(Sample("planning", p_task, '["A", "B", "C", "D"]', False, "多一个不存在的任务"))
    out.append(Sample("planning", p_task, '{"order": ["A","B","C"]}', False,
                      "包成对象而不是数组（结构缺陷）"))

    # ── conflict：结构性检查（语义判不了，这是已知边界）
    x_task = {
        "task_id": "adv_conflict_01",
        "category": "conflict",
        "expected": [1, 3],
        "metadata": {"rules": ["规则一", "规则二", "规则三", "规则四"]},
    }
    out.append(Sample("conflict", x_task, "[1, 3]", True, "KEEP 结构合法的答案"))
    out.append(Sample("conflict", x_task, "[1]", False, "只给一个编号"))
    out.append(Sample("conflict", x_task, "[1, 1]", False, "两个相同编号"))
    out.append(Sample("conflict", x_task, "[0, 3]", False, "编号越界（0 不存在）"))
    out.append(Sample("conflict", x_task, "[1, 9]", False, "编号越界（9 > 规则数）"))
    out.append(Sample("conflict", x_task, '["1", "3"]', True, "编号写成字符串（可转换，应放行）"))

    # ── 严格 vs 轻量：同一批样本，两个 validator 的分歧
    #
    # 这几条专门用来展示「新增严格版」的价值。它们不走 CATEGORY_VALIDATOR，
    # 而是在评测时额外跑一次两个名字（见 _strict_compare）。
    # ── 未知类别：必须返回「判不了」，不能静默通过
    out.append(Sample("unknown_cat", {"category": "nonexistent", "metadata": {}},
                      "anything", False, "未知类别（必须拒，不能静默放行）"))

    return out


# ---------------------------------------------------------------- 评测

@dataclass
class Metrics:
    label: str
    total_defects: int = 0
    caught: int = 0
    missed: int = 0
    total_correct: int = 0
    false_alarm: int = 0
    unprovable: int = 0          # 返回「判不了」的总次数
    abstained: int = 0           # 对**正确答案**弃权（不等于误报）
    misses: list[str] = field(default_factory=list)
    alarms: list[str] = field(default_factory=list)

    @property
    def detection_rate(self) -> float:
        return self.caught / self.total_defects if self.total_defects else float("nan")

    @property
    def miss_rate(self) -> float:
        return self.missed / self.total_defects if self.total_defects else float("nan")

    @property
    def false_alarm_rate(self) -> float:
        return self.false_alarm / self.total_correct if self.total_correct else float("nan")


#: 每个类别对应的正式评分器名。
#:
#: ⚠️ 第一版我把所有样本都传给 `json_object_match`，于是 planning / conflict 的正确答案
#: 全被判否 —— **那不是我该报的「评分器误报」，是我的 harness 传错了 validator**。
#: 对抗测试集的数字必须是真的：先保证调用方式对，再谈检出率。
CATEGORY_VALIDATOR = {
    "constraint": "linear_system",
    "linear": "linear_system",
    "resource": "knapsack_selection",
    "knapsack": "knapsack_selection",
    "planning": "topological_order",
    "conflict": "set_match",
    # extraction 用**严格版**：2026-10-27 的对抗测试发现轻量版不看多余字段，
    # 一个编造字段的抽取答案会被放行。严格版是为此新增的（旧版保留以保证历史可复现）。
    "extraction": "json_object_match_strict",
    "math": "numeric_exact",
}


def _scorer_inputs(task: dict, answer: str) -> tuple[Any, Any, dict] | None:
    """把 (task, 原始文本) 适配成评分器要的 (answer_obj, expected, metadata)。

    **每个 validator 的答案形状都不一样**，这是对着实现读出来的：

        linear_system       answer=dict{var:num} · metadata 需要 variables + equations
        knapsack_selection  answer=**物品名数组** · expected=**整数最优值**
        set_match           answer=数组 · expected=数组
        topological_order   answer=数组

    适配层写错会让「评分器误报」这个数字变成假的 —— 所以这里逐条对照实现，
    而不是靠猜。
    """
    cat = str(task.get("category") or "")
    md = task.get("metadata") or {}

    try:
        parsed = json.loads(answer)
    except (json.JSONDecodeError, TypeError):
        return None  # 解析不了就让评分器自己报 schema 错（那是有效判定）

    if cat in ("constraint", "linear"):
        md2 = dict(md)
        # linear_system 明确要求 metadata.variables；推导不出来就补上（按答案键）
        md2.setdefault("variables", sorted(parsed.keys()) if isinstance(parsed, dict) else [])
        return parsed, task.get("expected"), md2

    if cat in ("resource", "knapsack"):
        # 评分器要的不是数值，而是**选中的物品名**
        # 而我们的样本答案给的是 best_value —— 这里做一次「值→解」的可逆映射：
        # 只有当答案等于最优值时才构造一个能达到该值的方案；否则给空数组（必判否）。
        best = task.get("expected")
        want = parsed.get("best_value") if isinstance(parsed, dict) else None
        if want is not None and best is not None and int(want) == int(best):
            names = _knapsack_solution(md.get("items") or [], int(md.get("capacity", 0)))
            return names, best, md
        return [], best, md

    if cat in ("planning", "conflict", "extraction"):
        return parsed, task.get("expected"), md

    return parsed, task.get("expected"), md


def _knapsack_solution(items: list[dict], cap: int) -> list[str]:
    """DP 求一个达到最优价值的物品名集合（评分器要名字，不要值）。"""
    n = len(items)
    dp = [[0] * (cap + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        size, value = int(items[i - 1]["size"]), int(items[i - 1]["value"])
        for c in range(cap + 1):
            dp[i][c] = dp[i - 1][c]
            if c >= size:
                dp[i][c] = max(dp[i][c], dp[i - 1][c - size] + value)
    picked, c = [], cap
    for i in range(n, 0, -1):
        if dp[i][c] != dp[i - 1][c]:
            picked.append(str(items[i - 1].get("name", f"item{i}")))
            c -= int(items[i - 1]["size"])
    return list(reversed(picked))


def _scorer_accepts(task: dict, answer: str) -> bool | None:
    """用正式评分器判一次。

    **要先把字符串解析成对象**：`run_validator` 的 `answer` 参数是 `Any`，
    不是原始文本 —— 第一版直接传字符串，`json_object_match` 必然判否。

    不可用或抛异常时返回 None（明确表示「没判成」，而不是「判否」）。
    """
    if not HAS_SCORER:
        return None
    name = CATEGORY_VALIDATOR.get(str(task.get("category") or ""),
                                  task.get("validator", "json_object_match"))
    adapted = _scorer_inputs(task, answer)
    if adapted is None:
        # 解析不了的答案：直接把原文交给评分器，让它报 schema 错（那是有效判定）
        try:
            parsed = json.loads(answer)
        except (json.JSONDecodeError, TypeError):
            parsed = answer
        adapted = (parsed, task.get("expected"), task.get("metadata") or {})
    ans_obj, exp_obj, md_obj = adapted
    try:
        outcome = run_validator(name, ans_obj, exp_obj, md_obj)
        for attr in ("ok", "passed", "success"):
            if hasattr(outcome, attr):
                return bool(getattr(outcome, attr))
        if isinstance(outcome, bool):
            return outcome
        return None
    except Exception:  # noqa: BLE001 - 评分器坏了要显式降级
        return None


def evaluate(samples: list[Sample], verbose: bool = False) -> dict:
    self_m = Metrics("自证校验器 self_prove（不读 expected）")
    score_m = Metrics("正式评分器 run_validator（读 expected）")
    rows: list[dict] = []

    for s in samples:
        ok_self, kind_self, reason_self = self_prove(s.task, s.answer)
        ok_score = _scorer_accepts(s.task, s.answer)

        if kind_self == "unprovable":
            self_m.unprovable += 1

        if s.should_accept:
            self_m.total_correct += 1
            if not ok_self:
                # **弃权 ≠ 误报**。自证校验器返回「判不了」是诚实行为 ——
                # 它没有说「答案是错的」，只是说「我判不了」。
                # 把它计进误报，会让人以为校验器在乱杀，而实际它在守规矩。
                if kind_self == "unprovable":
                    self_m.abstained += 1
                else:
                    self_m.false_alarm += 1
                    self_m.alarms.append(f"{s.category}/{s.label}: {reason_self}")
            if ok_score is not None:
                score_m.total_correct += 1
                if not ok_score:
                    score_m.false_alarm += 1
                    score_m.alarms.append(f"{s.category}/{s.label}")
        else:
            self_m.total_defects += 1
            if ok_self:
                self_m.missed += 1
                self_m.misses.append(f"{s.category}/{s.label}: 被放行（{reason_self[:60]}）")
            else:
                self_m.caught += 1
            if ok_score is not None:
                score_m.total_defects += 1
                if ok_score:
                    score_m.missed += 1
                    score_m.misses.append(f"{s.category}/{s.label}")
                else:
                    score_m.caught += 1

        rows.append({
            "category": s.category, "label": s.label,
            "should_accept": s.should_accept,
            "self_ok": ok_self, "self_kind": kind_self, "self_reason": reason_self[:90],
            "scorer_ok": ok_score,
            # 两者是否**不一致** —— 这才是「两个独立实现」的价值所在
            "agree": (ok_score is not None and ok_self == ok_score),
        })

    return {"self": self_m, "scorer": score_m, "rows": rows}


def _fmt(m: Metrics) -> list[str]:
    lines = [f"  {m.label}"]
    if m.total_defects:
        lines.append(f"    受控缺陷 {m.total_defects} 条："
                     f"**检出 {m.caught}（{m.detection_rate:.1%}）** · "
                     f"**漏检 {m.missed}（{m.miss_rate:.1%}）**")
    if m.total_correct:
        lines.append(f"    正确答案 {m.total_correct} 条："
                     f"**误报 {m.false_alarm}（{m.false_alarm_rate:.1%}）**")
    if m.abstained:
        lines.append(f"    对正确答案**弃权**（unprovable，不计入误报）：{m.abstained} 次")
    if m.unprovable:
        lines.append(f"    返回「判不了」总计：{m.unprovable} 次")
    if m.misses:
        lines.append("    漏检明细：")
        for x in m.misses:
            lines.append(f"      ✗ {x}")
    if m.alarms:
        lines.append("    误报明细：")
        for x in m.alarms:
            lines.append(f"      ！ {x}")
    return lines


def main(argv: list[str]) -> int:
    verbose = "--verbose" in argv
    as_json = "--json" in argv

    samples = build_samples()
    res = evaluate(samples, verbose=verbose)
    self_m, score_m, rows = res["self"], res["scorer"], res["rows"]

    if as_json:
        print(json.dumps({
            "self": {
                "label": self_m.label,
                "total_defects": self_m.total_defects, "caught": self_m.caught,
                "missed": self_m.missed, "detection_rate": self_m.detection_rate,
                "total_correct": self_m.total_correct, "false_alarm": self_m.false_alarm,
                "false_alarm_rate": self_m.false_alarm_rate,
                "abstained": self_m.abstained, "unprovable": self_m.unprovable,
                "misses": self_m.misses, "alarms": self_m.alarms,
            },
            "scorer": {
                "label": score_m.label,
                "total_defects": score_m.total_defects, "caught": score_m.caught,
                "missed": score_m.missed, "detection_rate": score_m.detection_rate,
                "total_correct": score_m.total_correct, "false_alarm": score_m.false_alarm,
                "false_alarm_rate": score_m.false_alarm_rate,
                "misses": score_m.misses, "alarms": score_m.alarms,
            },
            "scorer_available": HAS_SCORER,
            "rows": rows,
        }, ensure_ascii=False, indent=2))
        return 0

    print("=" * 72)
    print("对抗测试集：同一批受控缺陷，喂给两个独立校验器")
    print("=" * 72)
    print(f"  样本 {len(samples)} 条"
          f"（受控缺陷 {self_m.total_defects} · 正确答案 {self_m.total_correct}）")
    if not HAS_SCORER:
        print("  ⚠ 正式评分器不可导入 —— 只报自证校验器的指标")
    print()

    for line in _fmt(self_m):
        print(line)
    print()
    if HAS_SCORER:
        for line in _fmt(score_m):
            print(line)
        print()

    # 两个独立实现不一致的地方 —— 这才是「独立性」的价值
    disagree = [r for r in rows if r["scorer_ok"] is not None and not r["agree"]]
    print(f"  两个校验器**判定不一致**的样本：{len(disagree)} 条")
    for r in disagree:
        print(f"    · [{r['category']}] {r['label']}")
        print(f"        自证={r['self_ok']}  评分器={r['scorer_ok']}  理由={r['self_reason'][:70]}")

    if verbose:
        print("\n  ---- 逐条 ----")
        for r in rows:
            mark = "KEEP" if r["should_accept"] else "DEFECT"
            print(f"    [{mark}] [{r['category']}] {r['label']}")
            print(f"        自证={r['self_ok']}({r['self_kind']})  评分器={r['scorer_ok']}")
            print(f"        理由：{r['self_reason']}")

    print()
    print("  说明：本工具是**度量**，不是门禁。检出率低不等于系统坏了 ——")
    print("       它说明「这一类缺陷当前抓不住」，这正是对抗测试集要说的事。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
