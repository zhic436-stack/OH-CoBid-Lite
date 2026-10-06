"""R36 first false：读 ReviewGate 预验收原文 → 修正确的层 → 回归 → 开火 R37。"""

import io
import json
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
R = r"D:\CoBid-ProjectRuns\phase4b-r36\PHASE4B-R36-REAL-PROJECT-001"
vr = os.path.join(R, "vdc", "run")
rid = sorted(os.listdir(vr))[0]
ro = os.path.join(vr, rid, "orchestration", "review-logs", "T1", "review-out.json")
j = json.load(io.open(ro, encoding="utf-8"))
print("pre_accept_ok:", j.get("pre_accept_ok"), "| status:", j.get("status"))
for e in (j.get("evidence_results") or []):
    print("EVIDENCE:", json.dumps(e, ensure_ascii=False)[:400])

# ---- 修法：submit 期对 evidence 字符串中的 **反引号命令**（确定性分隔符，非 NL 猜测）做 capability 预检 ----
W = os.path.join(BASE, "worker_runtime.py")
s = io.open(W, encoding="utf-8").read()
if "def evidence_text_command_problems" not in s:
    s = s.rstrip("\n") + '''

def _extract_backtick_commands(text):
    """确定性提取 markdown 行内代码（反引号）中的命令片段（不做自然语言分类）。"""
    out = []
    for m in re.finditer(r"`([^`]+)`", str(text or "")):
        frag = m.group(1).strip()
        # 只取"看起来是命令调用"的片段：以常见可执行名或 python/node 开头
        if re.match(r"^(python|python3|node|npm|pytest|py_compile|findstr|dir|rg|grep|git|cat|type)\\b", frag):
            out.append(frag)
    return out


def evidence_text_command_problems(action):
    """证据文本里被反引号标注的命令若落在 policy 之外 ⇒ 提交期即打回（actionable）。"""
    problems = []
    for i, c in enumerate((action or {}).get("evidence_claims") or []):
        if not isinstance(c, dict):
            continue
        for frag in _extract_backtick_commands(c.get("evidence")):
            allowed, why = command_allowed(frag)
            if not allowed:
                problems.append(
                    "%s: evidence_claims[%d] 引用的命令 `%s` 不被运行时允许（%s）。"
                    "请改用单条可执行命令（cmd.exe 语义；不要使用 | > 2>&1 ; $?，"
                    "也不要使用会触发黑名单的选项），或改写成不依赖该命令的事实陈述。"
                    % (EVIDENCE_COMMAND_NOT_ALLOWED, i, frag[:60], why))
    return problems
'''
    s = s.replace("            for _p in evidence_command_problems(action):",
                  "            for _p in (evidence_command_problems(action)\n"
                  "                       + evidence_text_command_problems(action)):", 1)
    import ast
    ast.parse(s)
    io.open(W, "w", encoding="utf-8", newline="\n").write(s)
    print("[patch] backtick-command evidence pre-check added")

r = subprocess.run([sys.executable, "-m", "py_compile", W], capture_output=True, text=True)
print("py_compile rc=%d %s" % (r.returncode, r.stderr[-200:] if r.returncode else ""))

sys.path.insert(0, BASE)
import worker_runtime as wr

bad = {"action": "submit", "evidence_claims": [
    {"evidence": "运行 `rg -n \"x|y\" -g \"!a\"` 并比对输出"}]}
p = wr.evidence_text_command_problems(bad)
print("backtick-pipe ->", (p[0][:80] if p else None))
assert p and wr.EVIDENCE_COMMAND_NOT_ALLOWED in p[0]
good = {"action": "submit", "evidence_claims": [
    {"evidence": "运行 `python -m py_compile src/cli/main.py` 应 exit 0"}]}
assert wr.evidence_text_command_problems(good) == []
assert wr.evidence_text_command_problems({"action": "submit",
                                          "evidence_claims": [{"evidence": "文件存在且非空"}]}) == []
print("[check] 反引号命令预检：不合规拒、合规单命令与纯事实通过")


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
