"""EVIDENCE_COMMAND_CAPABILITY_MISMATCH 修复：证据命令在**提交期**用同一 capability 权威预检。

设计判断（避免脆弱 heuristic）：
  * **不做**"这条 evidence 字符串是不是命令"的自然语言猜测 ⇒ 不引入新的模糊契约。
  * 改为**确定性字段契约**：证据若要以命令形式被 Evidence Gate 执行，必须放在 `evidence_claims[].command`；
    该字段存在时，用**单一权威** `command_allowed` 预检；不合规 ⇒ 作为 submit problem 立刻打回（actionable），
    使 Worker 在**自己的 run 内**就能修好，而不是等到 ReviewGate 预验收才 BLOCKED。
  * ReviewGate / Evidence Gate 标准不变；`|` 不开放；无 CLI 特判；`@1/@2` 不动（这是 Worker 提交契约侧的早失败）。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()

HELPER = '''

# ---- EVIDENCE_COMMAND_CAPABILITY_MISMATCH: 提交期证据命令预检（单一 capability 权威） ----

EVIDENCE_COMMAND_NOT_ALLOWED = "EVIDENCE_COMMAND_NOT_ALLOWED"


def evidence_command_problems(action):
    """检查 submit 的 evidence_claims[].command 是否落在既有 capability policy 内。

    确定性：只看显式字段 `command`；不做自然语言分类。
    """
    problems = []
    claims = (action or {}).get("evidence_claims") or []
    for i, c in enumerate(claims):
        if not isinstance(c, dict):
            continue
        cmd = c.get("command")
        if cmd is None or not str(cmd).strip():
            continue
        allowed, why = command_allowed(str(cmd))
        if not allowed:
            problems.append(
                "%s: evidence_claims[%d].command 不被运行时允许（%s）。"
                "请改用单条可执行命令（cmd.exe 语义；不要使用 | > 2>&1 ; $?），"
                "或把该证据改写成不依赖命令执行的事实陈述。"
                % (EVIDENCE_COMMAND_NOT_ALLOWED, i, why))
    return problems
'''

if "def evidence_command_problems" not in s:
    s = s.rstrip("\n") + HELPER

OLD = ("            if kind == \"submit\":\n"
       "                contract = self._verify_contract(action, before)\n")
assert s.count(OLD) == 1, "submit anchor"
NEW = OLD + ("                for _p in evidence_command_problems(action):\n"
             "                    contract.setdefault(\"problems\", [])\n"
             "                    if _p not in contract[\"problems\"]:\n"
             "                        contract[\"problems\"].append(_p)\n")
s = s.replace(OLD, NEW, 1)

if "evidence_claims 若要以命令形式被执行" not in s:
    s = s.replace("SYS_WORKER_V3_FRAME = (",
                  'SYS_WORKER_V3_FRAME = (\n'
                  '    "【证据命令契约】evidence_claims 若要以命令形式被执行，必须放在 "\n'
                  '    "`command` 字段里，且该命令必须落在 runtime capability policy 内"\n'
                  '    "（cmd.exe 语义；不允许 | > 2>&1 ; $?）。提交期会预检，不合规会被立刻打回。"\n', 1)

ast.parse(s)
io.open(W, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("[patch] evidence-command pre-check; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-300:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

bad = {"action": "submit", "evidence_claims": [
    {"evidence": "比对符号", "command": "rg -n \"x|y\" -g \"!a\""}]}
probs = wr.evidence_command_problems(bad)
print("bad ->", probs[0][:90] if probs else None)
assert probs and wr.EVIDENCE_COMMAND_NOT_ALLOWED in probs[0]
good = {"action": "submit", "evidence_claims": [
    {"evidence": "比对符号", "command": "findstr /s /n /c:\"ProjectRunner\" *.py"}]}
assert wr.evidence_command_problems(good) == []
plain = {"action": "submit", "evidence_claims": [{"evidence": "文件存在且非空"}]}
assert wr.evidence_command_problems(plain) == []
print("[check] 不合规命令被拒（actionable）；合规单命令与纯事实陈述通过")
assert "证据命令契约" in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
assert "证据命令契约" not in wr.SYS_WORKER_V1 and "证据命令契约" not in wr.SYS_WORKER_V2

io.open(os.path.join(BASE, "test_phase4b_evidence_command_policy.py"), "w",
        encoding="utf-8", newline="\n").write('''"""证据命令必须在提交期通过单一 capability 权威预检（R31 first false）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_runtime as wr


def test_pipe_command_is_rejected_with_actionable_reason():
    probs = wr.evidence_command_problems({"action": "submit", "evidence_claims": [
        {"evidence": "比对", "command": "rg -n \\"x|y\\" -g \\"!a\\""}]})
    assert probs and wr.EVIDENCE_COMMAND_NOT_ALLOWED in probs[0]
    assert "单条可执行命令" in probs[0]


def test_allowed_single_command_passes():
    assert wr.evidence_command_problems({"action": "submit", "evidence_claims": [
        {"evidence": "比对", "command": "findstr /s /n /c:\\"ProjectRunner\\" *.py"}]}) == []


def test_fact_only_evidence_passes():
    assert wr.evidence_command_problems({"action": "submit", "evidence_claims": [
        {"evidence": "文件存在且非空"}]}) == []


def test_contract_declared_in_v3_only():
    assert "证据命令契约" in wr.sys_worker(wr.WORKER_PROTOCOL_V3)
    assert "证据命令契约" not in wr.SYS_WORKER_V1
    assert "证据命令契约" not in wr.SYS_WORKER_V2


def test_submit_path_consults_evidence_policy():
    import io
    src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "worker_runtime.py"), encoding="utf-8").read()
    assert "for _p in evidence_command_problems(action):" in src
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
