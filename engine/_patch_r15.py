"""Round 15 两项确定性修复。

(a) EVIDENCE_CMD_WRAPPER_UNRECOGNIZED（R62）：`cmd /c python -m py_compile …` 被判"不在允许前缀内"
    ⇒ Reviewer 的异议拿不到机器证据。修：剥离 `cmd /c` / `cmd.exe /c` 外壳后按同一 capability
    权威判定，并执行剥离后的命令（等价且更安全）。不开放任何新能力。
(b) REVERIFY_REQUIRED：Worker 曾在验证**通过**之后又改动了交付物（dirty_paths 非空）却直接 submit
    ⇒ 交付了语法不完整的文件仍进入评审。修：该状态下拒绝 submit 一次，要求重新验证
    （仍允许继续写/读/跑命令；ReviewGate 权威不变）。只在"曾经验证过、之后又改"时生效。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))

# ---------- (a) review_gate：剥离 cmd 外壳 ----------
G = os.path.join(BASE, "review_gate.py")
s = io.open(G, encoding="utf-8").read()
HELPER = '''

def _strip_cmd_wrapper(text):
    """剥离 `cmd /c ` / `cmd.exe /c ` 外壳（不改变命令语义）。"""
    t = str(text or "").strip()
    low = t.lower()
    for pre in ("cmd.exe /c ", "cmd /c ", "cmd.exe /C ", "cmd /C "):
        if low.startswith(pre.lower()):
            return t[len(pre):].strip()
    return t
'''
if "_strip_cmd_wrapper" not in s:
    s = s.rstrip("\n") + HELPER
old = '''def _looks_like_command(text):
    """整条字符串是否以**允许前缀**开头（命令形态），而非散文。"""
    t = str(text or "").strip()'''
assert s.count(old) == 1, "looks_like anchor"
s = s.replace(old, '''def _looks_like_command(text):
    """整条字符串是否以**允许前缀**开头（命令形态），而非散文（允许 cmd /c 外壳）。"""
    t = _strip_cmd_wrapper(text)''', 1)
old2 = """        if first in _ALLOW_PREFIX_HINT:
            out.append(frag)"""
assert s.count(old2) == 1, "backtick anchor"
s = s.replace(old2, """        frag = _strip_cmd_wrapper(frag)
        first = frag.split()[0] if frag else ""
        if first in _ALLOW_PREFIX_HINT:
            out.append(frag)""", 1)
# 执行前也剥离外壳
old3 = "            allowed, why = wrt.command_allowed(ev, None, None)\n            if not allowed:"
assert s.count(old3) >= 1, "exec policy anchor"
s = s.replace(old3, "            ev = _strip_cmd_wrapper(ev)\n            allowed, why = wrt.command_allowed(ev, None, None)\n            if not allowed:", 1)
ast.parse(s)
io.open(G, "w", encoding="utf-8", newline="\n").write(s)
print("[patch] review_gate cmd-wrapper stripping")

# ---------- (a') worker_runtime：同一处理 ----------
W = os.path.join(BASE, "worker_runtime.py")
w = io.open(W, encoding="utf-8").read()
if "_strip_cmd_wrapper" not in w:
    w = w.rstrip("\n") + '''

def _strip_cmd_wrapper(text):
    """剥离 `cmd /c ` / `cmd.exe /c ` 外壳（不改变命令语义）。"""
    t = str(text or "").strip()
    low = t.lower()
    for pre in ("cmd.exe /c ", "cmd /c "):
        if low.startswith(pre):
            return t[len(pre):].strip()
    return t
'''
    old4 = """        if re.match(r"^(python|python3|node|npm|pytest|py_compile|findstr|dir|rg|grep|git|cat|type)\\b", frag):
            out.append(frag)"""
    if w.count(old4) == 1:
        w = w.replace(old4, """        frag = _strip_cmd_wrapper(frag)
        if re.match(r"^(python|python3|node|npm|pytest|py_compile|findstr|dir|rg|grep|git|cat|type)\\b", frag):
            out.append(frag)""", 1)
    ast.parse(w)
    io.open(W, "w", encoding="utf-8", newline="\n").write(w)
    print("[patch] worker_runtime cmd-wrapper stripping")

# ---------- (b) REVERIFY_REQUIRED ----------
w = io.open(W, encoding="utf-8").read()
if "REVERIFY_REQUIRED = (" not in w:
    w = w.replace("SUBMIT_REQUIRED_AFTER_VERIFICATION = (",
                  'REVERIFY_REQUIRED = (\n'
                  '    "REVERIFY_REQUIRED\\n"\n'
                  '    "Deliverables changed after the last successful verification, so that "\n'
                  '    "verification is invalid.\\n"\n'
                  '    "Re-run a verification command that references the changed deliverables, "\n'
                  '    "then submit."\n'
                  ')\n'
                  'SUBMIT_REQUIRED_AFTER_VERIFICATION = (', 1)
old5 = '''    if m == "SUBMIT_REQUIRED":
        return (True, None) if a == "submit" else (False, SUBMIT_REQUIRED_AFTER_VERIFICATION)'''
assert w.count(old5) == 1, "submit_required anchor"
w = w.replace(old5, '''    if m == "SUBMIT_REQUIRED":
        return (True, None) if a == "submit" else (False, SUBMIT_REQUIRED_AFTER_VERIFICATION)
    if (a == "submit" and self.deliverable_progress and self.verified_paths
            and self.dirty_paths):
        # 曾验证通过 → 之后又改动 ⇒ 旧验证失效，必须先重新验证再提交
        return False, REVERIFY_REQUIRED''', 1)
ast.parse(w)
io.open(W, "w", encoding="utf-8", newline="\n").write(w)
print("[patch] REVERIFY_REQUIRED gate")

sys.path.insert(0, BASE)
import review_gate as rg
import worker_runtime as wr

assert rg._strip_cmd_wrapper('cmd /c python -m py_compile src/cli/main.py') == 'python -m py_compile src/cli/main.py'
assert rg._looks_like_command('cmd /c python -m pytest tests/ -q') is True
assert rg._backtick_commands('运行 `cmd /c python -m pytest tests/ -q`') == ['python -m pytest tests/ -q']
print("[check] cmd /c evidence now recognized+executable")

g = wr.ExecutionProgressGovernor(28, declared=("src/cli",))
g.note_write_intent("src/cli/main.py"); g.note("write_file", ok=True, result={})
g.note("run_command", ok=True, result={"command": "python -m py_compile src/cli/main.py"})
assert g.mode == "SUBMIT_REQUIRED"
g.note_write_intent("src/cli/main.py"); g.note("write_file", ok=True, result={})
ok, why = g.allow_action("submit")
print("after post-verify change -> submit:", ok, (why or "")[:40])
assert ok is False and "REVERIFY_REQUIRED" in why
assert g.allow_action("run_command")[0] is True
print("[check] REVERIFY_REQUIRED closes the verify-then-break-then-submit hole")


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
