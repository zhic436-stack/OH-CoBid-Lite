"""FINALIZE 逃逸通道：被拒即收缩动作面 ⇒ 强制 VERIFY/SUBMIT（R26 首个 first false）。

R26 证据：`FINALIZE_VERIFY_REQUIRED` 连续拒了 2 次同路径 write，模型**仍然重发 write**，
因为它没有被迫转向的确定性出路（allowed_actions 仍含 read/write）。

设计（确定性、通用、无 workload 语义、不夺 ReviewGate authority）：
  * 交付后一旦 gate 拒绝（post-delivery / polish）⇒ `verify_pressure = True`
  * pressure 期间 `allowed_actions = ["run_command", "submit"]`：
      - 只读与写**一律拒绝**，直到出现一次 `run_command` 或 `submit`
  * 任一次 `run_command` ⇒ pressure 解除 ⇒ **写权限重新开放**（保证 VERIFY fail → FIX → VERIFY 闭环）
  * `submit` 始终允许；ReviewGate 的 DONE/BLOCKED 权威不变
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()

if "VERIFY_PRESSURE_REQUIRED = (" not in s:
    s = s.replace("POST_DELIVERY_VERIFY_REQUIRED = (",
                  'VERIFY_PRESSURE_REQUIRED = (\n'
                  '    "VERIFY_PRESSURE_REQUIRED\\n"\n'
                  '    "The post-delivery budget is exhausted. Only `run_command` (verification) "\n'
                  '    "or `submit` is accepted now.\\n"\n'
                  '    "Run a real verification command for the delivered work, then you may write "\n'
                  '    "again to repair it if the verification fails."\n'
                  ')\n'
                  'POST_DELIVERY_VERIFY_REQUIRED = (', 1)

s = s.replace("ExecutionProgressGovernor.post_delivery_verify_seen = False",
              "ExecutionProgressGovernor.post_delivery_verify_seen = False\n"
              "ExecutionProgressGovernor.verify_pressure = False", 1)

# allow_action：FINALIZE 下 pressure 优先收缩
old = ('    if m == "FINALIZE":\n'
       '        # 通用 post-delivery 收敛不变量：交付后必须给 VERIFY/SUBMIT 留执行空间。\n')
assert s.count(old) == 1, "allow anchors"
s = s.replace(old, '    if m == "FINALIZE":\n'
                   '        if self.verify_pressure and a not in ("run_command", "submit"):\n'
                   '            return False, VERIFY_PRESSURE_REQUIRED\n'
                   '        # 通用 post-delivery 收敛不变量：交付后必须给 VERIFY/SUBMIT 留执行空间。\n', 1)

# 被拒即施加 pressure（post-delivery 与 polish 两条拒绝路径）
old_pd = ('                and self.post_delivery_actions >= 3):\n'
          '            return False, POST_DELIVERY_VERIFY_REQUIRED\n')
assert s.count(old_pd) == 1, "pd deny"
s = s.replace(old_pd, '                and self.post_delivery_actions >= 3):\n'
                      '            self.verify_pressure = True\n'
                      '            return False, POST_DELIVERY_VERIFY_REQUIRED\n', 1)
old_pl = ('            return False, FINALIZE_VERIFY_REQUIRED\n')
assert s.count(old_pl) == 1, "polish deny"
s = s.replace(old_pl, '            self.verify_pressure = True\n'
                      '            return False, FINALIZE_VERIFY_REQUIRED\n', 1)

# allowed_actions：pressure 期间只暴露 run_command / submit
old_aa = ('    if m == "FINALIZE":\n'
          '        return ["read_file", "write_file", "run_command", "submit"]\n')
assert s.count(old_aa) == 1, "allowed_actions"
s = s.replace(old_aa, '    if m == "FINALIZE":\n'
                      '        if self.verify_pressure:\n'
                      '            return ["run_command", "submit"]\n'
                      '        return ["read_file", "write_file", "run_command", "submit"]\n', 1)

# note()：run_command 解除 pressure（已有 post_delivery 重置处）
old_note = ("        if self.deliverable_progress and a == 'run_command':\n"
            "            self.post_delivery_verify_seen = True\n")
assert s.count(old_note) == 1, "note verify"
s = s.replace(old_note, old_note + "            self.verify_pressure = False\n", 1)

# directive()：pressure 优先
old_dir = ('        if m == "FINALIZE":\n'
           '            if (not self.post_delivery_verify_seen\n')
assert s.count(old_dir) == 1, "directive"
s = s.replace(old_dir, '        if m == "FINALIZE":\n'
                       '            if self.verify_pressure:\n'
                       '                return VERIFY_PRESSURE_REQUIRED\n'
                       '            if (not self.post_delivery_verify_seen\n', 1)

ast.parse(s)
io.open(W, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] verify-pressure escape route; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

g = wr.ExecutionProgressGovernor(12, declared=("src/cli",))
g.deliverable_progress = True
# 触发 polish 拒绝（同路径第 3 次写）
g.note_write_intent("src/cli/main.py"); g.note("write_file")
g.note_write_intent("src/cli/main.py"); g.note("write_file")
ok, why = g.allow_action("write_file", path="src/cli/main.py")
print("polish deny ->", ok, (why or "")[:40], "| pressure:", g.verify_pressure)
assert ok is False and g.verify_pressure is True
print("allowed_actions under pressure:", g.allowed_actions)
assert g.allowed_actions == ["run_command", "submit"]
assert g.allow_action("read_file")[0] is False
assert g.allow_action("run_command")[0] is True and g.allow_action("submit")[0] is True
assert "VERIFY_PRESSURE_REQUIRED" in g.directive()
g.note("run_command")
print("after verify -> pressure:", g.verify_pressure, "allowed:", g.allowed_actions)
assert g.verify_pressure is False
assert g.allow_action("write_file", path="src/cli/main.py")[0] is True   # 修复窗口重开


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
