"""post-delivery 收敛不变量 + 回答 5 个 FINALIZE 传播问题（读真实代码）。"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()

# ---------- A) 先回答：FINALIZE 契约是否真的进入 model messages ----------
i = s.find("    def _build_messages(self):")
print("=== _build_messages（model-visible contract 注入点）===")
print(s[i:i + 900])
j = s.find("    def directive(self):")
print("=== directive() ===")
print(s[j:j + 800])

# ---------- B) post-delivery 收敛不变量 ----------
old_state = "ExecutionProgressGovernor.repeat_write_same_path = 0"
assert s.count(old_state) == 1, "state anchor"
s = s.replace(old_state, old_state + "\n"
              "ExecutionProgressGovernor.post_delivery_actions = 0\n"
              "ExecutionProgressGovernor.post_delivery_verify_seen = False", 1)

old_note_sig = "        _ev = None\n"
assert s.count(old_note_sig) >= 1, "note sig"
s = s.replace(old_note_sig, "        _ev = None\n"
              "        _OBS = ('list_dir', 'read_file', 'grep', 'rg', 'find', 'search_text')\n"
              "        if self.deliverable_progress and a in _OBS:\n"
              "            self.post_delivery_actions += 1\n"
              "        if self.deliverable_progress and a == 'run_command':\n"
              "            self.post_delivery_verify_seen = True\n"
              "            self.post_delivery_actions = 0   # 验证后允许新一轮修复窗口\n", 1)

old_allow = "    if m == \"FINALIZE\":\n        p = str(path or \"\")"
assert s.count(old_allow) == 1, "allow finalize anchor"
s = s.replace(old_allow,
              "    if m == \"FINALIZE\":\n"
              "        # 通用 post-delivery 收敛不变量：交付后必须给 VERIFY/SUBMIT 留执行空间。\n"
              "        if (a in ('list_dir', 'read_file', 'grep', 'rg', 'find', 'search_text')\n"
              "                and not self.post_delivery_verify_seen\n"
              "                and self.post_delivery_actions >= 3\n"
              "                and self.steps_remaining <= 6):\n"
              "            return False, POST_DELIVERY_VERIFY_REQUIRED\n"
              "        p = str(path or \"\")", 1)

if "POST_DELIVERY_VERIFY_REQUIRED = (" not in s:
    s = s.replace("FINALIZE_VERIFY_REQUIRED = (",
                  'POST_DELIVERY_VERIFY_REQUIRED = (\n'
                  '    "POST_DELIVERY_VERIFY_REQUIRED\\n"\n'
                  '    "A deliverable exists and the post-delivery budget has been spent on "\n'
                  '    "inspection. Run a verification command now, or submit.\\n"\n'
                  '    "Modifications remain allowed; further inspection does not."\n'
                  ')\n'
                  'FINALIZE_VERIFY_REQUIRED = (', 1)

old_dir = ("        if m == \"FINALIZE\":\n"
           "            return (\"FINALIZE_DELIVERY")
assert s.count(old_dir) == 1, "directive finalize anchor"
s = s.replace(old_dir,
              "        if m == \"FINALIZE\":\n"
              "            if (not self.post_delivery_verify_seen and self.post_delivery_actions >= 3\n"
              "                    and self.steps_remaining <= 6):\n"
              "                return POST_DELIVERY_VERIFY_REQUIRED\n"
              "            return (\"FINALIZE_DELIVERY", 1)

ast.parse(s)
io.open(W, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] post-delivery convergence invariant; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

g = wr.ExecutionProgressGovernor(12, declared=("src/cli",))
g.deliverable_progress = True
assert g.mode == "FINALIZE"
for _ in range(3):
    assert g.allow_action("read_file")[0] is True
    g.note("read_file")
ok, why = g.allow_action("read_file")
print("after 3 post-delivery reads ->", ok, (why or "")[:60])
assert ok is False and "POST_DELIVERY_VERIFY_REQUIRED" in why
assert g.allow_action("write_file", path="src/cli/x.py")[0] is True   # 修复仍允许
assert g.allow_action("run_command")[0] is True                       # 验证允许
assert g.allow_action("submit")[0] is True
g.note("run_command")
assert g.allow_action("read_file")[0] is True                         # 验证后重新开窗
assert "POST_DELIVERY_VERIFY_REQUIRED" in g.directive()
print("[check] 交付后读预算受限；write/run_command/submit 始终可用；验证后重开窗口")

io.open(os.path.join(BASE, "test_phase4b_post_delivery_convergence.py"), "w",
        encoding="utf-8", newline="\n").write('''"""post-delivery 收敛不变量：交付后必须为 VERIFY/SUBMIT 保留执行空间。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


def _g(max_steps=12):
    g = wr.ExecutionProgressGovernor(max_steps, declared=("src/cli",))
    g.deliverable_progress = True
    return g


def test_post_delivery_reads_are_bounded_but_writes_never_blocked():
    g = _g()
    for _ in range(3):
        assert g.allow_action("read_file")[0] is True
        g.note("read_file")
    assert g.allow_action("read_file")[0] is False
    assert g.allow_action("write_file", path="src/cli/a.py")[0] is True
    assert g.allow_action("run_command")[0] is True
    assert g.allow_action("submit")[0] is True


def test_verification_reopens_repair_window():
    g = _g()
    for _ in range(3):
        g.note("read_file")
    assert g.allow_action("read_file")[0] is False
    g.note("run_command")
    assert g.allow_action("read_file")[0] is True
    assert g.post_delivery_verify_seen is True


def test_directive_pressures_verify_after_budget_spent():
    g = _g()
    for _ in range(3):
        g.note("read_file")
    assert "POST_DELIVERY_VERIFY_REQUIRED" in g.directive()


def test_not_active_before_deliverable_progress():
    g = wr.ExecutionProgressGovernor(12, declared=("src/cli",))
    for _ in range(3):
        g.note("read_file")
    assert g.deliverable_progress is False
    assert g.allow_action("read_file")[0] is True
''')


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
