"""制品层 objective 一致性：交付 CLI 的 --help 必须暴露冻结 objective 的四个 flag。

R111 实测（逐字，在 run workspace 内）：
    $ python -m src.cli --help
    usage: python -m src.cli [-h] [--source SOURCE] [--run-root RUN_ROOT]
                             [--run-id RUN_ID] [--task TASK]
⇒ 交付 CLI 用的是 `--source` / `--task`，**没有** `--objective` 与 `--source-project-path`，
   但四个任务仍是 DONE / PROJECT SUCCESS —— 说明**计划文本层覆盖**不足以保证**制品真的实现**。

修法（制品层、确定性、不放松）：
  1) 计划期：交付 CLI 的那个任务，必须存在**同一条**证据命令同时含四个精确 token
     （`--objective` + `--source-project-path` + `--run-root` + `--run-id`）；
  2) 证据门：对"以 CLI 调用 + 带 --run-root/--run-id"的证据，额外派生并执行该 CLI 的 `--help`，
     要求 exit 0 **且四个 flag 全部出现**；否则 blocking `CLI_HELP_MISSING_OBJECTIVE_FLAGS`。
     ⇒ CLI 改名换参不可能再蒙过（门直接测制品行为）。
"""

import ast
import io
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
OBJ_FLAGS = ("--objective", "--source-project-path", "--run-root", "--run-id")


# ---------------- (1) 计划期 ----------------
P = os.path.join(BASE, "planner_dispatch.py")
p = io.open(P, encoding="utf-8").read()
HELP = '''

EVIDENCE_OBJECTIVE_FLAGS_NOT_EXERCISED = "EVIDENCE_OBJECTIVE_FLAGS_NOT_EXERCISED"

_OBJECTIVE_FLAGS = ("--objective", "--source-project-path", "--run-root", "--run-id")


def check_evidence_objective_flags(tasks):
    """至少一条证据命令必须**同时**以四个精确 flag 调用交付 CLI（制品层一致性的计划期前提）。"""
    issues = []
    for t in tasks or []:
        tid = t.get("task_id") or t.get("id") or "?"
        evs = [ev if isinstance(ev, str) else json.dumps(ev, ensure_ascii=False)
               for ev in (t.get("evidence") or [])]
        if not any("--run-root" in e for e in evs):
            continue                        # 非 CLI 正向证据任务，不适用
        if not any(all(f in e for f in _OBJECTIVE_FLAGS) for e in evs):
            missing_examples = [
                [f for f in _OBJECTIVE_FLAGS if f not in e] for e in evs if "--run-root" in e]
            issues.append({"kind": EVIDENCE_OBJECTIVE_FLAGS_NOT_EXERCISED, "task_id": tid,
                           "detail": ("必须有一条证据命令**同时**使用四个精确 flag："
                                      + " ".join(_OBJECTIVE_FLAGS)
                                      + "（缺失情况：%s）。否则交付 CLI 可能改名换参而仍被判通过。"
                                      % json.dumps(missing_examples[:2], ensure_ascii=False))})
    return issues
'''
if "def check_evidence_objective_flags" not in p:
    p = p.rstrip("\n") + HELP
    a = "        issues.extend(check_evidence_objective(tasks))"
    assert p.count(a) == 1, "plan hook anchor"
    p = p.replace(a, a + "\n        issues.extend(check_evidence_objective_flags(tasks))", 1)
    ast.parse(p)
    io.open(P, "w", encoding="utf-8", newline="\n").write(p)
    print("[patch] planner_dispatch: 四个精确 flag 必须出现在同一条证据命令中")

