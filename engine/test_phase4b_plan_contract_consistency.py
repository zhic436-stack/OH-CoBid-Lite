"""P4B：**计划契约自洽性**——按提示词要求手写的"理想计划"必须通过全部计划期门禁（provider-free）。

来源（F10，真实缺陷类）：`SYS_DECOMPOSE_V2` 的【正向证据 objective 硬契约】给出的**范例**
是 `--objective "为 Project Runner 实现正式 CLI 并增加自动化测试"`，而
【验收-资源一致性硬契约】的判据 `check_acceptance_resources` 对
<acceptance + deliverables + 全部 evidence> 做**纯文本**词族匹配（`测试`/`test`/`pytest`）
⇒ 证据命令行里 `--objective "<真实目标>"` 的**引号内文本也参与判定**。
于是一个**完全遵守提示词**的计划（真实目标里含"测试"，而 CLI 任务的 resources 只有 `src/`）
会被计划期判 `ACCEPTANCE_RESOURCE_GAP` ⇒ 白烧一轮有界重规划（provider 调用稀缺时是真实成本）。
这与 F7（提示词范例 `%TEMP%` 与判据字面定位互相矛盾）同属**提示词↔门禁自相矛盾**类缺陷：
**可满足但不自洽** —— 修法是提示词写清触发面（声明 `tests/` 只是授权上界），
**不放松任何门禁、不改接受期判据**。

本文件机械钉住四件事：
1) 遵守提示词的真实 DAG 计划（T1 交付 CLI / T2 测试 / T3 回归）在**全部 9 个计划期检查**下 0 issue；
2) 该结论在 objective 为空（canonical 链路实况，provenance F4）与 objective 非空（F4 激活后）下都成立；
3) F10 的触发面被如实记录（少声明测试资源 ⇒ 恰好 1 条 ACCEPTANCE_RESOURCE_GAP），且提示词已写明；
4) 接线证据 `findstr /c:"run_autonomous_project" <CLI 文件>` 同时满足
   F5b 的常开检查与 objective 覆盖里的 `REQ_CANONICAL_CALL_PATH`（两条路径不再互相打架）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import planner_dispatch as pd                                            # noqa: E402
from planner_dispatch import (CLI_ENTRY_PATH_INCONSISTENT,
                              EVIDENCE_NESTED_LIFECYCLE_FORBIDDEN,
                              EVIDENCE_POLARITY_UNSATISFIABLE,
                              EVIDENCE_NEGATIVE_NOT_STRUCTURAL,
                              EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED,   # noqa: E402
                              EVIDENCE_SOURCE_NOT_READABLE,
                              REPLAN_FIXABLE_KINDS,
                              SYS_DECOMPOSE_V2,
                              _objective_gate_issues,
                              check_evidence_objective_wallclock,
                              check_cli_entry_consistency,
                              check_evidence_source_readable,
                              check_negative_evidence_structural,
                              check_nested_lifecycle_evidence,
                              check_removal_evidence_polarity,
                              replan_fixable)

# r175 的真实 objective（逐字取自 _fire_r175.py：这是在本链路里被真正要求的那个目标）
OBJ = ("在隔离的 CoBid-Desk workspace 中，为 Project Runner 实现正式 CLI："
       "支持 --objective / --source-project-path / --run-root / --run-id；--help 返回 0；"
       "source 不存在时非零退出并给出明确错误；复用已有 ProjectRunner 与 canonical composition；"
       "AUTO_APPLY_TO_SOURCE=false；增加自动化测试；不得复制 Orchestrator/ReviewGate/terminal "
       "authority；不得破坏现有 regression。")

# 完全按提示词契约写的证据三条（正向 / 接线 / 显式负例）
_POS = ("python -m src.cli --objective \"为 Project Runner 实现正式 CLI 并增加自动化测试\" "
        "--source-project-path %TEMP%\\cobid_cli_positive_src "
        "--run-root C:\\cobid-runs\\positive-1 --run-id run-001")
_WIRE = 'findstr /c:"run_autonomous_project" src\\cli.py'
_NEG = {"command": ("python -m src.cli --objective \"为 Project Runner 实现正式 CLI\" "
                    "--source-project-path %TEMP%\\cobid_missing_src "
                    "--run-root %TEMP%\\cobid_cli_negative_runs --run-id run-001"),
        "expect_exit": "nonzero"}

# F13：四 flag 证据的 --objective 必须是"接线冒烟"小目标（不得复用交付目标，否则嵌套
# canonical lifecycle 撞接受期 300s 墙钟）。实测：冒烟目标 + steps=1 ⇒ 128.7s（VDC 段 50s）。
# F18：计划证据必须用**快证据**。四 flag 调用会同步跑完整轮嵌套 canonical lifecycle
# （实测 128.7s–10min），装不进冻结预验收的 300s 墙钟；端到端四 flag 由 R7 自己的闭包探测
# （_closure_final.py，1200s）证明。
_HELP_EV = "python -m src.cli --help"

_POS_SMOKE = ("python -m src.cli --objective \"创建一个 README.md 占位文件\" "
              "--source-project-path . "
              "--run-root C:\\cobid-runs\\positive-1 --run-id run-001")

# F10 触发面专用（F13 之后它们**不再是**合规的正向证据：--objective 引用了交付目标）
_POS_DELIVERY_OBJ = ("python -m src.cli --objective \"为 Project Runner 实现正式 CLI 并增加自动化测试\" "
                     "--source-project-path . "
                     "--run-root C:\\cobid-runs\\positive-1 --run-id run-001")
_POS_NO_TEST_WORD = ("python -m src.cli --objective \"为 Project Runner 实现正式 CLI 并交付可用的入口\" "
                     "--source-project-path . "
                     "--run-root C:\\cobid-runs\\positive-1 --run-id run-001")

# 提示词要求的"项目外 + 字面"run_root（F7）；--source-project-path 不受字面限制
_RUN_ROOT_LITERAL = "C:\\cobid-runs\\positive-1"


def _cli_task(test_resource=True):
    rsrc = ["src/", "pyproject.toml"] + (["tests/"] if test_resource else [])
    return {
        "task_id": "T1",
        "objective": ("为 Project Runner 交付正式 CLI 入口，把四个 flag 原样转发给 canonical "
                      "组合根 run_autonomous_project"),
        "acceptance": ("--help 返回 0 且暴露 --objective/--source-project-path/--run-root/--run-id；"
                       "source 不存在时非零退出；AUTO_APPLY_TO_SOURCE=false"),
        "deliverables": ["src/cli.py", "pyproject.toml"],
        "affected_resources": rsrc,
        "plan_refs": ["实现正式 CLI 入口并接线到既有 canonical 组合根",
                      "source 不存在时必须 fail-closed 非零退出",
                      "调用组合根时显式传 steps=1（硬上限 3）"],
        "evidence": [_HELP_EV, _WIRE, _NEG],
    }


def _ideal_plan(test_resource=True):
    return [
        _cli_task(test_resource),
        {"task_id": "T2",
         "objective": "为 CLI 增加自动化测试",
         "acceptance": "pytest 覆盖 --help / 正向调用 / 负例三条路径",
         "deliverables": ["tests/test_cli_entry.py"],
         "affected_resources": ["tests/"],
         "plan_refs": ["实现正式 CLI 入口并接线到既有 canonical 组合根"],
         "evidence": ["python -m pytest tests/test_cli_entry.py -q"]},
        {"task_id": "T3",
         "objective": "回归验证既有测试集不退化",
         "acceptance": "全量 pytest 0 failed（无 --ignore、无 skip）",
         "deliverables": ["tests/test_cli_entry.py"],
         "affected_resources": ["tests/"],
         "plan_refs": ["不得破坏现有 regression"],
         "evidence": ["python -m pytest -q -p no:cacheprovider"]},
    ]


def _all_plan_time_issues(tasks, objective):
    """canonical 链路真正会跑的计划期纯校验器（不含需要 doc/ledger 的 validate_all）。"""
    out = []
    out += pd.check_resource_intents(tasks)
    out += pd.check_evidence_commands(tasks)
    out += pd.check_acceptance_resources(tasks)
    out += pd.check_evidence_run_root(tasks)
    out += pd.check_negative_evidence_declared(tasks)
    out += pd.check_evidence_objective(tasks)
    out += pd.check_evidence_objective_flags(tasks)
    out += pd.check_canonical_wiring_evidence(tasks)
    out += pd._objective_gate_issues(tasks, objective)
    return out


# ---------------------------------------------------------------- 1) 可满足性

def test_prompt_compliant_plan_passes_every_plan_time_check():
    issues = _all_plan_time_issues(_ideal_plan(), OBJ)
    assert issues == [], issues


def test_satisfiability_holds_with_and_without_objective():
    """objective 为空 = canonical 链路实况（F4）；非空 = F4 激活后。两者都必须接受合规计划。"""
    plan = _ideal_plan()
    assert pd._objective_gate_issues(plan, "") == []
    assert pd._objective_gate_issues(plan, OBJ) == []
    # 空 objective 只关掉"由 objective 推导"的那部分，常开的接线检查独立生效
    no_wire = [dict(t) for t in plan]
    no_wire[0] = dict(no_wire[0], evidence=[_HELP_EV, _NEG])
    assert [i["requirement"] for i in pd._objective_gate_issues(no_wire, "")] == \
        ["REQ_CANONICAL_CALL_PATH"]
    assert [i["requirement"] for i in pd._objective_gate_issues(no_wire, OBJ)] == \
        ["REQ_CANONICAL_CALL_PATH"]      # 统一入口按 (kind, requirement, task_id) 去重


# ---------------------------------------------------------------- 2) F10 触发面

def test_quoted_objective_text_triggers_the_resource_consistency_gate():
    """F10 机制钉住：证据命令行里 `--objective "<真实目标>"` 的引号内文本参与文本匹配。

    真实目标含"自动化测试"⇒ 该任务的 resources 若不声明测试路径，就会被判
    ACCEPTANCE_RESOURCE_GAP（可修类别 ⇒ 白烧一轮有界重规划）。

    F13 之后**合规**的正向证据必须写接线冒烟小目标，所以这里显式构造一条"引用了交付
    目标"的证据来钉住该触发面（它同时会被 F13 的墙钟判据拒绝 —— 两面都要钉住）。
    """
    t0 = _cli_task(test_resource=False)
    t0["evidence"] = [_POS_DELIVERY_OBJ, _WIRE, _NEG]
    iss = pd.check_acceptance_resources([t0])
    assert [i["kind"] for i in iss] == [pd.ACCEPTANCE_RESOURCE_GAP]
    assert iss[0]["task_id"] == "T1"
    assert pd.replan_fixable(iss)                     # 会被回灌给 decomposer 修计划
    # 去掉引号内的"测试"字样后同一个任务不再触发（证明触发面确实是被引用的目标文本）
    t = _cli_task(test_resource=False)
    t["evidence"] = [_POS_NO_TEST_WORD, _WIRE, _NEG]
    assert pd.check_acceptance_resources([t]) == []
    # 修法方向可满足：声明 tests/（授权上界）⇒ 0 issue
    assert pd.check_acceptance_resources(_ideal_plan(test_resource=True)) == []


def test_prompt_documents_the_trigger_and_the_safe_writing():
    p = pd.sys_decompose("planner-protocol@2")
    assert "引号内文本也参与判定" in p
    assert "ACCEPTANCE_RESOURCE_GAP" in p
    assert "授权上界" in p                              # 明确"声明路径 ≠ 必须写测试"
    assert "affected_resources" in p
    # 冻结回放契约 @1 不受影响
    assert "引号内文本也参与判定" not in pd.sys_decompose("planner-protocol@1")


# ---------------------------------------------------------------- 3) F5b 与 objective 覆盖一致

def test_wiring_evidence_satisfies_both_paths():
    """接线证据（F5b 常开检查）与 REQ_CANONICAL_CALL_PATH（objective 覆盖）判定必须一致。"""
    plan = _ideal_plan()
    assert pd.check_canonical_wiring_evidence(plan) == []
    assert pd.check_objective_coverage(plan, OBJ) == []
    # 合法接线证据在计划期白名单内（cmd.exe 方言），且不含 --run-root ⇒ 不触发 CLI 调用类附加判据
    assert pd.check_evidence_commands(plan) == []
    assert "--run-root" not in _WIRE


def test_run_root_literal_shape_is_the_one_the_prompt_recommends():
    """提示词推荐的字面范例必须恰好是门禁接受的形状（避免 F7 那类"范例被自己拒绝"）。"""
    p = pd.sys_decompose("planner-protocol@2")
    assert _RUN_ROOT_LITERAL in p
    assert pd.check_evidence_run_root(_ideal_plan()) == []


# ---------------------------------------------------------------- 4) F10b 负例 objective 长度

def _neg_only(objective_literal):
    return [{"task_id": "T1", "objective": "交付 CLI", "deliverables": ["src/cli.py"],
             "affected_resources": ["src/"],
             "evidence": [{"command": (
                 'python -m src.cli --objective %s '
                 '--source-project-path %%TEMP%%\\cobid_missing_src '
                 '--run-root %%TEMP%%\\cobid_cli_negative_runs --run-id run-001'
                 % objective_literal), "expect_exit": "nonzero"}]}]


def test_negative_evidence_objective_is_also_length_checked():
    """F10b：`check_evidence_objective` **对负例不豁免**（与 `check_evidence_run_root` 不同）。

    提示词原文只把"≥12 字真实目标"写成**正向**证据的要求，于是按提示词办事的计划若在负例里
    图省事写 `--objective cli`，就会被计划期判 EVIDENCE_OBJECTIVE_TOO_SHORT ⇒ 白烧一轮
    有界重规划。两条检查的豁免语义不同，必须分别钉住（避免再次"提示词说的"≠"门禁要的"）。
    """
    short = pd.check_evidence_objective(_neg_only('"cli"'))
    assert [i["kind"] for i in short] == [pd.EVIDENCE_OBJECTIVE_TOO_SHORT]
    assert short[0]["task_id"] == "T1"
    assert pd.replan_fixable(short)
    # 修法方向可满足：负例也写真实目标 ⇒ 0 issue
    assert pd.check_evidence_objective(_neg_only('"cli 缺少 source 时应非零退出"')) == []
    # run_root 检查对**声明负例**豁免（F7 的边界）—— 同一条证据两条检查语义相反，钉住不回归
    assert pd.check_evidence_run_root(_neg_only('"cli"')) == []


def test_prompt_documents_the_negative_objective_requirement():
    p = pd.sys_decompose("planner-protocol@2")
    assert "负例同样受检" in p
    assert "不豁免" in p
    assert "负例同样受检" not in pd.sys_decompose("planner-protocol@1")


# ---------------------------------------------------------------- 5) 负例不得冒充正向覆盖

# 声明为负例、但命令文本里**不含**任何负例标记词（missing/nonexistent/…）
_NEG_NO_MARKER = {"command": ('python -m src.cli --objective "为 Project Runner 实现正式 CLI" '
                              '--source-project-path C:\\cobid-absent-src '
                              '--run-root C:\\cobid-runs\\neg-1 --run-id run-001'),
                  "expect_exit": "nonzero"}


def test_declared_negative_cannot_cover_the_positive_reuse_requirement():
    """F18 后：委派覆盖 = 任务**正向**证据里出现 canonical 组合根符号；声明的负例不得充数。

    F10c/R91 的原始意图原样保留：负例识别必须看 `expect_exit`（显式声明），不能只看命令文本里
    有没有 missing 字样。F18 把 `REQ_REUSE_PROJECTRUNNER` 整体委派给这条 always-on 判据
    （端到端四 flag 由闭包自己的 R7 探测承担），所以期望 id 变成 `REQ_CANONICAL_CALL_PATH`。
    """
    t = {"task_id": "T1",
         "objective": ("为 Project Runner 交付 CLI：支持 --objective / --source-project-path / "
                       "--run-root / --run-id，--help 返回 0"),
         "deliverables": ["src/cli.py"], "affected_resources": ["src/", "tests/"],
         # 符号**只**出现在一条显式负例里 ⇒ 不得充当正向接线覆盖（R91）
         "evidence": [{"command": 'findstr /c:"run_autonomous_project" src\\cli.py',
                       "expect_exit": "nonzero"}]}
    reqs = [i["requirement"] for i in pd.check_objective_coverage([t], OBJ)]
    assert "REQ_CANONICAL_CALL_PATH" in reqs, reqs
    # 补一条真正的正向接线证据即满足（该要求确实可满足，不是死门）
    t2 = dict(t, evidence=[_WIRE])
    assert "REQ_CANONICAL_CALL_PATH" not in [
        i["requirement"] for i in pd.check_objective_coverage([t2], OBJ)]
    # 计划期其它检查不接受"只有负例 + 接线证据"的 CLI 任务（objective 长度仍受检）
    assert pd.check_evidence_objective([t2]) == []


# ============================================================================
# F12：正向证据的 --source-project-path 必须"此刻就存在"（计划期判据）
#   机械来源：r175 真实生命周期（2026-10-04 15:37:50）预验收逐字结果 —— 正向与负例两条证据
#   的唯一差别是路径里多一个 `missing`，却一条要求 exit 0、一条要求 exit != 0。
# ============================================================================
def _task_with_evidence(evidence, task_id="T1"):
    return {"task_id": task_id,
            "objective": "交付接线到 canonical 组合根 run_autonomous_project 的正式 CLI 并注册 console script",
            "deliverables": ["src/cli.py", "tests/"],
            "affected_resources": ["src/cli.py", "tests/"],
            "dependencies": [],
            "required_capabilities": ["coding"],
            "required_tools": ["tools"],
            "plan_refs": ["from project_pipeline import run_autonomous_project",
                          "run_autonomous_project(objective=..., source_project_path=..., run_root=..., run_id=...)"],
            "evidence": evidence}


def _r175_live_evidence():
    """r175 真实 T1 计划的四条证据（逐字，仅 objective 文本作等价简写）。"""
    obj = "\u4e3aProjectRunner\u5b9e\u73b0\u6b63\u5f0fCLI\u5e76\u589e\u52a0\u81ea\u52a8\u5316\u6d4b\u8bd5"
    return [
        {"command": 'findstr /c:"run_autonomous_project" src\\cli.py'},
        {"command": ("python -m src.cli --objective " + obj +
                     " --source-project-path %TEMP%\\cobid_src"
                     " --run-root C:\\cobid-runs\\positive-1 --run-id r1")},
        {"command": ("python -m src.cli --objective " + obj +
                     " --source-project-path %TEMP%\\cobid_missing_src"
                     " --run-root C:\\cobid-runs\\negative-1 --run-id r1"),
         "expect_exit": "nonzero"},
        {"command": "python -m pytest tests/ -q"},
    ]


def test_r175_live_plan_positive_source_is_rejected():
    """r175 真实计划形状：正向证据的 --source-project-path 指向一个**不存在**的目录
    （r175 当时 `%TEMP%\\cobid_src` 确实不存在）⇒ 必须被 EVIDENCE_SOURCE_NOT_READABLE 挡住。

    这里用固定名字而不复用 r175 当年的字面值：那台机器上该目录后来真被 r175 的修复轮创建过，
    断言必须与文件系统现状无关（同样原因，F12 的判据本身只看"此刻是否存在"）。
    """
    ev = [
        {"command": 'findstr /c:"run_autonomous_project" src\\cli.py'},
        {"command": ('python -m src.cli --objective "\\u6b63\\u5f0f CLI \\u7aef\\u5230\\u7aef\\u59d4\\u6d3e\\u9a8c\\u8bc1" '
                     '--source-project-path %TEMP%\\cobid_absent_src_f12probe '
                     '--run-root C:\\cobid-runs\\positive-1 --run-id r1')},
    ]
    tasks = [_task_with_evidence(ev)]
    issues = check_evidence_source_readable(tasks)
    assert len(issues) == 1, issues
    assert issues[0]["kind"] == EVIDENCE_SOURCE_NOT_READABLE
    assert issues[0]["task_id"] == "T1"
    # 该判据必须独立于 objective 生效（F4：canonical result.json 不带 objective）
    assert len([i for i in _objective_gate_issues(tasks, "")
                if i["kind"] == EVIDENCE_SOURCE_NOT_READABLE]) == 1


def test_declared_negative_source_may_be_nonexistent():
    """负例（expect_exit: nonzero / 路径含 missing 标记）豁免：负例正是要一个不存在的目录。"""
    tasks = [_task_with_evidence([
        {"command": 'python -m src.cli --objective <\u771f\u76ee\u6807> '
                    '--source-project-path %TEMP%\\cobid_missing_src '
                    '--run-root C:\\cobid-runs\\negative-1 --run-id r1',
         "expect_exit": "nonzero"}])]
    assert check_evidence_source_readable(tasks) == []


def test_isolated_workspace_self_is_accepted():
    """`.`（隔离 workspace 自身）是提示词推荐写法 ⇒ 0 issue（接受期证据以 cwd=workspace 执行）。"""
    tasks = [_task_with_evidence([
        {"command": 'python -m src.cli --objective <\u771f\u76ee\u6807> '
                    '--source-project-path . --run-root C:\\cobid-runs\\positive-1 --run-id r1'}])]
    assert check_evidence_source_readable(tasks) == []


def test_existing_absolute_source_is_accepted(tmp_path):
    tasks = [_task_with_evidence([
        {"command": 'python -m src.cli --objective <\u771f\u76ee\u6807> '
                    '--source-project-path "%s" --run-root C:\\cobid-runs\\positive-1 --run-id r1'
                    % tmp_path}])]
    assert check_evidence_source_readable(tasks) == []


def test_source_gate_is_replan_fixable():
    assert "EVIDENCE_SOURCE_NOT_READABLE" in REPLAN_FIXABLE_KINDS
    assert replan_fixable([{"kind": EVIDENCE_SOURCE_NOT_READABLE, "task_id": "T1"}])


def test_prompt_no_longer_teaches_a_nonexistent_positive_source():
    p = SYS_DECOMPOSE_V2
    assert "\u4f18\u5148\u5728 %TEMP% \u4e0b\u81ea\u5efa\u4e00\u4e2a\u76ee\u5f55" not in p
    assert "EVIDENCE_SOURCE_NOT_READABLE" in p
    assert "`--source-project-path .`" in p


# ---------------------------------------------------------------- F13 证据 objective 与墙钟相容

def test_r175_live_objective_is_not_wallclock_bounded():
    """r175 实况：证据 --objective 逐字复用了交付目标 ⇒ 嵌套 canonical 到 +215s 仍被 300s 砍断。"""
    tasks = [_task_with_evidence(_r175_live_evidence())]
    iss = check_evidence_objective_wallclock(tasks, "")
    assert len(iss) == 1, iss
    assert iss[0]["kind"] == EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED
    assert iss[0]["task_id"] == "T1"
    assert replan_fixable(iss)                     # 允许有界重规划修复，不新增硬门


def test_smoke_objective_passes_the_wallclock_gate():
    """实测通过的写法（128.7s / VDC 50s）：--objective 用接线冒烟小目标。"""
    tasks = [_task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa\u4e00\u4e2a README.md \u5360\u4f4d\u6587\u4ef6" '
                    '--source-project-path . --run-root C:\\cobid-runs\\positive-1 --run-id r1'}])]
    assert check_evidence_objective_wallclock(tasks, "") == []


def test_declared_negative_objective_is_exempt():
    """负例在 source 不存在时立刻非零退出（不会起嵌套生命周期）⇒ 豁免。"""
    tasks = [_task_with_evidence([
        {"command": 'python -m src.cli --objective "\u4e3aProjectRunner\u5b9e\u73b0\u6b63\u5f0fCLI" '
                    '--source-project-path %TEMP%\\cobid_missing_src '
                    '--run-root C:\\cobid-runs\\negative-1 --run-id r1',
         "expect_exit": "nonzero"}])]
    assert check_evidence_objective_wallclock(tasks, "") == []


def test_project_goal_reuse_is_rejected_when_known():
    """(b)：计划期能拿到项目目标时，"把项目目标抄进证据"的写法必须被拒。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u4e3a Project Runner \u5b9e\u73b0\u6b63\u5f0f CLI \u5e76\u589e\u52a0\u81ea\u52a8\u5316\u6d4b\u8bd5" '
                    '--source-project-path . --run-root C:\\cobid-runs\\positive-1 --run-id r1'}])
    iss = check_evidence_objective_wallclock(
        [t], "\u4e3a Project Runner \u5b9e\u73b0\u6b63\u5f0f CLI \u5e76\u589e\u52a0\u81ea\u52a8\u5316\u6d4b\u8bd5")
    assert [i["kind"] for i in iss] == [EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED]


