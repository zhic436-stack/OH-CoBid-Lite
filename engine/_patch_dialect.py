"""WORKER_SHELL_DIALECT_MISMATCH 修复：方言可见 + 方言保留在 result + 确定性拒绝 Unix-only 语法。

R24 机械证据：`python -m src.cli --help; echo EXIT=$?` 在 Windows cmd.exe 下 `;` 不是分隔符
⇒ 实际 argv 变成 `['--help;']` ⇒ argparse 报缺参数 exit 2 ⇒ stderr 如实回传但**具误导性**。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()

# ---- 0) 常量 ----
if "SHELL_DIALECT = " not in s:
    s = s.replace('GOVERNOR_VERSION = "execution-progress-governor@1"',
                  'GOVERNOR_VERSION = "execution-progress-governor@1"\n'
                  'SHELL_DIALECT = "cmd.exe"          # Worker run_command 的真实执行方言（Windows）\n'
                  'UNIX_ONLY_TOKENS = (";", "$?", "${")   # cmd.exe 明确不支持、且本次真实踩到的语法', 1)

# ---- 1) @3 model-visible contract 声明方言（@1/@2 prompt 不动） ----
if "shell_dialect = cmd.exe" not in s:
    s = s.replace("SYS_WORKER_V3_FRAME = (",
                  'SYS_WORKER_V3_FRAME = (\n'
                  '    "【run_command 执行方言】shell_dialect = cmd.exe（Windows）。"\n'
                  '    "run_command 使用 Windows cmd.exe 语义：不要使用 Unix shell 语法"\n'
                  '    "（例如 `;`、`$?`、`${...}`、`2>&1`、`|` 管道）。"\n'
                  '    "单条命令即可；需要串联时用 cmd.exe 原生支持的 `&&`。"\n', 1)

# ---- 2) 确定性拒绝 Unix-only 语法（在既有 policy 之前，不执行 subprocess） ----
i = s.find("def command_allowed(")
assert i > 0, "command_allowed"
j = s.find("\n", s.find(":", i) if False else i)
# 找到函数体首行（跳过 docstring）
body_start = s.find("\n", i) + 1
k = body_start
if s[k:].lstrip().startswith('"""'):
    q = s.find('"""', s.find('"""', k) + 3) + 3
    k = s.find("\n", q) + 1
guard = ('    for _t in UNIX_ONLY_TOKENS:\n'
         '        if _t in str(command):\n'
         '            return False, ("SHELL_DIALECT_UNSUPPORTED: cmd.exe 不支持 %r；"\n'
         '                            "请使用单条命令（或 cmd.exe 原生 `&&`）" % (_t,))\n')
if "SHELL_DIALECT_UNSUPPORTED: cmd.exe" not in s:
    s = s[:k] + guard + s[k:]

# ---- 3) result/observation 保留方言 ----
old_ret = ('                return {"ok": obs["exit_code"] == 0, "kind": kind, "command": cmd,\n'
           '                        "exit_code": obs["exit_code"], "stdout": obs["stdout"][:2000],\n'
           '                        "stderr": obs["stderr"][:800]}\n')
assert s.count(old_ret) == 1, "run_command return"
new_ret = ('                return {"ok": obs["exit_code"] == 0, "kind": kind, "command": cmd,\n'
           '                        "shell_dialect": SHELL_DIALECT,\n'
           '                        "exit_code": obs["exit_code"], "stdout": obs["stdout"][:2000],\n'
           '                        "stderr": obs["stderr"][:800]}\n')
s = s.replace(old_ret, new_ret, 1)

old_den = ('                    return {"ok": False, "kind": "DENIED", "command": cmd, "reason": why}\n')
assert s.count(old_den) == 1, "denied return"
s = s.replace(old_den, '                    return {"ok": False, "kind": "DENIED", "command": cmd,\n'
                       '                            "shell_dialect": SHELL_DIALECT, "reason": why}\n', 1)

ast.parse(s)
io.open(W, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] dialect visible + persisted + deterministic rejection; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

