"""EVIDENCE_NO_CANONICAL_EFFECT：让"桩 composition"无法通过验收（R81 的真实缺口）。

R81 机械证据：交付 CLI 在外部 run_root 下 **exit 0 但 run_root 为空**（无 pipeline-result.json /
vdc/ / artifacts/）⇒ 它驱动的是本地桩，而非 canonical ProjectRunner。而 pre-accept 只检查 exit code，
无法区分"真实委派"与"桩返回成功"。

修法（确定性、客观、可复核、不新增 authority、不降标准）：
  若某条证据命令调用 CLI 并显式带 `--run-root X` 与 `--run-id Y`，则执行后**必须**在
  `X/Y` 下出现 canonical 产物（pipeline-result.json 或 artifacts/project-result.json 或 vdc/）；
  否则记 `EVIDENCE_NO_CANONICAL_EFFECT`（blocking，进入既有 repair/反馈闭环）。
  桩 composition 不可能产出这些 ⇒ 该判据对"是否真正复用 canonical 组合"是机械可判的。
"""

import ast
import io
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
G = os.path.join(BASE, "review_gate.py")
s = io.open(G, encoding="utf-8").read()

HELPER = '''

# ---- stub-proof：证据命令必须产生 canonical 效应 ----

EVIDENCE_NO_CANONICAL_EFFECT = "EVIDENCE_NO_CANONICAL_EFFECT"


def _cli_run_root_args(cmd):
    """从命令中解析 --run-root / --run-id 的取值（确定性）。"""
    t = str(cmd or "")
    rr = re.search(r"--run-root[=\\s]+([^\\s\\"']+)", t)
    ri = re.search(r"--run-id[=\\s]+([^\\s\\"']+)", t)
    return (rr.group(1) if rr else None, ri.group(1) if ri else None)


def canonical_effect_ok(run_root, run_id, ws_root):
    """执行后是否存在 canonical 产物（相对 workspace 解析 run_root）。"""
    if not run_root or not run_id:
        return True                      # 未显式指定 ⇒ 不适用该判据
    base = run_root if os.path.isabs(run_root) else os.path.join(ws_root, run_root)
    target = os.path.join(base, run_id)
    checks = [os.path.join(target, "pipeline-result.json"),
              os.path.join(target, "artifacts", "project-result.json"),
              os.path.join(target, "vdc")]
    return any(os.path.exists(c) for c in checks)
'''

if "def canonical_effect_ok" not in s:
    s = s.rstrip("\n") + HELPER

ANCHOR = """            p = subprocess.run(ev, shell=True, cwd=ws.root, capture_output=True,
                               timeout=300, env=_env)
"""
assert s.count(ANCHOR) == 1, "exec anchor"
NEW = ANCHOR + """            _rr, _ri = _cli_run_root_args(ev)
            if (p.returncode == 0 and _rr and _ri
                    and not canonical_effect_ok(_rr, _ri, ws.root)):
                # exit 0 但没有任何 canonical 产物 ⇒ 该 CLI 未真正驱动 canonical 组合
                ev_results[-1]["passed"] = False
                ev_results[-1]["output"] = (str(ev_results[-1].get("output"))[:400]
                                            + " | NO_CANONICAL_EFFECT: run_root/run_id 下无 canonical 产物")
                issues.append({"kind": EVIDENCE_NO_CANONICAL_EFFECT, "severity": "blocking",
                               "detail": ("证据命令 %s 虽 exit 0，但在 %s/%s 下**无任何 canonical 产物**"
                                          "（pipeline-result.json / artifacts/project-result.json / vdc/）"
                                          "—— 说明它未真正调用 canonical ProjectRunner/canonical composition，"
                                          "而是自建了桩入口" % (str(ev)[:80], _rr, _ri))})
"""
s = s.replace(ANCHOR, NEW, 1)

ast.parse(s)
io.open(G, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", G], capture_output=True, text=True)
print("[patch] stub-proof evidence post-condition; rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import review_gate as rg
import tempfile

print("parse:", rg._cli_run_root_args("python -m src.cli --objective o --run-root runs --run-id r1"))
assert rg._cli_run_root_args("python -m src.cli --run-root runs --run-id r1") == ("runs", "r1")
empty = tempfile.mkdtemp(prefix="stubprobe_")
print("stub run_root effect ok?", rg.canonical_effect_ok("runs", "r1", empty))
assert rg.canonical_effect_ok("runs", "r1", empty) is False     # 桩：无产物 ⇒ 判不通过
real = tempfile.mkdtemp(prefix="realprobe_")
os.makedirs(os.path.join(real, "runs", "r1", "vdc"), exist_ok=True)
assert rg.canonical_effect_ok("runs", "r1", real) is True       # 真实：有 vdc/ ⇒ 通过
assert rg.canonical_effect_ok(None, None, empty) is True        # 未指定 ⇒ 不适用
print("[check] stub-proof 判据：无 canonical 产物 ⇒ 不通过；有 vdc/ ⇒ 通过")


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
