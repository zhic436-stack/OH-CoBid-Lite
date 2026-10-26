# -*- coding: utf-8 -*-
"""实验脚本里的纯逻辑部分：`power_report` 与 `fault_injection` 的辅助函数。

## 为什么补这一组测试

`python -m coverage report --sort=cover` 显示 7 个模块 **0% 覆盖**，合计约 796 行 ——
`fault_injection`(203) / `validator_strength`(146) / `objection`(117) /
`objection_expressiveness`(110) / `power_report`(56) / `smoke_llm`(42) / 两个 `__main__`。

这些是**出数据用的实验脚本**：它们被跑过（`results/` 里有产物），但**从没被单元测试覆盖**。
其中相当一部分是纯函数（聚合、判词、解析），不依赖模型也能测。

**不测「跑一次实验」**（那要真调模型），只测「已知输入 → 输出对不对」。

## 一个教训

第一版这个文件**全红**（12 个测试全挂）。原因是我按**猜的**签名写：
以为 `_json_array` 返回 list、`_capacity` 返回 float、`_aggregate` 返回 `{"runs":…}` ……
实际它们返回 `CheckOutcome`、按 `fault_class` 分组、字段名是 `detected` 不是 `caught`。

**测试写之前必须先把被测函数读一遍。** 猜出来的断言，红了都不知道是代码错还是测试错。
"""
from __future__ import annotations

import json

import pytest

from ohcobid.experiments import fault_injection as fi
from ohcobid.experiments import power_report as pr
from ohcobid.protocol.cross_check import CheckOutcome, FatalErrorKind  # noqa: F401


# ── power_report.load_metrics ────────────────────────────────────────────
def test_load_metrics_reads_metrics_array(tmp_path):
    """它只认 `payload["metrics"]` 这个键，逐项转成 TaskMetrics。"""
    payload = {
        "metrics": [
            {
                "method": "G3_ohcobid_full",
                "task_id": "t1",
                "category": "math",
                "seed": 1,
                "correct": True,
                "error_detected": False,
                # ⚠️ 不能传 total_tokens —— TaskMetrics 的 total_tokens 是
                # 由 input_tokens + output_tokens 算出来的，直接传会被忽略（变 0）。
                "input_tokens": 60,
                "output_tokens": 40,
            }
        ]
    }
    p = tmp_path / "r.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    out = pr.load_metrics(p)
    assert len(out) == 1
    assert out[0].method == "G3_ohcobid_full"
    assert out[0].input_tokens == 60
    assert out[0].total_tokens == 100   # 60 + 40，由类自己算


def test_load_metrics_missing_key_raises(tmp_path):
    """没有 `metrics` 键要直接炸。

    静默返回空列表会让报告变成「0 行」而没人发现 —— 那是更糟的失败方式。
    """
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"summary": {}}), encoding="utf-8")
    with pytest.raises(KeyError):
        pr.load_metrics(p)


# ── power_report.format_verdict ──────────────────────────────────────────
@pytest.mark.parametrize(
    "row,expect_in",
    [
        ({"required_n": None, "empirical_n": None, "observed_n": 30}, "效应量为 0"),
        ({"required_n": 999, "empirical_n": 10, "observed_n": 20}, "已足够"),
        ({"required_n": 999, "empirical_n": 50, "observed_n": 20}, "建议 ≥ 50"),
        ({"required_n": 200, "empirical_n": None, "observed_n": 20}, "建议 ≥ 200"),
    ],
)
def test_format_verdict_never_prints_none(row, expect_in):
    """四种组合各一句，**任何组合都不能落出「建议 ≥ None」这种话**。"""
    text = pr.format_verdict(row)
    assert expect_in in text
    assert "None" not in text


def test_format_verdict_prefers_empirical_over_parametric():
    """两个都给了数时，结论用经验法（参数法在重尾上过于乐观）。"""
    text = pr.format_verdict({"required_n": 999, "empirical_n": 42, "observed_n": 10})
    assert "42" in text
    assert "999" not in text


# ── fault_injection 的检查器（都返回 CheckOutcome）────────────────────────
def test_json_array_passes_on_list():
    out = fi._json_array('["a", "b"]')
    assert out.ok is True


