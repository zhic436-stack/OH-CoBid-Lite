"""证据/命令执行环境中和：剔除 run 自身的协议/预算旋钮。

R107 实测（逐字）：T3 的证据 `python -m pytest -q` 在门内 exit 1，且捕捉到的输出含 **6 项失败**
（test_NK1_… 等本项目 Phase 4B 测试）；而同一 workspace 在**无 DSH_* 的壳**里跑同一命令
⇒ `629 passed, 1 skipped`（exit 0）。差异只有 run 自身注入的环境：
  DSH_PLANNER_PROTOCOL=planner-protocol@2 / DSH_WORKER_PROTOCOL=worker-protocol@3 /
  DSH_REPAIR_BUDGET / DSH_REPLAN_BUDGET …
⇒ 证据执行必须代表**仓库自身的 canonical 默认状态**（这才是"no regression"的含义），
   否则会产生与被测交付物无关的**假失败**。

改动（两处同口径，均保持 fail-closed）：
  * review_gate：证据命令执行 env
  * worker_runtime：worker run_command 执行 env
保留 PATH / PYTHONPATH / PYTHONIOENCODING 等；只剔除运行时旋钮。
"""

import ast
import io
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))

HELPER = '''
# ---- 证据/命令执行环境中和（run 旋钮不得污染被测仓库自身的 canonical 默认状态） ----
_RUN_ENV_KNOBS = (
    "DSH_PLANNER_PROTOCOL", "DSH_WORKER_PROTOCOL",
    "DSH_REPAIR_BUDGET", "DSH_REPLAN_BUDGET", "DSH_VDC_RETRY_BUDGET",
    "DSH_PIPELINE_REPAIR_BUDGET", "DSH_PROVIDER_CALL_TIMEOUT", "DSH_PROVIDER_TIMEOUT",
)


def _canonical_child_env(ws_root):
    """子进程 env：剔除 run 自身旋钮，保留 PATH/PYTHONPATH 等。"""
    env = {k: v for k, v in os.environ.items() if k not in _RUN_ENV_KNOBS}
    env["PYTHONPATH"] = str(ws_root) + os.pathsep + env.get("PYTHONPATH", "")
    return env
'''

# ---------------- review_gate ----------------
G = os.path.join(BASE, "review_gate.py")
s = io.open(G, encoding="utf-8").read()
if "_canonical_child_env" not in s:
    m = re.search(r"^# ---------- 第一层：程序预验收", s, re.M)
    assert m, "review_gate anchor"
    s = s[:m.start()] + HELPER.strip() + "\n\n\n" + s[m.start():]

OLD_ENV = '''            _env = dict(os.environ)
            _env["PYTHONPATH"] = ws.root + os.pathsep + _env.get("PYTHONPATH", "")'''
assert s.count(OLD_ENV) == 1, "review_gate env anchor"
s = s.replace(OLD_ENV, "            _env = _canonical_child_env(ws.root)", 1)
ast.parse(s)
io.open(G, "w", encoding="utf-8", newline="\n").write(s)
print("[patch] review_gate: 证据执行 env 已中和")

# ---------------- worker_runtime ----------------
W = os.path.join(BASE, "worker_runtime.py")
w = io.open(W, encoding="utf-8").read()
if "_canonical_child_env" not in w:
    mm = re.search(r"^(class WorkerRuntime.*)$", w, re.M)
    assert mm, "worker_runtime class anchor"
    w = w[:mm.start()] + HELPER.strip() + "\n\n\n" + w[mm.start():]
if "env=_canonical_child_env" not in w:
    # 给 worker 的 run_command 子进程注入中和后的 env（若尚无 env= 参数）
    pat = re.compile(r"(subprocess\.run\((?:[^()]|\([^()]*\))*timeout=self\.command_timeout)(\))", re.S)
    hit = pat.search(w)
    assert hit, "worker run_command anchor"
    seg = hit.group(0)
    assert "env=" not in seg, "worker run_command 已有 env=，跳过"
    w = w[:hit.start()] + seg[:-1] + ", env=_canonical_child_env(self.ws.root))" + w[hit.end():]
ast.parse(w)
io.open(W, "w", encoding="utf-8", newline="\n").write(w)
print("[patch] worker_runtime: run_command env 已中和")

for f in (G, W):
    r = subprocess.run([sys.executable, "-m", "py_compile", f], capture_output=True, text=True)
    print("py_compile %-20s rc=%d %s" % (os.path.basename(f), r.returncode,
                                         r.stderr[-160:] if r.returncode else ""))

# ---------------- 功能性自检 ----------------
sys.path.insert(0, BASE)
os.environ["DSH_WORKER_PROTOCOL"] = "worker-protocol@3"
os.environ["DSH_REPAIR_BUDGET"] = "3"
import review_gate as rg                                                    # noqa: E402
env = rg._canonical_child_env(r"D:\tmp\ws")
print("neutralised:", env.get("DSH_WORKER_PROTOCOL") is None, env.get("DSH_REPAIR_BUDGET") is None)
assert env.get("DSH_WORKER_PROTOCOL") is None and env.get("DSH_REPAIR_BUDGET") is None
assert env["PYTHONPATH"].startswith(r"D:\tmp\ws")
print("[check] 子进程 env 保留 PATH/PYTHONPATH、剔除 run 旋钮")
