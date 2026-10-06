"""OBJECTIVE_COVERAGE_NOT_BOUND 修复（R77：plan 任务全 DONE + canonical SUCCESS，但 objective 的
--objective/--source-project-path/--run-id 从未被任何任务验收覆盖）。

机制（确定性、无 NLP 猜测、@2 生效、@1 零改动）：
  * 从 Human Objective 文本提取**显式接口要求**：`--flag` 令牌 + 固定可判定条目
    （help exit 0 / 不存在 source 非零 / AUTO_APPLY=false / 自动化测试 / 无 regression /
     复用 ProjectRunner / 无第二 terminal authority）。
  * 每个要求在"计划的全部任务文本（acceptance/deliverables/evidence/objective/plan_refs）"
    中必须出现 ⇒ 否则 `OBJECTIVE_REQUIREMENT_UNCOVERED`（blocking，进入有界 re-plan）。
  * 只在 planner-protocol@2 生效；@1/Phase3A 历史行为不变。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "planner_dispatch.py")
s = io.open(P, encoding="utf-8").read()

HELPER = '''

# ---- objective requirement 覆盖绑定（OBJECTIVE_REQUIREMENT_UNCOVERED） ----

OBJECTIVE_REQUIREMENT_UNCOVERED = "OBJECTIVE_REQUIREMENT_UNCOVERED"

_FIXED_REQS = (
    ("REQ_HELP_EXIT0", ("--help", "help"), ("exit 0", "返回 0", "退出码为 0", "help")),
    ("REQ_MISSING_SOURCE_FAILCLOSED", ("不存在", "nonexistent", "missing"),
     ("非零", "nonzero", "non-zero", "fail", "错误")),
    ("REQ_AUTO_APPLY_FALSE", ("auto_apply", "auto apply", "自动 apply"),
     ("false", "关闭", "不自动")),
    ("REQ_AUTOMATED_TESTS", ("测试", "test"), ("test", "测试")),
    ("REQ_NO_REGRESSION", ("regression", "回归"), ("regression", "回归", "pytest")),
    ("REQ_REUSE_PROJECTRUNNER", ("projectrunner", "project_runner", "project runner"),
     ("project_runner", "projectrunner", "run_project")),
)


def objective_requirements(objective_text):
    """提取显式接口要求（flag 令牌 + 固定条目）。确定性。"""
    import re as _re
    t = str(objective_text or "")
    low = t.lower()
    reqs = []
    for flag in sorted(set(_re.findall(r"--[a-z0-9][a-z0-9-]+", low))):
        reqs.append(("REQ_FLAG" + flag, flag))
    for rid, triggers, _need in _FIXED_REQS:
        if any(k in low for k in triggers):
            reqs.append((rid, triggers[0]))
    return reqs


def check_objective_coverage(tasks, objective_text):
    """每个 objective requirement 必须被某个任务的文本覆盖（accepted 判据层）。"""
    if not objective_text:
        return []
    blob = " ".join(
        " ".join([str(t.get(k) or "") for k in
                  ("objective", "acceptance", "deliverables", "resources", "plan_refs")]
                 + [str(e) for e in (t.get("evidence") or [])]).lower()
        for t in (tasks or []))
    issues = []
    for rid, token in objective_requirements(objective_text):
        if rid == "REQ_HELP_EXIT0":
            ok = ("--help" in blob or "help" in blob)
        elif rid == "REQ_MISSING_SOURCE_FAILCLOSED":
            ok = any(k in blob for k in ("不存在", "nonexistent", "missing", "非零", "nonzero"))
        elif rid == "REQ_AUTO_APPLY_FALSE":
            ok = "auto_apply" in blob or "auto apply" in blob
        elif rid == "REQ_AUTOMATED_TESTS":
            ok = "test" in blob or "测试" in blob
        elif rid == "REQ_NO_REGRESSION":
            ok = any(k in blob for k in ("regression", "回归", "pytest"))
        elif rid == "REQ_REUSE_PROJECTRUNNER":
            ok = any(k in blob for k in ("project_runner", "projectrunner", "run_project"))
        else:
            ok = token in blob
        if not ok:
            issues.append({"kind": OBJECTIVE_REQUIREMENT_UNCOVERED, "requirement": rid,
                           "detail": ("objective 的显式要求 %s 未被任何任务覆盖："
                                      "请在某个任务的 acceptance/evidence 中显式覆盖它"
                                      "（例如 `--help` 返回 0、`--objective`/`--source-project-path`/"
                                      "`--run-id` 被解析、source 不存在时非零）" % rid)})
    return issues
'''

if "def check_objective_coverage" not in s:
    s = s.rstrip("\n") + HELPER

# 在 dispatch 内：两处 validate_all 之后追加 objective 覆盖检查
old1 = "    v = validate_all(tasks, coverage, scheme, doc, ledger, worker_role=worker_role)"
assert s.count(old1) == 1, "validate1 anchor"
s = s.replace(old1, "    _obj_text = str(lock_result.get(\"objective\") or \"\")\n"
                    "    v = validate_all(tasks, coverage, scheme, doc, ledger, worker_role=worker_role)\n"
                    "    if planner_protocol_version() == PLANNER_PROTOCOL_V2:\n"
                    "        v[\"issues\"].extend(check_objective_coverage(tasks, _obj_text))", 1)

old2 = "        v2 = validate_all(_tasks2, _cov2, scheme, doc, ledger, worker_role=worker_role)"
assert s.count(old2) == 1, "validate2 anchor"
s = s.replace(old2, old2 + "\n        if planner_protocol_version() == PLANNER_PROTOCOL_V2:\n"
                           "            v2[\"issues\"].extend(check_objective_coverage(_tasks2, _obj_text))", 1)

ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] objective coverage binding; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import planner_dispatch as pd

OBJ = ("在隔离的 CoBid-Desk workspace 中，为 Project Runner 实现正式 CLI：支持 --objective / "
       "--source-project-path / --run-root / --run-id；--help 返回 0；source 不存在时非零退出并"
       "给出明确错误；复用已有 ProjectRunner；AUTO_APPLY_TO_SOURCE=false；增加自动化测试；"
       "不得破坏现有 regression。")
print("requirements:", [r[0] for r in pd.objective_requirements(OBJ)])
bad = [{"task_id": "T1", "objective": "写点东西", "deliverables": ["x.md"],
        "resources": ["x.md"], "evidence": ["文件存在"]}]
iss = pd.check_objective_coverage(bad, OBJ)
print("uncovered count:", len(iss), "| sample:", iss[0]["kind"] if iss else None)
assert iss and iss[0]["kind"] == pd.OBJECTIVE_REQUIREMENT_UNCOVERED
good = [{"task_id": "T1", "objective": "实现 CLI 支持 --objective --source-project-path --run-root --run-id",
         "acceptance": "--help 返回 0；source 不存在时非零；复用 project_runner；AUTO_APPLY_TO_SOURCE=false；自动化测试；不破坏 regression",
         "deliverables": ["src/cli/"], "resources": ["src/cli/", "tests/"],
         "evidence": ["python -m src.cli --help", "python -m pytest tests/ -q"]}]
left = pd.check_objective_coverage(good, OBJ)
print("covered-left:", left)
assert not left, left
print("[check] objective coverage: uncovered -> blocking; covered -> clean")


def run(a):
    x = subprocess.run([sys.executable, "-m", "pytest"] + a, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    o = (x.stdout or "") + (x.stderr or "")
    ts = [l for l in o.strip().splitlines() if l.strip()]
    return x.returncode, (ts[-1] if ts else ""), o


rc, sm, o = run(["-q", "--tb=line"])
print("FULL REGRESSION rc=%d %s" % (rc, sm))
if rc:
    print("\n".join(l for l in o.splitlines() if l.startswith(("FAILED", "ERROR")))[:700])
