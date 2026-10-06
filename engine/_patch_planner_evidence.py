"""PLANNER_EVIDENCE_DIALECT_UNKNOWN 修复（R51 first false）。

事实：Planner 在 task.evidence 里声明 `rg -n "A|B" src/cli/`，其 `|` 是**正则选择符**，
但运行时 capability policy 按 shell 元字符拒绝（`|` 永不开放，宪法）。
⇒ 该计划**结构性不可验收**，任务必然 pre-accept BLOCKED（白白消耗 Worker/Review 预算）。

修法（不放宽能力、不做 CLI 特判、不改 @1 历史行为）：
  1. `@2` Planner 契约显式声明**证据命令方言**：必须是单条可在 cmd.exe 原样执行的命令，
     禁止 `|` `>` `&` `;` `$?`；多条件用多条命令或 `findstr /c:"A" /c:"B"` 等；
  2. 计划期确定性预检：对 evidence 中**可提取的命令**（显式 command / 整条命令形态 / 反引号）
     用**同一** `command_allowed` 校验 ⇒ 不合规在 dispatch 期 fail-closed（与资源契约同族）。
"""

import ast
import io
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "planner_dispatch.py")
s = io.open(P, encoding="utf-8").read()

HELPER = '''

# ---- 计划期证据命令方言预检（PLANNER_EVIDENCE_DIALECT_UNKNOWN） ----

EVIDENCE_COMMAND_NOT_ALLOWED_IN_PLAN = "EVIDENCE_COMMAND_NOT_ALLOWED_IN_PLAN"
_EV_ALLOW_HINT = ("python", "python3", "pytest", "echo", "dir", "type", "findstr",
                  "grep", "rg", "git", "find", "node", "npm")


def _extract_evidence_commands(text):
    """确定性提取：整条以允许前缀开头 ⇒ 视为命令；否则取反引号内以允许前缀开头的片段。"""
    t = str(text or "").strip()
    if not t:
        return []
    first = t.split()[0]
    if first in _EV_ALLOW_HINT:
        return [t]
    out = []
    for m in re.finditer(r"`([^`]+)`", t):
        frag = m.group(1).strip()
        if frag and frag.split()[0] in _EV_ALLOW_HINT:
            out.append(frag)
    return out


def check_evidence_commands(tasks):
    """计划期证据命令预检：不合规 ⇒ 确定性 issue（fail-closed，不进入执行）。"""
    import worker_runtime as _wr
    issues = []
    for t in tasks or []:
        tid = t.get("task_id") or t.get("id") or "?"
        for ev in (t.get("evidence") or []):
            if isinstance(ev, dict):
                cands = [str(ev.get("command"))] if ev.get("command") else \\
                    _extract_evidence_commands(ev.get("evidence") or ev.get("text"))
            else:
                cands = _extract_evidence_commands(ev)
            for cmd in cands:
                allowed, why = _wr.command_allowed(cmd)
                if not allowed:
                    issues.append({"kind": EVIDENCE_COMMAND_NOT_ALLOWED_IN_PLAN,
                                   "task_id": tid,
                                   "detail": "%s : %s" % (cmd[:80], why)})
    return issues
'''

if "def check_evidence_commands" not in s:
    if "\nimport re\n" not in s:
        i = s.index("import os")
        j = s.index("\n", i) + 1
        s = s[:j] + "import re\n" + s[j:]
    s = s.rstrip("\n") + HELPER

# 接线到 @2 的 validate_all
anchor = "        issues.extend(check_resource_intents(tasks))"
assert s.count(anchor) == 1, "validate_all anchor"
s = s.replace(anchor, anchor + "\n        issues.extend(check_evidence_commands(tasks))", 1)

# @2 契约：证据命令方言
if "【证据命令方言硬契约】" not in s:
    s = s.replace('SYS_DECOMPOSE_V2 = SYS_DECOMPOSE + (',
                  'SYS_DECOMPOSE_V2 = SYS_DECOMPOSE + (\n'
                  '    "【证据命令方言硬契约】每个任务的 evidence 若包含要执行验证的命令，必须是"\n'
                  '    "**单条、可在 cmd.exe 原样执行**的命令：禁止 `|` `>` `&` `;` `$?`（包括把它们"\n'
                  '    "用作正则选择符的写法，例如 rg 的 `A|B` 会被拒绝）。多条件请写成多条命令，"\n'
                  '    "或使用 cmd 原生形式（如 `findstr /c:\\"A\\" /c:\\"B\\"`）。计划期会预检，"\n'
                  '    "不合规的证据命令会导致计划 fail-closed。"\n', 1)

ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] planner evidence dialect + plan-time precheck; rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import planner_dispatch as pd

bad = [{"task_id": "T1", "evidence": ['运行 `rg -n "Orchestrator|ReviewGate" src/cli/` 确认']}]
iss = pd.check_evidence_commands(bad)
print("bad plan ->", iss[0]["kind"] if iss else None, "|", str(iss[0]["detail"])[:70] if iss else "")
assert iss and iss[0]["kind"] == pd.EVIDENCE_COMMAND_NOT_ALLOWED_IN_PLAN
good = [{"task_id": "T1", "evidence": ['运行 `python -m pytest tests/ -q` 通过']}]
assert pd.check_evidence_commands(good) == []
print("[check] plan-time evidence dialect precheck OK")


def run(a):
    x = subprocess.run([sys.executable, "-m", "pytest"] + a, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    o = (x.stdout or "") + (x.stderr or "")
    ts = [l for l in o.strip().splitlines() if l.strip()]
    return x.returncode, (ts[-1] if ts else ""), o


rc, sm, o = run(["-q", "--tb=line"])
print("FULL REGRESSION rc=%d %s" % (rc, sm))
if rc:
    print("\n".join(l for l in o.splitlines() if l.startswith(("FAILED", "ERROR")))[:600])
