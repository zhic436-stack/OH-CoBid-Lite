"""R23 根因修复：action identity 归一化 + 只由成功写入点亮 deliverable_progress + canonical 观测。

机械证据（真实代码 worker_runtime.py:615-619）：
    result = self._exec(action, ev["event_id"])        # 成功执行之后
    self._push(..., kind=kind, ok=bool(result.get("ok")), result=result, action=action)
=> _push 在成功之后、且传的是**整个 action dict**；而 note() 判的是 a == "write_file"
   ⇒ str(dict) != "write_file" ⇒ write 分支永不执行 ⇒ deliverable_progress 永不点亮。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()
Q = chr(34) * 3

# 1) _push：归一化 identity + 传成功标志 + emit 迁移事件
old1 = ("        if action is None and isinstance(request, dict):\n"
        "            action = request.get('action')\n"
        "        self.governor.note(action)\n")
assert s.count(old1) == 1, "push anchor"
new1 = ("        if isinstance(action, dict):\n"
        "            action = action.get('action')\n"
        "        if action is None and isinstance(request, dict):\n"
        "            action = request.get('action')\n"
        "        _gov_ev = self.governor.note(action, ok=ok)\n"
        "        if _gov_ev:\n"
        "            self._emit('governor_progress', _gov_ev)\n")
s = s.replace(old1, new1, 1)

# 2) note 签名 + identity 归一化
old2 = ("    def note(self, action, *, write_class=None):\n"
        "        self.steps_used += 1\n"
        "        self.action_attempts += 1\n"
        "        a = str(action or \"\")\n")
assert s.count(old2) == 1, "note anchor"
new2 = ("    def note(self, action, *, write_class=None, ok=None):\n"
        "        self.steps_used += 1\n"
        "        self.action_attempts += 1\n"
        "        if isinstance(action, dict):\n"
        "            action = action.get(\"action\")\n"
        "        a = str(action or \"\")\n"
        "        _ev = None\n")
s = s.replace(old2, new2, 1)

# 3) 只由成功写入进入分类（失败/被拒不得点亮）
old3 = ("        if a == \"write_file\":\n"
        "            self.write_count += 1\n")
assert s.count(old3) == 1, "write anchor"
new3 = ("        if a == \"write_file\":\n"
        "            if ok is False:\n"
        "                self.pending_path = None   # 失败写入：不点亮、不消耗\n"
        "                return None\n"
        "            self.write_count += 1\n")
s = s.replace(old3, new3, 1)

# 4) 点亮时返回 canonical 迁移信息
old4 = ("                self.deliverable_progress = True\n"
        "                self.phase = \"MODIFY\"\n"
        "                return self\n")
assert s.count(old4) == 1, "dp anchor"
new4 = ("                self.deliverable_progress = True\n"
        "                self.phase = \"MODIFY\"\n"
        "                _ev = {\"action\": \"write_file\", \"path\": _p,\n"
        "                       \"write_classification\": cls,\n"
        "                       \"deliverable_progress_before\": False,\n"
        "                       \"deliverable_progress_after\": True,\n"
        "                       \"governor_mode_before\": \"COMMIT_REQUIRED\",\n"
        "                       \"governor_mode_after\": self.mode}\n"
        "                return _ev\n")
s = s.replace(old4, new4, 1)

# 5) note() 末尾返回
old5 = ("        if not self.deliverable_progress:\n"
        "            self.pre_delivery_actions += 1\n"
        "            if was_focus:\n"
        "                self.focus_extra_action_used = True\n"
        "        return self\n")
assert s.count(old5) == 1, "tail anchor"
s = s.replace(old5, old5.replace("        return self\n", "        return _ev\n"), 1)

ast.parse(s)
io.open(W, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] action-identity + success-boundary + canonical observation; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-300:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr


class _WS:
    declared = [{"rel": "src/cli", "is_dir": True}, {"rel": "tests", "is_dir": True}]


class _RT:
    def __init__(self):
        self.ws = _WS()
        self.governor = wr.ExecutionProgressGovernor(
            12, declared=[d["rel"] for d in _WS.declared])
        self.pairs = []
        self.events = []

    def _emit(self, kind, payload, **kw):
        self.events.append((kind, payload))
        return {"event_id": "e"}


def real_write(rt, path, ok=True):
    """复刻生产调用形态（worker_runtime.py:617-619）：action=整个 dict、ok=result['ok']。"""
    rt.governor.note_write_intent(path)
    rt._push(assistant="{}", user="u", kind="write_file", ok=ok, result={"ok": ok},
             action={"action": "write_file", "path": path})


rt = _RT()
real_write(rt, "src/cli/main.py")
print("target: dp=%s mode=%s class=%s ev=%s" % (
    rt.governor.deliverable_progress, rt.governor.mode, rt.governor.writes,
    [e for e in rt.events if e[0] == "governor_progress"]))
assert rt.governor.deliverable_progress is True and rt.governor.mode == "FINALIZE"
assert any(e[0] == "governor_progress" for e in rt.events)

rt2 = _RT()
real_write(rt2, "src/cli/main.py", ok=False)
assert rt2.governor.deliverable_progress is False, "failed write must not light up"

rt3 = _RT()
real_write(rt3, "_locate_scan.py")
assert rt3.governor.deliverable_progress is False and rt3.governor.writes[-1] == "SCRATCH_WRITE"

rt4 = _RT()
real_write(rt4, "tests/test_cli.py")
assert rt4.governor.deliverable_progress is True and rt4.governor.writes[-1] == "TEST_WRITE"
print("[check] success-boundary OK: target/test light up; failed/scratch do not")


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