print("dialect:", wr.SHELL_DIALECT)
ok, why = wr.command_allowed("python -m src.cli --help; echo EXIT=$?")
print("unix-only ->", ok, why[:70])
assert ok is False and "SHELL_DIALECT_UNSUPPORTED" in why
ok2, why2 = wr.command_allowed("python -m src.cli --help")
print("plain ->", ok2, why2)
assert ok2 is True
assert wr.SHELL_DIALECT in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
assert "shell_dialect = cmd.exe" in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
assert "shell_dialect = cmd.exe" not in wr.SYS_WORKER_V1
assert "shell_dialect = cmd.exe" not in wr.SYS_WORKER_V2


class _RT:
    allow = None
    deny = None

    def __init__(self):
        self.events = []

    def _emit(self, kind, payload, **kw):
        self.events.append((kind, payload))
        return {"event_id": "e"}

    def _run(self, cmd):
        return {"exit_code": 2, "stdout": "", "stderr": "boom: missing args"}


rt = _RT()
out = wr.WorkerRuntime._exec(rt, {"action": "run_command", "command": "python -m src.cli --help"}, "p")
print("exec result keys:", sorted(out.keys()))
assert out["shell_dialect"] == "cmd.exe" and out["exit_code"] == 2
assert out["stderr"] == "boom: missing args" and out["ok"] is False
assert any(e[0] == "run_command" for e in rt.events)
rt2 = _RT()
out2 = wr.WorkerRuntime._exec(rt2, {"action": "run_command", "command": "a; b"}, "p")
assert out2["kind"] == "DENIED" and out2["shell_dialect"] == "cmd.exe"
assert not rt2.events or all(e[0] != "run_command" for e in rt2.events), "no subprocess on rejection"
print("[check] production _exec: 方言保留 + 失败 stderr 可见 + Unix-only 拒绝且不执行")

io.open(os.path.join(BASE, "test_phase4b_shell_dialect.py"), "w",
        encoding="utf-8", newline="\n").write('''"""WORKER_SHELL_DIALECT_MISMATCH：方言可见 / 保留 / Unix-only 拒绝。"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


class _RT:
    allow = None
    deny = None

    def __init__(self):
        self.events = []

    def _emit(self, kind, payload, **kw):
        self.events.append((kind, payload))
        return {"event_id": "e"}

    def _run(self, cmd):
        return {"exit_code": 2, "stdout": "", "stderr": "boom: missing args"}


def test_model_visible_contract_declares_dialect_only_in_v3():
    assert "shell_dialect = cmd.exe" in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
    assert "shell_dialect = cmd.exe" not in wr.SYS_WORKER_V1
    assert "shell_dialect = cmd.exe" not in wr.SYS_WORKER_V2


def test_result_and_observation_carry_dialect_and_stderr():
    rt = _RT()
    out = wr.WorkerRuntime._exec(rt, {"action": "run_command", "command": "pytest -q"}, "p")
    assert out["shell_dialect"] == "cmd.exe"
    assert out["exit_code"] == 2 and out["ok"] is False
    assert out["stderr"] == "boom: missing args"
    ev = [e for e in rt.events if e[0] == "run_command"]
    assert ev and ev[0][1]["command"] == "pytest -q"


def test_successful_command_semantics():
    class _RT2(_RT):
        def _run(self, cmd):
            return {"exit_code": 0, "stdout": "ok", "stderr": ""}

    out = wr.WorkerRuntime._exec(_RT2(), {"action": "run_command", "command": "echo ok"}, "p")
    assert out["ok"] is True and out["exit_code"] == 0
    assert out["stdout"] == "ok" and out["stderr"] == ""


def test_unix_only_syntax_rejected_without_subprocess():
    for cmd in ("python -m src.cli --help; echo EXIT=$?", "echo ${HOME}", "x; y"):
        ok, why = wr.command_allowed(cmd)
        assert ok is False and "SHELL_DIALECT_UNSUPPORTED" in why, cmd
    rt = _RT()
    out = wr.WorkerRuntime._exec(rt, {"action": "run_command", "command": "a; b"}, "p")
    assert out["kind"] == "DENIED" and out["shell_dialect"] == "cmd.exe"
    assert all(e[0] != "run_command" for e in rt.events)


def test_plain_command_still_allowed():
    ok, _ = wr.command_allowed("python -m src.cli --help")
    assert ok is True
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
    print("\n".join(l for l in o.splitlines() if l.startswith(("FAILED", "ERROR")))[:700])