def test_json_array_rejects_non_json():
    """解析失败要判 **F1_SCHEMA**（格式错），不能算内容错 —— 两者的后续处理不同。"""
    out = fi._json_array("这不是 JSON")
    assert out.ok is False
    assert out.kind == FatalErrorKind.F1_SCHEMA


def test_json_array_rejects_dict():
    out = fi._json_array('{"a": 1}')
    assert out.ok is False
    assert out.kind == FatalErrorKind.F1_SCHEMA


def test_total_line_accepts_total_pattern():
    out = fi._total_line("单价 10，Total: 30")
    assert out.ok is True


def test_total_line_rejects_missing_total():
    """缺 `Total: <数字>` 要判 **F4_VERIFIABLE**（能验但不对），不是 F1。"""
    out = fi._total_line("单价 10，数量 3")
    assert out.ok is False
    assert out.kind == FatalErrorKind.F4_VERIFIABLE


def test_total_line_rejects_empty_as_f2():
    """空输出是 **F2_EMPTY** —— 这是另一类失败，不能和「格式错」混在一起。"""
    out = fi._total_line("")
    assert out.ok is False
    assert out.kind == FatalErrorKind.F2_EMPTY


def test_capacity_accepts_allocation_within_limit():
    out = fi._capacity("分配 3，其余 2")
    assert out.ok is True


def test_capacity_rejects_over_limit():
    """它取**最大值**当分配量，超过 10 判 F4。"""
    out = fi._capacity("分配 12")
    assert out.ok is False
    assert out.kind == FatalErrorKind.F4_VERIFIABLE


def test_capacity_rejects_no_number_as_f2():
    out = fi._capacity("没有数字")
    assert out.ok is False
    assert out.kind == FatalErrorKind.F2_EMPTY


# ── fault_injection._aggregate（按 fault_class 分组）──────────────────────
def _row(cls, **kw):
    base = {"fault_class": cls, "detected": 0, "resolved": 0,
            "unresolved": 0, "attempts": 0, "rate": None}
    base.update(kw)
    return base


def test_aggregate_groups_by_fault_class():
    """聚合的键是 `fault_class`，**不是全局汇总**。"""
    rows = [
        _row("F1", detected=1, rate=0.5),
        _row("F1", detected=0, rate=0.25),
        _row("F2", detected=1, rate=1.0),
    ]
    out = fi._aggregate(rows)
    assert set(out) >= {"F1", "F2"}
    assert out["F1"]["runs"] == 2
    assert out["F1"]["detected"] == 1
    assert out["F2"]["runs"] == 1


def test_aggregate_empty_is_empty_dict():
    """空输入返回空 dict —— 报告里「这一组没数据」是合法状态，不该炸。"""
    assert fi._aggregate([]) == {}


# ── fault_injection._arm_invariance_control ──────────────────────────────
def _arm_row(**kw):
    base = {"case_id": "c1", "strategy": "s", "detected": 1, "resolved": 1,
            "unresolved": 0, "attempts": 1, "rate": 1.0,
            "lock_allowed": False, "decision": "lock"}
    base.update(kw)
    return base


def test_arm_invariance_holds_when_arms_identical():
    """换 reviser 不得改变任何决策字段 —— 对照成立时 `mismatched_index` 为空。"""
    a = [_arm_row(), _arm_row(case_id="c2")]
    b = [_arm_row(), _arm_row(case_id="c2")]
    out = fi._arm_invariance_control(a, b)
    assert out["compared"] == 2
    assert out["identical"] == 2
    assert out["mismatched_index"] == []


def test_arm_invariance_flags_difference():
    """arm 之间出现差异时必须报出来 —— 那说明扰动漏到了可观测指标上。"""
    a = [_arm_row()]
    b = [_arm_row(decision="pass")]
    out = fi._arm_invariance_control(a, b)
    assert out["identical"] == 0
    assert out["mismatched_index"] == [0]


# ── fault_injection._score_arm ───────────────────────────────────────────
def test_score_arm_returns_none_when_no_attempts():
    """分母为 0 时三个指标都返回 None。

    这是有意为之：把「压根没有异议」算成「100% 正确」是假闭环。
    """
    out = fi._score_arm([{"validator_ok": None, "ground_truth_ok": None}])
    for key in ("validator_pass_rate", "ground_truth_accuracy", "false_closure_gap"):
        if key in out:
            assert out[key] is None
