# -*- coding: utf-8 -*-
"""`objection.py` 的预登记判据与裁决逻辑（0% 覆盖 → 有测试）。

## 为什么这个模块值得测

它跑的是 **G4_objection_loop** 小规模实验，而它的判据是**预登记**的
（`REGISTERED` 常量：跑之前写好，跑完不改）。这种「先说好怎么算赢」的做法
最怕两件事：

1. **判据被代码改掉** —— 所以这里有一条测试直接读 `REGISTERED` 的原文；
2. **裁决函数把「没有数据」当成「通过」** —— `evaluate` 里主指标用
   `rate is not None and rate > 0`，`None` 必须判失败，不能默认通过。

`evaluate` 与 `_parse_vdr_counters` 都是纯函数（后者只读文件），不需要模型。
"""
from __future__ import annotations

import json

from ohcobid.experiments import objection as ob


# ── 预登记判据不许漂移 ───────────────────────────────────────────────────
def test_registered_criteria_are_frozen():
    """`REGISTERED` 是这个实验的「赛前声明」，被测的正是它本身。

    这些值一旦被改动，整个实验的可核对性就没了 —— 所以钉在这里。
    改这条测试 = 改判据，应当在 PR 里被看见。
    """
    assert ob.REGISTERED["task_count"] == 30
    assert ob.REGISTERED["seed_count"] == 1
    assert ob.REGISTERED["expected_runs"] == 60
    assert ob.REGISTERED["expected_methods"] == ["G3_ohcobid_full", "G4_objection_loop"]
    assert "detected_and_resolved_rate > 0" in ob.REGISTERED["primary"]


# ── evaluate ─────────────────────────────────────────────────────────────
def _report(g3=None, g4=None):
    return {"summary": {"G3_ohcobid_full": g3 or {}, "G4_objection_loop": g4 or {}}}


def test_evaluate_emits_all_six_criteria():
    """六条判据一条都不能少 —— 少了就等于悄悄放宽了验收。"""
    out = ob.evaluate(_report(), {})
    names = [r["criterion"] for r in out]
    assert len(out) == 6
    assert any("runs == 60" in n for n in names)
    assert any("detected_and_resolved_rate" in n for n in names)
    assert any("未检出错误" in n for n in names)
    assert any("mean_llm_calls" in n for n in names)


def test_evaluate_primary_fails_when_rate_is_none():
    """**没有数据时必须判失败，不能判过。**

    `vdr_totals` 里没有 `detected_and_resolved_rate` 意味着「一个 VDR 行都没解析到」，
    那说明实验根本没产出有效数据 —— 这时候给 `ok=True` 是最糟的假通过。
    """
    out = ob.evaluate(_report(g3={"runs": 30}, g4={"runs": 30}), {})
    primary = next(r for r in out if "detected_and_resolved_rate" in r["criterion"])
    assert primary["ok"] is False
    assert "n/a" in primary["detail"]


def test_evaluate_primary_passes_when_rate_positive():
    out = ob.evaluate(
        _report(g3={"runs": 30}, g4={"runs": 30}),
        {"detected_and_resolved_rate": 0.25, "runs_with_objection": 8},
    )
    primary = next(r for r in out if "detected_and_resolved_rate" in r["criterion"])
    assert primary["ok"] is True
    assert "0.2500" in primary["detail"]
    assert "8" in primary["detail"]


def test_evaluate_runs_must_be_exactly_60():
    """30 task × 1 seed × 2 方法 = 60，多一条少一条都算没按计划跑。"""
    ok_case = ob.evaluate(_report(g3={"runs": 30}, g4={"runs": 30}), {})
    bad_case = ob.evaluate(_report(g3={"runs": 30}, g4={"runs": 29}), {})
    runs_ok = next(r for r in ok_case if "runs == 60" in r["criterion"])
    runs_bad = next(r for r in bad_case if "runs == 60" in r["criterion"])
    assert runs_ok["ok"] is True
    assert runs_bad["ok"] is False


