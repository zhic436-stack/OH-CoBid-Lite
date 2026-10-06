"""Phase 4B — R7（冻结强判据）**可满足性**回归（provider-free）。

动机（r157 的真实失败面）
-----------------------
交付 CLI 的任务（T1）被接受期判 `EVIDENCE_NO_CANONICAL_EFFECT`：正向调用 exit 0，
但指定的外部 `<run_root>/<run_id>` 下没有本次调用自身的 canonical 产物。
R7 是**冻结**判据（不得降低、不得改验收器），所以这里不做任何放宽，
只机械地钉住一件必须成立的事实：

    **引擎自己的产物布局，确实能让 R7 的三条子判据同时为真。**

R7 的三条子判据（`D:\\CoBid-Desk\\review_gate.py` 的冻结实现，本文件不修改它）：
  1. `check_cli_help_objective_flags` —— 派生的 `<prefix> --help` exit 0 且同时暴露
     `--objective / --source-project-path / --run-root / --run-id` 四个 flag
     （仅在证据命令同时含 `--run-root` 与 `--run-id` 时才检查）；
  2. 正向调用 exit 0（本文件只验证 CLI `--help` 的 0 退出与 flag 暴露）；
  3. `canonical_effect_ok(run_root, run_id, ws_root)` —— 本次调用在**外部**
     run_root/run_id 下落盘 `pipeline-result.json` **或** `artifacts/project-result.json`
     **或** `vdc/run`。

为什么它值得一条回归
-------------------
一旦有人（包括我自己）以后改动产物路径、把 `pipeline-result.json` 换名、
或让 `run_autonomous_project` 不再在 `<run_root>/<run_id>` 下开工，
这条判据就会变成**不可满足**——而那只会在烧掉一整把真实 lifecycle 之后才暴露。
本文件把该事实前移到 provider-free 的单元测试里。
"""

import io
import json
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner_dispatch as pd             # noqa: E402
import project_pipeline as pp            # noqa: E402
import review_gate as rg                 # noqa: E402


# 计划期模板里的正向证据形状（r157 逐字形状：外部 run_root + 指定 run_id）。
# 注意：`%TEMP%` 形态**永远无法满足 R7**（见 test_env_var_run_root_can_never_satisfy_r7），
# 因此这里只用于钉住"判据如何解析证据文本"这一事实，不再作为可满足范例；
# 计划期已用 EVIDENCE_RUN_ROOT_NOT_LITERAL 拒绝该形态（F7）。
EVIDENCE = ("python -m src.cli --objective ship-feature "
            "--source-project-path . --run-root %TEMP%\\cobid_r7 --run-id run-001")


def _stub_vdc(*, runs_root, objective, forced_level=1, log=None):
    """canonical VDC 的最小替身：只写 canonical `result.json`（不合成 lock 语义）。"""
    rid = os.path.join(runs_root, "20261004-000000-abcdef01")
    os.makedirs(os.path.join(rid, "steps"), exist_ok=True)
    with io.open(os.path.join(rid, "result.json"), "w", encoding="utf-8") as f:
        json.dump({"state": "LOCK_RESOLVED", "execution_allowed": True,
                   "final_scheme": "SCHEME", "ledger": [],
                   "real_provider_calls": 3}, f, ensure_ascii=False)


def _stub_project_runner(**kw):
    return {"canonical_terminal": "SUCCESS"}


# ---------------------------------------------------------------- 判据 3

def test_canonical_effect_ok_discriminates_this_invocation(tmp_path):
    """判据 3 必须能区分"本次调用产出了"与"什么都没产出"，且三种落点都算。"""
    rr = str(tmp_path / "runs")
    ws = str(tmp_path / "ws")
    os.makedirs(ws, exist_ok=True)

    # (a) 什么都没跑 ⇒ 不得放行
    assert rg.canonical_effect_ok(rr, "run-001", ws) is False
    # (b) 只有历史 run（run_dir 之外）⇒ 仍不得放行（只认本次 run 自身）
    os.makedirs(os.path.join(rr, "run-000"), exist_ok=True)
    assert rg.canonical_effect_ok(rr, "run-001", ws) is False

    # (c) 三个被接受的落点，各自单独成立
    for kind in ("pipeline-result.json", "artifacts/project-result.json", "vdc/run"):
        target = os.path.join(rr, "run-001")
        path = os.path.join(target, kind)
        if kind.endswith(".json"):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with io.open(path, "w", encoding="utf-8") as f:
                f.write("{}\n")
        else:
            os.makedirs(path, exist_ok=True)
        assert rg.canonical_effect_ok(rr, "run-001", ws) is True, kind
        # 清掉，验证下一个落点独立成立
        if kind.endswith(".json"):
            os.remove(path)
        else:
            os.rmdir(path)