def test_delegation_probe_objective_is_accepted_even_if_task_mentions_cli():
    """F13 边界（HUMAN 裁决）：证据 objective 只要是"小而自洽的委派探针"，即使任务目标里也出现
    CLI / canonical / 组合根字样，也**不得**被误判 —— (b) 只比对项目目标，不与任务目标做文本重叠。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa README.md \u5360\u4f4d\u6587\u4ef6\u4ee5\u9a8c\u8bc1 CLI \u5df2\u628a\u56db\u4e2a\u53c2\u6570\u8f6c\u53d1\u7ed9 canonical \u7ec4\u5408\u6839" '
                    '--source-project-path . --run-root C:\\cobid-runs\\positive-1 --run-id r1'}])
    t["objective"] = ("\u4ea4\u4ed8\u63a5\u7ebf\u5230 canonical \u7ec4\u5408\u6839 run_autonomous_project "
                      "\u7684\u6b63\u5f0f CLI \u5e76\u6ce8\u518c console script")
    assert check_evidence_objective_wallclock([t], "") == []
def test_prompt_documents_the_delegation_probe_contract():
    p = SYS_DECOMPOSE_V2
    assert "EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED" in p
    assert "128.7" in p and "+215" in p          # 实测数字留在提示词里（可审计）
    assert "delegation probe" in p               # HUMAN 的 framing 必须留在契约里
    assert "steps=1" not in p                    # 不得把 steps 硬编码写进契约
    assert "\u6d4b\u8bd5\u4e13\u7528\u7684\u6b65\u6570\u6377\u5f84" in p   # 提示词里有 markdown ** 记号
def test_replan_example_no_longer_teaches_a_delivery_objective():
    """F13 根因钉住：范例里那个交付目标常量不得再出现（r175 的证据逐字抄了它）。"""
    src = open(pd.__file__, encoding="utf-8").read()
    assert "_obj_ok = " not in src
    assert '_smoke_ok = "\u521b\u5efa\u4e00\u4e2a README.md \u5360\u4f4d\u6587\u4ef6"' in src
    assert "EVIDENCE_OBJECTIVE_NOT_WALLCLOCK_BOUNDED" in src

# ---------------------------------------------------------------- F14 CLI 入口路径（闭包可见性）

def test_cli_entry_outside_frozen_probe_paths_is_rejected():
    """r176 实况：交付 project_runner/cli.py、证据却调 python -m src.cli ⇒ 计划期必须拦下。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa\u4e00\u4e2a README.md \u5360\u4f4d\u6587\u4ef6" '
                    '--source-project-path . --run-root C:\\cobid-runs\\positive-1 --run-id r1'}])
    t["deliverables"] = ["project_runner/cli.py"]
    t["affected_resources"] = ["project_runner/cli.py", "tests/"]
    iss = check_cli_entry_consistency([t])
    assert [i["kind"] for i in iss] == [CLI_ENTRY_PATH_INCONSISTENT]
    assert replan_fixable(iss)


