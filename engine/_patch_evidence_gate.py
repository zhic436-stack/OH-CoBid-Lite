"""EVIDENCE_GATE_TREATS_PROSE_AS_COMMAND 修复（R31/R36/R37 同源 first false）。

review_gate.pre_accept 现状：
    for ev in (task.get("evidence") or []):
        allowed, why = wrt.command_allowed(ev, None, None)   # ← 整条散文被当命令
        if not allowed: ... EVIDENCE_NOT_RUNNABLE (blocking)
⇒ 任何含说明文字的验收标准都不可能通过 ⇒ 每个 task 结构性 BLOCKED、Reviewer 永不被调用。

修法（确定性；不放宽 |/>；不降 ReviewGate 标准）：
  * 证据项若带显式 `command` 字段 ⇒ 用它；
  * 否则从**反引号**（markdown 行内代码）中提取命令片段（仅取以允许前缀开头者）；
  * **没有任何可执行片段 ⇒ 视为"声明性验收标准"，不执行、不作为 blocking**
    （它不是命令，就不该走命令路径；由 Reviewer/契约判定）；
  * 声明了命令但不被允许 ⇒ 仍然 blocking（真实的声明错误），并给出可行动原因。
"""

import ast
import io
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
G = os.path.join(BASE, "review_gate.py")
s = io.open(G, encoding="utf-8").read()

OLD = """    ev_results = []
    for ev in (task.get("evidence") or []):
        ev = str(ev).strip()
        allowed, why = wrt.command_allowed(ev, None, None)
        if not allowed:
            ev_results.append({"evidence": ev, "executed": False, "passed": None,
                               "output": "证据命令不被允许: " + why})
            issues.append({"kind": "EVIDENCE_NOT_RUNNABLE", "severity": "blocking",
                           "detail": ev + " : " + why})
            continue
"""
assert s.count(OLD) == 1, "evidence loop anchor"
NEW = '''    ev_results = []
    for ev in (task.get("evidence") or []):
        # 证据项可以是：显式 command 字段 / 含反引号命令的说明 / 纯声明性验收标准。
        # 只有**真正声明了命令**时才走命令执行路径；散文不是命令（否则结构性必败）。
        raw_ev = ev
        if isinstance(ev, dict):
            declared_cmd = str(ev.get("command") or "").strip()
            text = str(ev.get("evidence") or ev.get("text") or "")
        else:
            declared_cmd = ""
            text = str(ev)
        cmds = [declared_cmd] if declared_cmd else _backtick_commands(text)
        if not cmds:
            ev_results.append({"evidence": str(raw_ev)[:400], "executed": False,
                               "passed": None, "kind": "DECLARATIVE",
                               "output": "声明性验收标准（无可执行命令）"})
            notes.append("证据为声明性验收标准，未执行命令: " + str(raw_ev)[:120])
            continue
        _blocked = False
        for ev in cmds:
            allowed, why = wrt.command_allowed(ev, None, None)
            if not allowed:
                ev_results.append({"evidence": str(raw_ev)[:400], "command": ev,
                                   "executed": False, "passed": None,
                                   "output": "证据命令不被允许: " + why})
                issues.append({"kind": "EVIDENCE_NOT_RUNNABLE", "severity": "blocking",
                               "detail": ev + " : " + why})
                _blocked = True
                break
        if _blocked:
            continue
'''
s = s.replace(OLD, NEW, 1)

HELPER = '''

_ALLOW_PREFIX_HINT = ("python", "python3", "pytest", "echo", "dir", "type", "findstr",
                      "grep", "rg", "git", "find", "node", "npm", "py_compile")


def _backtick_commands(text):
    """确定性提取 markdown 行内代码中的命令片段（不做自然语言分类）。"""
    out = []
    for m in re.finditer(r"`([^`]+)`", str(text or "")):
        frag = m.group(1).strip()
        if not frag:
            continue
        first = frag.split()[0]
        if first in _ALLOW_PREFIX_HINT:
            out.append(frag)
    return out
'''

if "_backtick_commands" not in s:
    s = s.rstrip("\n") + HELPER

ast.parse(s)
io.open(G, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", G], capture_output=True, text=True)
print("[patch] review_gate evidence extraction fixed; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-300:] if r.returncode else ""))

sys.path.insert(0, BASE)
import review_gate as rg

# R37 的真实形态：散文 + 反引号里的合规命令
r37 = "运行 `python -m pytest tests/test_cli.py -q` 全部通过；其中断言 `--help` 退出码为 0，四个参数可被解析"
cmds = rg._backtick_commands(r37)
print("R37 cmds ->", cmds)
assert cmds == ["python -m pytest tests/test_cli.py -q"]
# 纯声明性（无反引号命令）⇒ 不作为命令
assert rg._backtick_commands("文件存在且非空，且 --help 退出码为 0") == []
# 反引号里含黑名单 ⇒ 仍应被提取（交给 policy 拒）
assert rg._backtick_commands('运行 `rg -n "x|y"` 比对') == ['rg -n "x|y"']
print("[check] prose-with-command extracted; prose-only not a command")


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