def test_engine_layout_under_external_run_root_satisfies_judge(tmp_path):
    """`run_autonomous_project` 在**外部** run_root/run_id 下开工 ⇒ 判据 3 为真。

    这正是 r157 缺失的那一步：`--run-root`/`--run-id` 必须被原样转发给
    canonical 组合根，产物必须落在指定位置（而不是别处、也不是历史文件）。
    """
    ws = str(tmp_path / "ws")
    os.makedirs(ws, exist_ok=True)
    src = tmp_path / "source"
    src.mkdir()
    (src / "input.txt").write_text("x\n", encoding="utf-8")

    rr = str(tmp_path / "external-runs")
    out = pp.run_autonomous_project(
        objective="给 Project Runner 加正式 CLI 并接线到 canonical 组合根",
        source_project_path=str(src), run_root=rr, run_id="run-001",
        vdc_runner=_stub_vdc, project_runner_fn=_stub_project_runner)

    assert out["canonical_terminal"] == "SUCCESS"
    # 判据 3：本次调用自身在指定位置留下了 canonical 产物
    assert rg.canonical_effect_ok(rr, "run-001", ws) is True
    # 反向：同一个 run_root 下别的 run_id 仍不算（防止"目录存在即通过"的误读）
    assert rg.canonical_effect_ok(rr, "run-002", ws) is False
    # 证据命令里的 --run-root / --run-id 必须能被判据确定性解析出来
    # （解析是**字面**字符串操作：%TEMP% 不会被判据展开 —— 这正是它永远无法满足 R7 的原因）
    _rr, _ri = rg._cli_run_root_args(EVIDENCE)
    assert (_rr, _ri) == ("%TEMP%\\cobid_r7", "run-001")


# ------------------------------------------------- 可满足性前提：run_root 必须字面

