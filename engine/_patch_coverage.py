"""Round 22：verification coverage 必须机械成立 + REVERIFY 不得死锁。

用户指出的 correctness 边界：
  `pytest/py_compile/compileall` 成功 ≠ 所有 dirty deliverables 已验证
  （`py_compile a.py` 不能覆盖 `b.py`）。
正确规则（确定性、无框架）：
  verification success **+** 命令中**显式点名**的路径对应的 dirty 单元 = verified；
  未被点名的 dirty 单元保持 dirty（不伪造覆盖）。
另外：`REVERIFY_REQUIRED` 至多强制一次（收敛压力≠验收权威；ReviewGate 仍是唯一验收权威）。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()

OLD = """            # acceptance-relevant verification（两种确定性形态，尊重
            # resource authority != acceptance semantics）：
            #   (1) 命令引用声明的交付物路径；或
            #   (2) 命令是对**工作区验证面**的调用（pytest / unittest / py_compile / compileall），
            #       此时它exercises 全部交付物 ⇒ 清除全部 dirty。
            _cmd_l = _cmd.lower()
            _verif_surface = any(k in _cmd_l for k in
                                 ("pytest", "unittest", "py_compile", "compileall"))
            if ok is True and (_touched or _verif_surface):
                _marks = list(_touched) or sorted(self.dirty_paths)
                for _t in _marks:
                    self.verified_paths.add(_t)
                    self.ever_verified.add(_t)
                    self.dirty_paths.discard(_t)
                if not _touched:
                    self.dirty_paths.clear()
                self.post_delivery_verify_seen = True"""
assert s.count(OLD) == 1, "coverage anchor"

NEW = """            # verification coverage 必须**机械成立**：只有命令中**显式点名**的路径
            # （或命令本身引用了声明的交付物路径）所对应的 dirty 单元才算被验证。
            # 反例（必须保持 dirty）：`py_compile a.py` 不覆盖 `b.py`；
            # `pytest tests/foo.py` 不因此覆盖 src/ 下的未点名交付物。
            if ok is True:
                _named = [t.replace(chr(92), "/") for t in
                          re.findall(r"[A-Za-z0-9_][A-Za-z0-9_./" + chr(92) + r"-]*"
                                     r"\\.(?:py|json|md|txt|cfg|ini)", _cmd)]
                _units = set(_touched)
                for _u in list(self.dirty_paths):
                    _us = str(_u).rstrip("/")
                    for _n in _named:
                        if _n == _us or _n.startswith(_us + "/") or _us in _n:
                            _units.add(_u)
                for _t in _units:
                    self.verified_paths.add(_t)
                    self.ever_verified.add(_t)
                    self.dirty_paths.discard(_t)
                if _units:
                    self.post_delivery_verify_seen = True"""
s = s.replace(OLD, NEW, 1)

# REVERIFY 至多强制一次
OLD2 = """    if (a == "submit" and self.deliverable_progress and self.ever_verified
            and self.dirty_paths):
        # 曾验证通过 → 之后又改动 ⇒ 旧验证失效，必须先重新验证再提交
        return False, REVERIFY_REQUIRED"""
assert s.count(OLD2) == 1, "reverify anchor"
NEW2 = """    if (a == "submit" and self.deliverable_progress and self.ever_verified
            and self.dirty_paths and not getattr(self, "_reverify_enforced", False)):
        # 曾验证通过 → 之后又改动 ⇒ 旧验证失效：**至多强制一次**重新验证。
        # 强制满一次后仍允许提交（验收与否由 ReviewGate 裁定，不在此处永久阻塞）。
        self._reverify_enforced = True
        return False, REVERIFY_REQUIRED"""
s = s.replace(OLD2, NEW2, 1)

ast.parse(s)
io.open(W, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] explicit-coverage verification + one-shot REVERIFY; rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

# (a) py_compile a.py 不得覆盖 b.py
g = wr.ExecutionProgressGovernor(40, declared=("src/a.py", "src/b.py"))
g.note_write_intent("src/a.py"); g.note("write_file", ok=True, result={})
g.note_write_intent("src/b.py"); g.note("write_file", ok=True, result={})
g.note("run_command", ok=True, result={"command": "python -m py_compile src/a.py"})
print("after py_compile a.py -> dirty:", g.dirty_paths, "| verified:", g.verified_paths)
assert "src/b.py" in g.dirty_paths, "b.py must stay dirty"
assert "src/a.py" in g.verified_paths
# (b) 点名 b.py 后才清零 → 进入 SUBMIT_REQUIRED
g.note("run_command", ok=True, result={"command": "python -m py_compile src/b.py"})
assert not g.dirty_paths and g.mode == "SUBMIT_REQUIRED"
print("[check] coverage is explicit-path based (no false 'all verified')")
# (c) REVERIFY 至多一次
g2 = wr.ExecutionProgressGovernor(40, declared=("src/cli",))
g2.note_write_intent("src/cli/main.py"); g2.note("write_file", ok=True, result={})
g2.note("run_command", ok=True, result={"command": "python -m py_compile src/cli/main.py"})
g2.note_write_intent("src/cli/main.py"); g2.note("write_file", ok=True, result={})
ok1, why1 = g2.allow_action("submit")
ok2, why2 = g2.allow_action("submit")
print("reverify 1st:", ok1, "| 2nd:", ok2)
assert ok1 is False and "REVERIFY_REQUIRED" in why1
assert ok2 is True, "REVERIFY 不得永久死锁"
print("[check] REVERIFY enforces once, then allows submit (ReviewGate still decides)")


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