def test_evaluate_undetected_error_is_a_guard_not_a_target():
    """G4 的未检出率**不许比 G3 高**（护栏），但不要求更低。"""
    same = ob.evaluate(
        _report(g3={"runs": 30, "undetected_error_rate": 0.1},
                g4={"runs": 30, "undetected_error_rate": 0.1}), {})
    worse = ob.evaluate(
        _report(g3={"runs": 30, "undetected_error_rate": 0.1},
                g4={"runs": 30, "undetected_error_rate": 0.2}), {})
    guard_same = next(r for r in same if "未检出错误" in r["criterion"])
    guard_worse = next(r for r in worse if "未检出错误" in r["criterion"])
    assert guard_same["ok"] is True
    assert guard_worse["ok"] is False


def test_evaluate_llm_calls_cost_ceiling():
    """成本上限 1.20 —— 超过就算失控，哪怕指标更好。"""
    under = ob.evaluate(_report(g3={"runs": 30}, g4={"runs": 30, "mean_llm_calls": 1.20}), {})
    over = ob.evaluate(_report(g3={"runs": 30}, g4={"runs": 30, "mean_llm_calls": 1.21}), {})
    a = next(r for r in under if "mean_llm_calls" in r["criterion"])
    b = next(r for r in over if "mean_llm_calls" in r["criterion"])
    assert a["ok"] is True   # 边界值 1.20 算通过（<=）
    assert b["ok"] is False


def test_evaluate_observation_only_criteria_are_none():
    """`lock_disputed` 与 `成功率` 只观察，`ok` 必须是 `None`。

    把它们填成 True 会让人以为「这两条也过了」，而它们本来就没设目标。
    """
    out = ob.evaluate(_report(g3={"runs": 30}, g4={"runs": 30}), {})
    observed = [r for r in out if r["ok"] is None]
    assert len(observed) == 2


# ── _parse_vdr_counters ──────────────────────────────────────────────────
def _write_run(dirpath, task_id, trace_lines):
    payload = {"task_id": task_id, "method": "G4_objection_loop",
               "result": {"trace": trace_lines}}
    (dirpath / f"{task_id}_G4_objection_loop_seed0.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_parse_vdr_counters_sums_across_runs(tmp_path):
    """逐运行记录里的 `VDR detected=… rate=…` 行要被加总。"""
    _write_run(tmp_path, "t1", ["VDR detected=2 resolved=1 unresolved=1 disputed=0 attempts=2 rate=0.5"])
    _write_run(tmp_path, "t2", ["VDR detected=2 resolved=2 unresolved=0 disputed=0 attempts=2 rate=1.0"])
    out = ob._parse_vdr_counters(tmp_path)
    assert out["detected"] == 4
    assert out["resolved"] == 3
    assert out["runs_with_objection"] == 2
    assert out["detected_and_resolved_rate"] == 0.75   # (0.5 + 1.0) / 2


def test_parse_vdr_counters_ignores_runs_without_vdr_line(tmp_path):
    """没有 VDR 行的运行不参与 —— 那是 G3 那种「本来就没有异议」的记录。"""
    _write_run(tmp_path, "t1", ["agent_A 独立作答", "LLM 调用耗时 100 ms"])
    out = ob._parse_vdr_counters(tmp_path)
    assert out["detected"] == 0
    assert out["runs_with_objection"] == 0
    assert out["detected_and_resolved_rate"] is None


def test_parse_vdr_counters_empty_dir_returns_none_rate(tmp_path):
    """空目录 ⇒ rate 是 `None` 而不是 0。

    0 会被 `evaluate` 读成「主指标为 0」；`None` 才是「没有数据」。
    这两个含义完全不同。
    """
    out = ob._parse_vdr_counters(tmp_path)
    assert out["detected_and_resolved_rate"] is None
    assert out["runs_with_objection"] == 0


def test_parse_vdr_counters_skips_non_g4_files(tmp_path):
    """只认 `*_G4_objection_loop_seed0.json` —— 别的方法的记录不能被算进来。"""
    _write_run(tmp_path, "t1", ["VDR detected=1 resolved=1 unresolved=0 disputed=0 attempts=1 rate=1.0"])
    (tmp_path / "t2_G3_ohcobid_full_seed0.json").write_text(
        json.dumps({"result": {"trace": ["VDR detected=9 resolved=9 unresolved=0 disputed=0 attempts=9 rate=1.0"]}}),
        encoding="utf-8")
    out = ob._parse_vdr_counters(tmp_path)
    assert out["detected"] == 1   # 只有 G4 那条被算