def test_env_var_run_root_can_never_satisfy_r7(tmp_path):
    """机械证明：`%TEMP%` 形态的 run_root 永远无法满足 R7（故计划期必须拒）。

    证据命令由 `subprocess.run(..., shell=True)`（Windows 上即 cmd.exe）执行 ⇒ `%TEMP%`
    被展开，canonical 产物落在**展开后**的真实目录；而冻结判据 `canonical_effect_ok`
    按**字面字符串** `os.path.join(ws_root, "%TEMP%\\x")` 查询 ⇒ 恒为 False。
    这不是 CLI 实现问题：CLI 完全正确、产物完全真实，判据仍然为假。
    """
    ws = str(tmp_path / "ws")
    os.makedirs(ws, exist_ok=True)
    literal_root = "%TEMP%\\cobid_r7_literal_probe"
    p = subprocess.run('mkdir "%TEMP%\\cobid_r7_literal_probe\\run-001\\vdc\\run"',
                       shell=True, cwd=ws, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    expanded = os.path.join(os.environ["TEMP"], "cobid_r7_literal_probe")
    try:
        # (1) cmd.exe 确实展开了环境变量：产物落在展开后的真实目录
        assert os.path.isdir(os.path.join(expanded, "run-001", "vdc", "run"))
        # (2) 判据查字面路径 ⇒ 即便产物真实存在，仍判"本次调用无 canonical 产物"
        assert rg.canonical_effect_ok(literal_root, "run-001", ws) is False
        # (3) 换成展开后的字面绝对路径则通过 —— 唯一差别就是"字面 vs 展开"
        assert rg.canonical_effect_ok(expanded, "run-001", ws) is True
    finally:
        shutil.rmtree(expanded, ignore_errors=True)


def test_plan_time_guard_rejects_env_var_run_root():
    """计划期必须把这类"永远不可能通过"的证据挡在门外（新增可修 issue kind）。"""
    def _plan(rr):
        return [{"task_id": "T1",
                 "evidence": ["python -m src.cli --objective ship-a-real-feature "
                              "--source-project-path . --run-root %s --run-id run-001" % rr]}]

    bad = pd.check_evidence_run_root(_plan("%TEMP%\\cobid_r7"))
    assert [i["kind"] for i in bad] == [pd.EVIDENCE_RUN_ROOT_NOT_LITERAL]
    assert pd.replan_fixable(bad)                     # 有界重规划可定点修复
    assert "字面" in bad[0]["detail"] and "EVIDENCE_NO_CANONICAL_EFFECT" in bad[0]["detail"]
    # 其它需要展开/非绝对的写法同样 fail-closed
    for rr in ("$env:TEMP\\cobid_r7", "~\\cobid_r7", "runs", "sub/dir"):
        assert pd.check_evidence_run_root(_plan(rr)), rr
    # 字面绝对路径：合法（这正是修法方向）
    assert pd.check_evidence_run_root(_plan("C:\\cobid-runs\\positive-1")) == []


def test_relative_run_root_resolves_against_workspace(tmp_path):
    """`canonical_effect_ok` 对相对 run_root 的解析基准 = workspace 根（不是 cwd）。"""
    ws = str(tmp_path / "ws")
    os.makedirs(os.path.join(ws, "runs", "run-001", "vdc", "run"), exist_ok=True)
    assert rg.canonical_effect_ok("runs", "run-001", ws) is True


# ---------------------------------------------------------------- 判据 1

_CLI_OK = '''\
import argparse


def main(argv=None):
    ap = argparse.ArgumentParser(prog="src.cli")
    ap.add_argument("--objective", required=False, default=None)
    ap.add_argument("--source-project-path", required=False, default=None)
    ap.add_argument("--run-root", required=False, default=None)
    ap.add_argument("--run-id", required=False, default=None)
    ap.parse_args(argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

_CLI_MISSING_FLAGS = '''\
import argparse


def main(argv=None):
    ap = argparse.ArgumentParser(prog="src.cli")
    ap.add_argument("--objective", required=False, default=None)
    ap.parse_args(argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _make_cli(tmp_path, body):
    ws = tmp_path / "ws"
    (ws / "src").mkdir(parents=True, exist_ok=True)
    (ws / "src" / "cli.py").write_text(body, encoding="utf-8")
    return str(ws), str(ws / "src" / "cli.py")


def test_help_judge_accepts_four_flag_cli(tmp_path):
    """判据 1：CLI `--help` exit 0 且四个冻结 flag 都在 ⇒ 放行。

    前置条件与验收期一致：证据命令同时含 `--run-root` 与 `--run-id`。
    """
    ws, _cli = _make_cli(tmp_path, _CLI_OK)
    ok, why = rg.check_cli_help_objective_flags(EVIDENCE, ws)
    assert ok is True, why


def test_help_judge_rejects_cli_missing_flags(tmp_path):
    """判据 1 必须能判负：缺 flag 的 CLI 不得放行（否则判据形同虚设）。"""
    ws, _cli = _make_cli(tmp_path, _CLI_MISSING_FLAGS)
    ok, why = rg.check_cli_help_objective_flags(EVIDENCE, ws)
    assert ok is False
    assert "--source-project-path" in why or "缺少 flag" in why


def test_help_judge_needs_runnable_cli(tmp_path):
    """CLI 不存在 ⇒ `--help` 非零退出 ⇒ 判负（fail-closed，不得静默放过）。"""
    ws = str(tmp_path / "ws")
    os.makedirs(ws, exist_ok=True)
    ok, why = rg.check_cli_help_objective_flags(EVIDENCE, ws)
    assert ok is False
    assert "help" in why


def test_wiring_evidence_line_is_inert_for_cli_judges(tmp_path):
    """接线证据（findstr 查符号）不含 `--run-root` ⇒ 不触发 CLI 调用类附加判据。

    这保证「(a) 四 flag 真实调用 + (b) 接线证据」两类证据可以并存：
    (b) 只受命令白名单约束，不会被误当成 CLI 正向调用。
    """
    line = 'findstr /c:"run_autonomous_project" src\\cli.py'
    assert rg._cli_run_root_args(line) == (None, None)
    ws = str(tmp_path / "ws")
    os.makedirs(ws, exist_ok=True)
    allowed, why = rg.wrt.command_allowed(line, None, None)
    assert allowed is True, why