def test_cli_entry_matching_frozen_probe_path_is_accepted():
    """交付 src/cli.py + 证据 `-m src.cli` ⇒ 0 issue（这是冻结闭包能看见的形状）。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa\u4e00\u4e2a README.md \u5360\u4f4d\u6587\u4ef6" '
                    '--source-project-path . --run-root C:\\cobid-runs\\positive-1 --run-id r1'}])
    assert t["deliverables"] == ["src/cli.py", "tests/"]
    assert check_cli_entry_consistency([t]) == []


def test_cli_entry_evidence_mismatch_is_rejected():
    """交付 src/cli.py 但证据调 `-m project_runner.cli` ⇒ 入口不一致，必须拦下。"""
    t = _task_with_evidence([
        {"command": 'python -m project_runner.cli --objective "\u521b\u5efa README.md \u5360\u4f4d\u6587\u4ef6" '
                    '--source-project-path . --run-root C:\\cobid-runs\\positive-1 --run-id r1'}])
    iss = check_cli_entry_consistency([t])
    assert [i["kind"] for i in iss] == [CLI_ENTRY_PATH_INCONSISTENT]


def test_prompt_documents_the_cli_entry_path_contract():
    p = SYS_DECOMPOSE_V2
    assert "CLI_ENTRY_PATH_INCONSISTENT" in p
    assert "src/cli.py" in p
    assert "project_runner/cli.py" in p          # 点名禁止的包内路径


def test_cli_test_files_are_not_mistaken_for_the_cli_entry():
    """r178 干跑实况：任务声明 `tests/test_cli.py`（测试文件）被误当成 CLI 入口 ⇒ 合规计划被
    连续拒绝、烧光 5 次重规划后 DISPATCH_INVALID。入口判据必须忽略 test 路径。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa README.md \u5360\u4f4d\u6587\u4ef6" '
                    '--source-project-path . --run-root C:\\cobid-runs\\positive-1 --run-id r1'}])
    t["deliverables"] = ["tests/test_cli.py"]
    t["affected_resources"] = ["tests/"]
    assert check_cli_entry_consistency([t]) == []
    # 同一任务若额外声明真正的入口且与证据一致，也不得误伤
    t2 = _task_with_evidence(t["evidence"])
    assert check_cli_entry_consistency([t2]) == []


