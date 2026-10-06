"""VDC 阶段级 bounded retry：外部 provider 瞬断不再等价于整把 lifecycle 作废。

R50/R65/R72 的 `TERMINAL: None` 均为 VDC 阶段 `RemoteDisconnected` / 读超时 ⇒ 项目在起点作废。
修法（有界、可观测、fail-closed 不变、不伪造任何 lock/result）：
  * VDC 阶段调用最多 2 次额外重试，仅在 classification ∈ {transient, ambiguous} 时重试；
  * 每次尝试写入 <run_dir>/vdc-stage-attempts.json（attempt / error / classification）；
  * 永久失败或预算耗尽 ⇒ 仍 raise VDCFailClosed（fail-closed 语义不变、不合成 result）。
"""

import ast
import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(BASE, "project_pipeline.py")
s = io.open(P, encoding="utf-8").read()

OLD = """    except Exception as e:                                          # noqa: BLE001
        vdc_err = "%s: %s" % (type(e).__name__, str(e)[:400])

    # VDC 阶段失败 => fail closed 且保留真实原因；不得继续往下把 result.json 缺失
    # 误报成唯一症状（那会掩盖真正的失败）。不伪造 result.json / LOCK_* / terminal。
    if vdc_err is not None:
        raise VDCFailClosed('VDC stage failed: ' + vdc_err)
"""
assert s.count(OLD) == 1, "vdc try anchor"

NEW = """    except Exception as e:                                          # noqa: BLE001
        vdc_err = "%s: %s" % (type(e).__name__, str(e)[:400])

    # ---- VDC 阶段级 bounded retry（外部瞬断不再作废整把 lifecycle） ----
    _vdc_tries = [{"attempt": 1, "error": vdc_err,
                   "classification": (classify_provider_failure(RuntimeError(vdc_err))[0]
                                      if vdc_err else None)}]
    _vdc_budget = int(os.environ.get("DSH_VDC_RETRY_BUDGET", "2"))
    _vdc_i = 0
    while (vdc_err is not None and _vdc_i < _vdc_budget
           and _vdc_tries[-1]["classification"] in ("transient", "ambiguous")):
        _vdc_i += 1
        time.sleep(2.0 * _vdc_i)
        vdc_err = None
        try:
            vdc_runner(runs_root=os.path.join(vdc_root, "run"), objective=objective,
                       forced_level=vdc_forced_level,
                       log=lambda m: (log_lines.append(str(m)), None))
        except Exception as e:                                      # noqa: BLE001
            vdc_err = "%s: %s" % (type(e).__name__, str(e)[:400])
        _vdc_tries.append({"attempt": _vdc_i + 1, "error": vdc_err,
                           "classification": (classify_provider_failure(RuntimeError(vdc_err))[0]
                                              if vdc_err else None)})
    if len(_vdc_tries) > 1:
        _write(os.path.join(run_dir, "vdc-stage-attempts.json"),
               {"attempts": _vdc_tries, "budget": _vdc_budget})

    # VDC 阶段失败 => fail closed 且保留真实原因；不得继续往下把 result.json 缺失
    # 误报成唯一症状（那会掩盖真正的失败）。不伪造 result.json / LOCK_* / terminal。
    if vdc_err is not None:
        raise VDCFailClosed('VDC stage failed: ' + vdc_err)
"""
s = s.replace(OLD, NEW, 1)
ast.parse(s)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
r = subprocess.run([sys.executable, "-m", "py_compile", P], capture_output=True, text=True)
print("[patch] VDC stage-level bounded retry; py_compile rc=%d %s"
      % (r.returncode, r.stderr[-250:] if r.returncode else ""))

sys.path.insert(0, BASE)
import project_pipeline as pp
print("classify RemoteDisconnected ->", pp.classify_provider_failure(
    RuntimeError("UNKNOWN: RemoteDisconnected('x')"))[0])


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
