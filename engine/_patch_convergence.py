"""FINALIZE → SUBMIT 收敛状态机（单一性质，替换零散阈值）。

性质（简单、可解释）：
    deliverable_progress
  + acceptance-relevant verification（**命令必须引用已声明的交付物路径**，而非任意 exit 0）
  + 自上次成功验证后交付物未被修改
  ⇒ mode = SUBMIT_REQUIRED：只允许 submit
  verification FAIL ⇒ 重新开放 FIX（read/write/run_command）
  deliverable 变更 ⇒ 旧验证失效（重新需要验证）

明确不采用：`run_command` + exit 0 == verified（R8 已否定）。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()

# 1) 状态
anchor_state = "ExecutionProgressGovernor.verify_pressure = False"
assert s.count(anchor_state) == 1, "state anchor"
s = s.replace(anchor_state, anchor_state + "\n"
              "ExecutionProgressGovernor.verified_paths = None\n"
              "ExecutionProgressGovernor.dirty_paths = None", 1)

# 2) note 签名与逻辑
old_note = ("        if a == \"write_file\":\n"
            "            if ok is False:\n")
assert s.count(old_note) == 1, "note write anchor"
s = s.replace(old_note,
              "        if self.verified_paths is None:\n"
              "            self.verified_paths = set()\n"
              "            self.dirty_paths = set()\n"
              "        if a == \"write_file\":\n"
              "            if ok is False:\n", 1)

# write 成功 ⇒ 标脏 + 让旧验证失效
old_dirty = ("            _p = str(self.pending_path or \"\")\n"
             "            if _p and _p == self.last_write_path:\n")
assert s.count(old_dirty) == 1, "dirty anchor"
s = s.replace(old_dirty,
              "            _p = str(self.pending_path or \"\")\n"
              "            if _p:\n"
              "                self.dirty_paths.add(_p)\n"
              "                self.verified_paths.discard(_p)\n"
              "            if _p and _p == self.last_write_path:\n", 1)

# run_command ⇒ acceptance-relevant verification 判定（命令须引用已声明交付物路径）
old_verify = ("        if self.deliverable_progress and a == 'run_command':\n"
              "            self.post_delivery_verify_seen = True\n")
assert s.count(old_verify) == 1, "verify anchor"
s = s.replace(old_verify,
              "        if a == 'run_command' and self.deliverable_progress:\n"
              "            _cmd = str((result or {}).get('command') or '')\n"
              "            _touched = [p for p in (self.declared or ())\n"
              "                        if p and p.replace('\\\\', '/') in _cmd.replace('\\\\', '/')]\n"
              "            if _touched and ok is True:\n"
              "                for _t in _touched:\n"
              "                    self.verified_paths.add(_t)\n"
              "                    self.dirty_paths.discard(_t)\n"
              "                self.post_delivery_verify_seen = True\n"
              "            elif _touched and ok is False:\n"
              "                for _t in _touched:\n"
              "                    self.verified_paths.discard(_t)\n", 1)

# note 需要 result 参数
old_sig = "    def note(self, action, *, write_class=None, ok=None):"
assert s.count(old_sig) == 1, "sig anchor"
s = s.replace(old_sig, "    def note(self, action, *, write_class=None, ok=None, result=None):", 1)

# 3) mode：满足性质 ⇒ SUBMIT_REQUIRED
old_mode = ("def _gov_mode(self):\n"
            "    if self.deliverable_progress:\n"
            "        return \"FINALIZE\"\n")
assert s.count(old_mode) == 1, "mode anchor"
s = s.replace(old_mode,
              "def _gov_mode(self):\n"
              "    if self.deliverable_progress:\n"
              "        if (self.verified_paths and not self.dirty_paths):\n"
              "            return \"SUBMIT_REQUIRED\"\n"
              "        return \"FINALIZE\"\n", 1)

# 4) allowed_actions / allow_action / directive
old_aa = '    if m == "FINALIZE":\n        if self.verify_pressure:'
assert s.count(old_aa) == 1, "aa anchor"
s = s.replace(old_aa,
              '    if m == "SUBMIT_REQUIRED":\n'
              '        return ["submit"]\n'
              '    if m == "FINALIZE":\n'
              '        if self.verify_pressure:', 1)

old_allow = '    if m == "FINALIZE":\n        if self.verify_pressure and a not in ("run_command", "submit"):'
assert s.count(old_allow) == 1, "allow anchor"
s = s.replace(old_allow,
              '    if m == "SUBMIT_REQUIRED":\n'
              '        return (True, None) if a == "submit" else (False, SUBMIT_REQUIRED_AFTER_VERIFICATION)\n'
              '    if m == "FINALIZE":\n'
              '        if self.verify_pressure and a not in ("run_command", "submit"):', 1)

if "SUBMIT_REQUIRED_AFTER_VERIFICATION = (" not in s:
    s = s.replace("VERIFY_PRESSURE_REQUIRED = (",
                  'SUBMIT_REQUIRED_AFTER_VERIFICATION = (\n'
                  '    "SUBMIT_REQUIRED_AFTER_VERIFICATION\\n"\n'
                  '    "The delivered artifacts have been verified by a command that references them, "\n'
                  '    "and nothing has changed since.\\n"\n'
                  '    "Submit now."\n'
                  ')\n'
                  'VERIFY_PRESSURE_REQUIRED = (', 1)

old_dir = ('        if m == "FINALIZE":\n'
           '            if self.verify_pressure:')
assert s.count(old_dir) == 1, "directive anchor"
s = s.replace(old_dir,
              '        if m == "SUBMIT_REQUIRED":\n'
              '            return SUBMIT_REQUIRED_AFTER_VERIFICATION\n'
              '        if m == "FINALIZE":\n'
              '            if self.verify_pressure:', 1)

# 5) _push 传 result 给 note
old_push = "        _gov_ev = self.governor.note(action, ok=ok)"
assert s.count(old_push) == 1, "push anchor"
s = s.replace(old_push, "        _gov_ev = self.governor.note(action, ok=ok, result=result)", 1)

ast.parse(s)
io.open(W, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] SUBMIT_REQUIRED convergence; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-300:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

g = wr.ExecutionProgressGovernor(28, declared=("src/cli", "tests"))
assert g.mode != "SUBMIT_REQUIRED"
g.note_write_intent("src/cli/main.py")
g.note("write_file", ok=True)
assert g.deliverable_progress and g.mode == "FINALIZE"
assert "src/cli/main.py" in g.dirty_paths
# 非 acceptance-relevant 命令（不引用交付物）⇒ 不构成 verification
g.note("run_command", ok=True, result={"command": "dir /b", "exit_code": 0})
assert g.mode == "FINALIZE", "arbitrary exit 0 不得算 verification"
# 引用交付物的成功验证 ⇒ verified 且无脏
g.note("run_command", ok=True, result={"command": "python -m py_compile src/cli/main.py", "exit_code": 0})
print("after relevant verify: mode=%s verified=%s dirty=%s" % (g.mode, g.verified_paths, g.dirty_paths))
assert g.mode == "SUBMIT_REQUIRED"
assert g.allowed_actions == ["submit"]
assert g.allow_action("write_file", path="src/cli/main.py")[0] is False
assert g.allow_action("submit")[0] is True
assert "SUBMIT_REQUIRED_AFTER_VERIFICATION" in g.directive()
# 再次修改 ⇒ 旧验证失效 ⇒ 回到 FINALIZE
g.note_write_intent("src/cli/main.py")
g.note("write_file", ok=True)
assert g.mode == "FINALIZE" and g.allow_action("write_file", path="src/cli/main.py")[0] is True
print("[check] convergence property holds (arbitrary exit0 excluded; change invalidates verify)")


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