def test_diagnostic_output_cannot_abort_the_lifecycle():
    """r177 实况：`dispatch` 打印一条含 `⇒`（U+21D2）的计划期 issue detail 时，GBK stdout 抛
    `UnicodeEncodeError: 'gbk' codec can't encode character '\\u21d2'` ⇒ 整轮 lifecycle 被一条
    日志打死（pipeline-finalization.json = EXCEPTION_PATH）。诊断输出必须容错。
    """
    src = open(pd.__file__, encoding="utf-8").read()
    assert '_stream.reconfigure(errors="replace")' in src
    # 该守卫必须真的生效：不可编码字符要被替换，而不是抛异常
    import sys as _sys
    try:
        _sys.stdout.write("\u21d2\n")
        _sys.stdout.flush()
    except UnicodeEncodeError as exc:                         # pragma: no cover
        raise AssertionError("stdout 仍会对不可编码字符抛异常: %s" % exc)

# ---------------------------------------------------------------- F16 负例必须结构性可失败

def test_nonstructural_negative_evidence_is_rejected():
    """r178 实况：`--source-project-path .` + expect_exit=nonzero ⇒ 无失败点、永不可满足，必须拦下。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa README.md \u5360\u4f4d\u6587\u4ef6" '
                    '--source-project-path . --run-root C:\\cobid-runs\negative-2 --run-id r3',
         "expect_exit": "nonzero"}])
    iss = check_negative_evidence_structural([t])
    assert [i["kind"] for i in iss] == [EVIDENCE_NEGATIVE_NOT_STRUCTURAL]
    assert replan_fixable(iss)


def test_structural_negative_with_missing_source_is_accepted():
    """合法负例形状：source 指向此刻不存在的目录（对应"source 不存在 ⇒ 非零退出"）。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa README.md \u5360\u4f4d\u6587\u4ef6" '
                    '--source-project-path %TEMP%\\cobid_absent_neg_probe '
                    '--run-root C:\\cobid-runs\negative-1 --run-id r2',
         "expect_exit": "nonzero"}])
    assert check_negative_evidence_structural([t]) == []


