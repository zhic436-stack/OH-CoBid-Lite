"""通用修法：机器可校验资源契约（Planner@2）+ dispatch 期 fail-closed 校验。

根因（R18 机械证据）：Planner 的 `affected_resources`/`deliverables` 是**自然语言描述**
（"CLI 入口文件"、"ProjectRunner 调用点"），而 `Workspace._declared_ok(rel)` 比对的是
**具体 workspace 相对路径** ⇒ 任何具体写入都必然 `NOT_DECLARED` ⇒ Worker 结构上无法交付。

设计（通用、确定性、可审计；无 workload 特判、无自然语言 fuzzy 授权）：
  1. 资源声明必须是**机器可校验形式**：目录前缀（以 `/` 结尾）或带扩展名的相对路径；
     禁止自然语言描述（判据是语法性的：出现空格 ⇒ 不是路径）。
  2. dispatch 期**确定性校验**：不合规 ⇒ `RESOURCE_INTENT_NOT_MACHINE_CHECKABLE` fail closed，
     在 Worker 消耗预算之前就把契约错误暴露出来（程序控制秩序）。
  3. 授权语义不变：仍然只允许目录前缀内 / 精确路径（`_declared_ok` 不动，sandbox 不放宽）。
"""

import ast
import io
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "planner_dispatch.py")
s = io.open(P, encoding="utf-8").read()

HELPER = '''

# ================= 机器可校验资源契约（通用） =================

RESOURCE_NOT_MACHINE_CHECKABLE = "RESOURCE_INTENT_NOT_MACHINE_CHECKABLE"

# 判据是**语法性**的，不做自然语言理解：
#   * 资源 token 不得含空白或换行（路径不会含空格时才是机器可校验的）
#   * 必须是目录前缀（以 / 结尾）或带扩展名的相对路径
#   * 不得含通配符（避免"看起来像路径"的模糊授权）
_MACHINE_RESOURCE_RE = re.compile(r"^[^\\s]+$")
_BAD_RESOURCE_CHARS = ("*", "?", "\\u2026")


def resource_is_machine_checkable(token):
    """该资源声明能否被 Workspace 授权层**确定性地**使用。"""
    t = str(token or "").strip()
    if not t:
        return False
    if not _MACHINE_RESOURCE_RE.match(t):
        return False
    if any(c in t for c in _BAD_RESOURCE_CHARS):
        return False
    if t.endswith("/"):
        return len(t) > 1
    if t.startswith("/") or t.startswith("../") or ".." in t.split("/"):
        return False
    last = t.rsplit("/", 1)[-1]
    return "." in last and not last.startswith(".")


def check_resource_intents(tasks):
    """返回 [{task_id, field, value, kind}]；空列表表示全部机器可校验。"""
    issues = []
    for t in tasks or []:
        if not isinstance(t, dict):
            continue
        tid = t.get("task_id")
        for field in ("deliverables", "affected_resources"):
            for v in (t.get(field) or []):
                if not resource_is_machine_checkable(v):
                    issues.append({"kind": RESOURCE_NOT_MACHINE_CHECKABLE,
                                   "task_id": tid, "field": field, "value": str(v)[:120]})
    return issues
'''

if "def resource_is_machine_checkable" not in s:
    s = s.rstrip("\n") + HELPER

# ---- Planner@2 契约：声明必须是机器可校验形式 ----
anchor = "SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + ("
assert s.count(anchor) == 1, "v2 anchor"
CONTRACT = '''SYS_DECOMPOSE_V2 = SYS_DECOMPOSE_V2 + (
    "【资源声明硬契约】deliverables 与 affected_resources 必须是**机器可校验形式**："
    "workspace 相对路径（含扩展名，如 `tests/test_x.py`）或目录前缀（以 `/` 结尾，如 `tests/`）。 "
    "禁止自然语言描述（例如「CLI 入口文件」「调用点」「相关源文件」）——"
    "含空白的描述会被确定性 validator 拒绝，任务是 DISPATCH_INVALID。 "
    "需要 Worker 自行决定最终文件名时，请声明**目录前缀**（如 `tests/` 或 `.` 表示 workspace 根），"
    "而不是描述性短语；不要声明整个仓库，只声明本任务真正需要的目录或文件。"
)
'''
s = s.replace(anchor, CONTRACT + anchor, 1)

# ---- dispatch 校验：不合规 ⇒ fail closed ----
va = s.find("def validate_tasks")
assert va > 0, "validate_tasks not found"
RET = s.find("return {\"issues\": issues", va)
assert RET > 0, "issues return not found"
line_start = s.rfind("\n", 0, RET) + 1
indent = s[line_start:RET]
s = s[:line_start] + indent + 'issues.extend(check_resource_intents(tasks))\n' + s[line_start:]

ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] machine-checkable resource contract wired; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-300:] if r.returncode else ""))

sys.path.insert(0, BASE)
import importlib
import planner_dispatch as pd
importlib.reload(pd)

cases = [
    ("CLI 入口文件", False), ("ProjectRunner 调用点", False), ("相关源文件", False),
    ("tests/test_cli.py", True), ("tests/", True), (".", False),
    ("cli.py", True), ("1-1-v1-freeze-result.md", True), ("**/*.py", False),
    ("tests/*.py", False),
]
for tok, want in cases:
    got = pd.resource_is_machine_checkable(tok)
    assert got is want, "%r expect %s got %s" % (tok, want, got)
print("[check] resource classifier: R18 的两种声明被拒、路径/目录前缀被接受")
bad = pd.check_resource_intents([{"task_id": "T1", "deliverables": ["CLI 入口文件"],
                                  "affected_resources": ["ProjectRunner 调用点"]}])
assert len(bad) == 2 and bad[0]["kind"] == pd.RESOURCE_NOT_MACHINE_CHECKABLE
print("[check] R18 形状 ⇒ 2 条 fail-closed issue（dispatch 期即可拒）")
print("[check] v1 提示词未变:", "资源声明硬契约" not in pd.SYS_DECOMPOSE)
print("[check] v2 含硬契约:", "资源声明硬契约" in pd.sys_decompose(pd.PLANNER_PROTOCOL_V2))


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
