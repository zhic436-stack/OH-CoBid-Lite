"""P4B：CLI 任务的「canonical 接线证据」硬契约 + 计划期可满足性（provider-free）回归。

来源（真实失败）：r157 的计划里，实现 CLI 的任务 T1 的 evidence 从未出现 canonical
组合根符号 `run_autonomous_project`，于是 worker 的【验收方式】里没有任何"必须接线到
canonical 组合根"的机械要求 ⇒ 交付的 CLI 只做到 exit 0，外部 run_root/run-id 下没有
本次调用自己的 canonical 产物 ⇒ 接受期被判 EVIDENCE_NO_CANONICAL_EFFECT（r156/r157 的
产品第一性 blocker）。

本测试机械证明三件事（不改动接受期 R7 / Evidence Gate 判据）：
1) 提示词不再自相矛盾（不得再要求把 run_project 当作委派目标），且明确要求接线证据；
2) 缺接线证据 ⇒ 计划期判 OBJECTIVE_REQUIREMENT_UNCOVERED(REQ_CANONICAL_CALL_PATH)；
3) 补一条**合法**（cmd.exe 方言 + 允许前缀）的接线证据即 0 issue ⇒ 该硬契约可满足。
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import planner_dispatch as pd                                            # noqa: E402
import worker_runtime as wr                                              # noqa: E402

OBJ = ("在隔离 workspace 中为 Project Runner 实现正式 CLI：支持 --objective / "
       "--source-project-path / --run-root / --run-id；--help 返回 0；source 不存在时"
       "非零退出并给出明确错误；复用已有 Project Runner 的 canonical 组合根，不得自建第二入口。")

# r157 的**历史逐字形状**（含 `%TEMP%`）：该 run_root 写法永远无法满足 R7 ——
# cmd.exe（shell=True）会展开 `%TEMP%`，而接受期判据按**字面字符串**定位 run_root
# （机械证明见 test_phase4b_r7_satisfiability.py::test_env_var_run_root_can_never_satisfy_r7）。
# 计划期已用 EVIDENCE_RUN_ROOT_NOT_LITERAL 拒绝该形状（F7）；这里保留它只为钉住
# "旧形状确实会被拦下"，可满足的范例是 _POS_LITERAL。
_POS = ("python -m src.cli --objective ship-a-feature --source-project-path . "
        "--run-root %TEMP%\\cobid_cli_positive_runs --run-id run-001")
_POS_LITERAL = ("python -m src.cli --objective ship-a-feature --source-project-path . "
                "--run-root C:\\cobid-runs\\positive-1 --run-id run-001")
_NEG = {"command": ("python -m src.cli --objective ship-a-feature "
                    "--source-project-path %TEMP%\\cobid_missing_src "
                    "--run-root %TEMP%\\cobid_cli_negative_runs --run-id run-001"),
        "expect_exit": "nonzero"}
_WIRE = 'findstr /c:"run_autonomous_project" src\\cli.py'


def _cli_task(with_wire):
    ev = ["python -m src.cli --help", _NEG]     # F18：不给计划证据放四 flag 调用
    if with_wire:
        ev.append(_WIRE)
    return {
        "task_id": "T1",
        "objective": ("新增正式 CLI 入口并接线到既有 canonical 组合根：支持四个必填参数、"
                      "--help 返回 0、source 缺失 fail-closed。"),
        "deliverables": ["src/cli.py", "src/"],
        "affected_resources": ["src/"],
        "evidence": ev,
    }


def test_prompt_requires_wiring_evidence_and_drops_run_project_delegation():
    p = pd.sys_decompose("planner-protocol@2")
    # (b) 接线证据硬契约必须写进计划期提示词
    assert "canonical 复用硬契约" in p
    assert "run_autonomous_project" in p
    assert "接线证据" in p
    assert "findstr" in p
    assert "REQ_CANONICAL_CALL_PATH" in p
    # 旧的自相矛盾说法必须消失：不得再让 CLI「调用既有模块 project_runner 的 run_project」
    assert "必须**调用仓库根部既有模块" not in p
    # 唯一可运行入口仍是 run_autonomous_project（不得被新文本改掉）
    assert "唯一可运行入口" in p and "裸调 run_project 一定失败" in p
    # 冻结回放契约 @1 不受影响
    assert "canonical 复用硬契约" not in pd.sys_decompose("planner-protocol@1")


def test_wire_check_command_is_plan_legal():
    allowed, why = wr.command_allowed(_WIRE)
    assert allowed, why
    assert pd.check_evidence_commands([_cli_task(True)]) == []


def test_missing_wiring_evidence_is_rejected_at_plan_time():
    issues = pd.check_objective_coverage([_cli_task(False)], OBJ)
    reqs = [i.get("requirement") for i in issues]
    assert "REQ_CANONICAL_CALL_PATH" in reqs, issues
    assert all(i.get("kind") == pd.OBJECTIVE_REQUIREMENT_UNCOVERED for i in issues)
    assert all(i.get("task_id") == "T1" for i in issues)
    # 可修类别 ⇒ 允许有界重规划（把 issue 原文回灌给 decomposer 修计划）
    assert pd.replan_fixable(issues)


def test_wiring_evidence_makes_the_contract_satisfiable():
    assert pd.check_objective_coverage([_cli_task(True)], OBJ) == []
    assert pd.check_evidence_commands([_cli_task(True)]) == []


def test_empty_objective_only_disables_the_objective_derived_part():
    """canonical 链路当前不透传 objective（F4）：**由 objective 推导**的那部分保护空转。
    接线证据硬契约**不读 objective**，因此在真实链路里独立生效。"""
    assert pd.check_objective_coverage([_cli_task(False)], "") == []
    wiring = pd.check_canonical_wiring_evidence([_cli_task(False)])
    assert [i["requirement"] for i in wiring] == ["REQ_CANONICAL_CALL_PATH"]


def test_wiring_check_is_active_without_objective():
    bad = pd.check_canonical_wiring_evidence([_cli_task(False)])
    assert len(bad) == 1 and bad[0]["kind"] == pd.OBJECTIVE_REQUIREMENT_UNCOVERED
    assert bad[0]["requirement"] == "REQ_CANONICAL_CALL_PATH"
    assert bad[0]["task_id"] == "T1"
    assert "findstr" in bad[0]["detail"]           # 反馈里给出确定性修法
    assert pd.replan_fixable(bad)                  # 可经有界重规划定点修复
    assert pd.check_canonical_wiring_evidence([_cli_task(True)]) == []
    # 至少一个交付 CLI 的任务携带即可（与 check_objective_coverage 的 _best 语义一致）
    t2 = dict(_cli_task(False), task_id="T2", objective="补 CLI 的回归测试")
    assert pd.check_canonical_wiring_evidence([_cli_task(True), t2]) == []


def test_wiring_check_does_not_fire_without_a_cli_task():
    others = [{"task_id": "T9", "objective": "实现 client 库的序列化",
               "deliverables": ["src/client.py"], "evidence": ["python -m pytest tests/"]}]
    assert pd.check_canonical_wiring_evidence(others) == []       # 'client' 不可误判为 cli
    assert pd.check_canonical_wiring_evidence([]) == []
    assert pd.check_canonical_wiring_evidence(None) == []


def test_objective_gate_dedupes_the_shared_requirement():
    """objective 非空时两条路径会同时命中同一要求，统一入口必须去重为 1 条。"""
    issues = pd._objective_gate_issues([_cli_task(False)], OBJ)
    assert [i["requirement"] for i in issues] == ["REQ_CANONICAL_CALL_PATH"], issues
    assert pd._objective_gate_issues([_cli_task(True)], OBJ) == []


def test_env_var_run_root_is_rejected_at_plan_time():
    """F7：`%TEMP%` 形态的 --run-root 永远无法满足 R7 ⇒ 计划期 fail-closed（可重规划）。"""
    def _plan(cmd):
        t = _cli_task(True)
        t["evidence"] = [e for e in t["evidence"] if e != _POS] + [cmd]
        return [t]

    bad = pd.check_evidence_run_root(_plan(_POS))
    assert [i["kind"] for i in bad] == [pd.EVIDENCE_RUN_ROOT_NOT_LITERAL]
    assert bad[0]["task_id"] == "T1" and pd.replan_fixable(bad)
    # 修法方向可满足：字面绝对路径 ⇒ 0 issue
    assert pd.check_evidence_run_root(_plan(_POS_LITERAL)) == []


def test_prompt_requires_literal_run_root_and_drops_env_var_recommendation():
    p = pd.sys_decompose("planner-protocol@2")
    assert "字面（literal）绝对路径" in p            # run_root 新硬契约
    assert "$env:TEMP" in p and "EVIDENCE_NO_CANONICAL_EFFECT" in p
    assert "cobid-runs" in p                         # 给出可照抄的字面范例
    assert "--run-root %TEMP%" not in p              # 不再把环境变量写成 run_root 范例
    # 任何 run_root 范例都不得是环境变量形状（`%TEMP%\<name>` 只允许作为
    # --source-project-path 的说明保留，见下面两条）
    assert not re.search(r"--run-root[=\s]+%", p), "run_root 范例不得使用环境变量"
    assert not re.search(r"--run-root[=\s]+[^\s]*\\cobid_(cli_|runs)", p)
    assert "这类环境变量" in p                        # 明确禁令，不是模糊提示
    assert "`%TEMP%`" in p                           # 禁令点名具体形状
    assert "`--source-project-path` 不受此限" in p     # 例外只给 source 路径
    # 冻结回放契约 @1 不受影响
    assert "字面（literal）绝对路径" not in pd.sys_decompose("planner-protocol@1")


def test_non_interface_objective_requirements_are_covered_again():
    """F5b 的插入曾把「非接口类固定要求」的覆盖循环挤出函数体（不可达死代码）。

    该缺陷在 canonical 链路里因 objective 恒空（F4）而无声，一旦 F4 激活就会静默失效。
    这里钉住复原后的语义：**任何任务**覆盖即可，未覆盖必须产 issue。
    """
    obj = ("实现正式 CLI 并保证 AUTO_APPLY_TO_SOURCE=false、交付自动化测试、无回归；"
           "--help 返回 0；source 不存在时非零退出。")
    bare = [{"task_id": "T7", "objective": "实现 client 库的序列化",
             "deliverables": ["src/client.py"], "evidence": ["python -m src.client --dry-run"]}]
    got = {i["requirement"] for i in pd.check_objective_coverage(bare, obj)}
    assert {"REQ_AUTO_APPLY_FALSE", "REQ_AUTOMATED_TESTS", "REQ_NO_REGRESSION"} <= got, got
    assert all(i["kind"] == pd.OBJECTIVE_REQUIREMENT_UNCOVERED
               for i in pd.check_objective_coverage(bare, obj))

    covered = [{"task_id": "T7", "objective": "实现正式 CLI：AUTO_APPLY_TO_SOURCE=false",
                "deliverables": ["src/cli.py"], "acceptance": "交付自动化测试且无回归",
                "evidence": ["python -m src.cli --help", "python -m pytest tests/ -q",
                             "python -m src.cli --objective ship-a-real-feature "
                             "--source-project-path . --run-root C:\\cobid-runs\\positive-1 "
                             "--run-id run-001",
                             'findstr /c:"run_autonomous_project" src\\cli.py',
                             {"command": "python -m src.cli --objective x "
                                         "--source-project-path %TEMP%\\cobid_missing_src "
                                         "--run-root C:\\cobid-runs\\neg-1 --run-id run-001",
                              "expect_exit": "nonzero"}]}]
    assert pd.check_objective_coverage(covered, obj) == []