def test_negative_missing_a_flag_is_not_probed():
    """缺 flag 的负例（结构性失败本来就成立）不受本判据约束 —— 刻意留出的合法空间。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa README.md \u5360\u4f4d\u6587\u4ef6" '
                    '--source-project-path . --run-root C:\\cobid-runs\negative-3',
         "expect_exit": "nonzero"}])
    assert check_negative_evidence_structural([t]) == []


def test_prompt_documents_the_structural_negative_contract():
    p = SYS_DECOMPOSE_V2
    assert "EVIDENCE_NEGATIVE_NOT_STRUCTURAL" in p
    assert "\u7ed3\u6784\u6027" in p
    assert "\u53ea\u7559\u4e00\u6761" in p

# ---------------------------------------------------------------- F17 剔除类证据的极性

def test_removal_task_with_positive_findstr_is_rejected():
    """r180 T3 实况：目标要"剔除 Orchestrator"，证据却默认期望 findstr 成功（= 要求它存在）⇒ 不可满足。"""
    t = _task_with_evidence([
        'findstr /c:"Orchestrator" src\\cli.py',
        'findstr /c:"ReviewGate" src\\cli.py'])
    t["objective"] = "改写 cli.py docstring/注释以\u5254\u9664 Orchestrator\u3001ReviewGate\u3001terminal authority \u7b49\u9010\u5b57 token"
    iss = check_removal_evidence_polarity([t])
    assert [i["kind"] for i in iss] == [EVIDENCE_POLARITY_UNSATISFIABLE,
                                        EVIDENCE_POLARITY_UNSATISFIABLE]
    assert replan_fixable(iss)


def test_removal_task_with_declared_negative_is_accepted():
    """修法方向可满足：同一查找写成 `expect_exit: nonzero`（或改用 pytest 正例）即 0 issue。"""
    t = _task_with_evidence([
        {"command": 'findstr /c:"Orchestrator" src\\cli.py', "expect_exit": "nonzero"},
        "python -m pytest tests/test_cli_no_authority_tokens.py -q"])
    t["objective"] = "\u5254\u9664 Orchestrator \u9010\u5b57 token"
    assert check_removal_evidence_polarity([t]) == []


def test_positive_wiring_findstr_is_not_flagged():
    """查找**应当保留**的 token（T1 的接线证据）不得被误伤 —— 目标里没有删除语义词。"""
    t = _task_with_evidence(['findstr /c:"run_autonomous_project" src\\cli.py'])
    assert check_removal_evidence_polarity([t]) == []


def test_prompt_documents_the_polarity_contract():
    p = SYS_DECOMPOSE_V2
    assert "EVIDENCE_POLARITY_UNSATISFIABLE" in p
    assert "expect_exit" in p and "\u5254\u9664" in p

# ---------------------------------------------------------------- F18 四 flag 调用不得进计划证据

def test_four_flag_plan_evidence_is_rejected():
    """r181 实况：四 flag 调用进计划证据 ⇒ 300s 预验收必然 TimeoutExpired ⇒ 计划期必须拦下。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa README.md \u5360\u4f4d\u6587\u4ef6" '
                    '--source-project-path . --run-root C:\\cobid-runs\\positive-1 --run-id r1',
         "expect_exit": "zero"}])
    iss = check_nested_lifecycle_evidence([t])
    assert [i["kind"] for i in iss] == [EVIDENCE_NESTED_LIFECYCLE_FORBIDDEN]
    assert replan_fixable(iss)