# ---------------- (2) 证据门：制品层 --help 一致性 ----------------
G = os.path.join(BASE, "review_gate.py")
s = io.open(G, encoding="utf-8").read()
HELPER = '''
# ---- 制品层 objective 一致性：CLI --help 必须暴露四个冻结 flag ----
_OBJECTIVE_FLAGS = ("--objective", "--source-project-path", "--run-root", "--run-id")


def _cli_invocation_prefix(cmd):
    """从 CLI 调用命令中取出"可执行前缀"，用于派生 --help 调用（不含业务参数）。"""
    t = str(cmd or "").strip()
    m = re.match(r"^(\\S+(?:\\s+-m\\s+\\S+)?)", t)
    return m.group(1) if m else None


def check_cli_help_objective_flags(cmd, cwd, timeout=120):
    """派生 `--help` 并检查四个冻结 flag；返回 (ok, detail)。"""
    prefix = _cli_invocation_prefix(cmd)
    if not prefix:
        return True, "no-prefix"                 # 无法派生 ⇒ 不适用（不阻断）
    help_cmd = prefix + " --help"
    try:
        env = _canonical_child_env(cwd)
        hp = subprocess.run(help_cmd, shell=True, cwd=cwd, capture_output=True,
                            timeout=timeout, env=env)
    except Exception as e:                                          # noqa: BLE001
        return False, "help 执行失败: %r" % (e,)
    out = (hp.stdout + hp.stderr).decode("utf-8", "replace")
    missing = [f for f in _OBJECTIVE_FLAGS if f not in out]
    if hp.returncode != 0:
        return False, "help exit=%d" % hp.returncode
    if missing:
        return False, "help 缺少 flag: %s（usage: %s）" % (",".join(missing),
                                                          out.strip().splitlines()[0][:110]
                                                          if out.strip() else "")
    return True, "ok"
'''
if "_cli_invocation_prefix" not in s:
    i = s.find("def canonical_effect_ok(")
    assert i != -1
    s = s[:i] + HELPER.strip() + "\n\n\n" + s[i:]

ANCHOR = '''            _rr, _ri = _cli_run_root_args(ev)'''
assert s.count(ANCHOR) == 1, "gate anchor"
NEW = ANCHOR + '''
            if _rr and _ri:
                _hok, _hwhy = check_cli_help_objective_flags(ev, ws.root)
                if not _hok:
                    _force_fail = True
                    _extra_out = "CLI_HELP_MISSING_OBJECTIVE_FLAGS: " + _hwhy
                    issues.append({"kind": "CLI_HELP_MISSING_OBJECTIVE_FLAGS",
                                   "severity": "blocking",
                                   "detail": ("交付 CLI 的 --help 未满足冻结 objective：%s" % _hwhy)})'''
s = s.replace(ANCHOR, NEW, 1)
ast.parse(s)
io.open(G, "w", encoding="utf-8", newline="\n").write(s)
print("[patch] review_gate: 制品层 --help 四 flag 检查")

for f in (P, G):
    r = subprocess.run([sys.executable, "-m", "py_compile", f], capture_output=True, text=True)
    print("py_compile %-20s rc=%d %s" % (os.path.basename(f), r.returncode,
                                         r.stderr[-160:] if r.returncode else ""))

# ---------------- 自检 ----------------
sys.path.insert(0, BASE)
import json                                                       # noqa: E402
import planner_dispatch as pd                                     # noqa: E402
bad = [{"task_id": "T1", "evidence": [
    "python -m src.cli --source . --run-root %TEMP%\\r --run-id r1"]}]
res = pd.check_evidence_objective_flags(bad)
print("缺 objective/source-project-path ->", res[0]["kind"] if res else None)
assert res and res[0]["kind"] == pd.EVIDENCE_OBJECTIVE_FLAGS_NOT_EXERCISED
good = [{"task_id": "T1", "evidence": [
    "python -m src.cli --objective 真实objective文本 --source-project-path . "
    "--run-root %TEMP%\\r --run-id r1"]}]
assert pd.check_evidence_objective_flags(good) == []
print("[check] 计划期四 flag 同命令判据正确")

import review_gate as rg                                          # noqa: E402
ok, why = rg.check_cli_help_objective_flags("python -m src.cli --source . --run-root X --run-id r1",
                                            BASE)
print("R111 形态（CLI 无 --objective）->", ok, "|", why[:120])
assert ok is False, "R111 形态必须被制品层判不通过"
