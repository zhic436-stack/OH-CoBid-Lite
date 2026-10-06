"""bounded re-plan with issue feedback（R63 first false：DISPATCH_INVALID 直接判死整条 lifecycle）。

R63：计划期确定性契约（资源/证据/验收一致性）在真实 plan 上生效 ⇒ DISPATCH_INVALID；
而 orchestrator 一旦落盘 dispatch.json 就**永久 adopts**（`_dispatch` 首行）⇒ 项目死在 dispatch。
产品语义应为：计划被机械校验拒绝 ⇒ 把 issues **原文回灌** Planner 做**有界**纠错（≤2 次），
全部尝试与结果留 provenance；仍不通过才 fail-closed（不降低任何验收标准、@1 行为不变）。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "planner_dispatch.py")
s = io.open(P, encoding="utf-8").read()

ANCHOR = """    ok = not v["issues"]
"""
assert s.count(ANCHOR) == 1, "ok anchor"

BLOCK = '''    # ---- bounded re-plan：issues 原文回灌（≤ DSH_REPLAN_BUDGET 次），全程留 provenance ----
    _replan = []
    _budget = int(os.environ.get("DSH_REPLAN_BUDGET", "2"))
    _attempt = 0
    while v["issues"] and _attempt < _budget:
        _attempt += 1
        _issues_txt = chr(10).join(
            "- " + str(i.get("kind")) + ": " + str(i.get("detail"))
            + (("（task=" + str(i.get("task_id")) + "）") if i.get("task_id") else "")
            for i in v["issues"])
        _user = (user + chr(10) + chr(10)
                 + "【上一次分解未通过机械校验，请修正后重新输出**完整** JSON】" + chr(10)
                 + _issues_txt)
        log("== P1-A 1b. Re-plan attempt " + str(_attempt)
            + "（issues=" + str(len(v["issues"])) + "）==")
        try:
            _txt2, _usage2 = _call(agent, [{"role": "system", "content": sys_decompose()},
                                           {"role": "user", "content": _user}], chat_fn)
        except Exception as _e:                                 # noqa: BLE001
            _replan.append({"attempt": _attempt, "error": str(_e)[:200]})
            break
        if _RAW_SINK is not None:
            _RAW_SINK(text=_txt2)
        txt = _txt2
        usage = _usage2 or usage
        _tasks2, _cov2 = parse_tasks(txt)
        _tasks2, _shape2 = canonicalize_task_shapes(_tasks2)
        v2 = validate_all(_tasks2, _cov2, scheme, doc, ledger, worker_role=worker_role)
        _replan.append({"attempt": _attempt, "issues_before": len(v["issues"]),
                        "issues_after": len(v2["issues"]),
                        "kinds": [i.get("kind") for i in v2["issues"]][:8]})
        tasks, coverage, v = _tasks2, _cov2, v2
        log("   分解出 " + str(len(tasks)) + " 个任务；剩余 issues=" + str(len(v["issues"])))
        for i in v["issues"]:
            log("   [问题] " + str(i.get("kind")) + " "
                + str(i.get("task_id") or "") + " " + str(i.get("detail") or ""))

'''

s = s.replace(ANCHOR, BLOCK + ANCHOR, 1)

OLD_COST = '''        "cost": {"calls": 1, "usage": usage or {}},
    }'''
assert s.count(OLD_COST) == 1, "cost anchor"
s = s.replace(OLD_COST, '''        "replan": _replan,
        "cost": {"calls": 1 + _attempt, "usage": usage or {}},
    }''', 1)

ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] bounded re-plan; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import planner_dispatch as pd

# 构造一个"第一次坏、第二次好"的 fake planner，验证 re-plan 真的把 issues 回灌并收敛
bad = {"tasks": [{"task_id": "T1", "objective": "x", "deliverables": ["src/cli/"],
                  "resources": ["src/cli/"],
                  "evidence": ['运行 `rg -n "A|B" src/cli/` 确认']}]}
good = {"tasks": [{"task_id": "T1", "objective": "x", "deliverables": ["src/cli/"],
                   "resources": ["src/cli/", "tests/"],
                   "plan_refs": ["实现正式 CLI 薄入口"],
                   "required_capabilities": [],
                   "evidence": ['运行 `python -m pytest tests/ -q` 通过']}]}
seen = {"n": 0}


def fake_chat(agent, messages, temperature=0.2):
    seen["n"] += 1
    import json as _json
    if seen["n"] == 1:
        return _json.dumps(bad), {"input": 1, "output": 1}
    # 断言第二次确实看到了 issues 回灌
    assert "未通过机械校验" in messages[-1]["content"]
    return _json.dumps(good), {"input": 1, "output": 1}


lock = {"state": "LOCK_RESOLVED", "execution_allowed": True,
        "final_scheme": "实现正式 CLI 薄入口", "ledger": []}
doc = {"capabilities": {"worker": ["plan"]}, "agents": {}, "roles": {}}
res = pd.dispatch(lock, doc, {"PL": {"id": "PL"}}, fake_chat, "PL", log=lambda *a: None)
print("status:", res.get("status"), "| replan:", res.get("replan"), "| calls:", res.get("cost"))
assert res.get("status") == pd.DISPATCH_READY, res.get("validation")
assert res.get("replan") and res["replan"][0]["issues_after"] == 0
print("[check] bounded re-plan feeds validator issues back and converges")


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