def test_fast_wiring_and_help_evidence_is_accepted():
    """可满足形状：findstr 查 canonical 符号 + --help ⇒ 0 issue。"""
    t = _task_with_evidence(['findstr /c:"run_autonomous_project" src\\cli.py',
                             'python -m src.cli --help'])
    assert check_nested_lifecycle_evidence([t]) == []


def test_declared_negative_four_flag_is_exempt():
    """负例豁免：F16 已强制其 source 不存在 ⇒ fail-closed 在起嵌套 lifecycle 之前，是快的。"""
    t = _task_with_evidence([
        {"command": 'python -m src.cli --objective "\u521b\u5efa README.md" '
                    '--source-project-path %TEMP%\\cobid_absent_x '
                    '--run-root C:\\cobid-runs\\n --run-id r',
         "expect_exit": "nonzero"}])
    assert check_nested_lifecycle_evidence([t]) == []


def test_prompt_documents_the_nested_lifecycle_ban():
    p = SYS_DECOMPOSE_V2
    assert "EVIDENCE_NESTED_LIFECYCLE_FORBIDDEN" in p
    assert "1200s" in p and "300s" in p

def test_prompt_documents_the_assertion_ownership_contract():
    """F19：断言某文件属性的任务必须被授权改该文件，且实现任务的证据必须证明该符号存在。"""
    p = SYS_DECOMPOSE_V2
    assert "F19" in p
    assert "affected_resources" in p and "ProjectRunner" in p

def test_prompt_documents_the_deliverable_visibility_contract():
    """F20：交付文件的内容必须能被评审看见（证据里要有读取/打印该文件的命令）。"""
    p = SYS_DECOMPOSE_V2
    assert "F20" in p
    assert "python -c" in p and "blocking" in p

def test_prompt_documents_the_delegation_double_contract():
    """F21：委派路径必须在验收内用替身 pytest 真跑（且 import 目标须在 deliverables 内）。"""
    p = SYS_DECOMPOSE_V2
    assert "F21" in p
    assert "monkeypatch" in p and "import 目标" in p

def test_prompt_documents_the_cli_entry_form_contract():
    """F22：CLI 入口只能是模块或包一种形态；包形态必须带 __main__.py。"""
    p = SYS_DECOMPOSE_V2
    assert "F22" in p
    assert "src/cli/__main__.py" in p

def test_prompt_documents_the_coverage_field_contract():
    """F23：分解结果必须带 coverage 字段，把每条 RESOLVED 异议指派给真实 task_id。"""
    p = SYS_DECOMPOSE_V2
    assert "F23" in p and "coverage" in p
    assert "CONSTRAINT_LOST" in p

def test_prompt_documents_static_canonical_call_and_test_location():
    """F24：静态 import + 直接调用 canonical 根；自动化 CLI 测试落在 tests/test_cli.py 或 tests/cli/。"""
    p = SYS_DECOMPOSE_V2
    assert "F24a" in p and "F24b" in p
    assert "静态 import" in p and "顶层" in p and "test_" in p
