#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""契约测试：证明「App 调用的接口与字段」在主机侧真实存在。

App（entry/src/main/ets/pages/Index.ets）读取：
  · GET /api/overview      → transport / agents / consensus / terminal
  · GET /api/access-log    → 服务端访问记录（取证）
本测试在本机起一个临时控制台，逐项断言；不通过则返回非零。
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8799
BASE = "http://127.0.0.1:%d" % PORT


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=10) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def main():
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "dashboard_v2_server.py"),
                            "--host", "127.0.0.1", "--port", str(PORT)],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    checks = []
    try:
        for _ in range(30):
            try:
                get("/api/overview")
                break
            except Exception:                                          # noqa: BLE001
                time.sleep(0.5)
        code, ov = get("/api/overview")
        checks.append(("GET /api/overview -> 200", code == 200, str(code)))
        for key in ("transport", "agents", "consensus"):
            checks.append(("overview 含字段 %s" % key, key in ov, str(type(ov.get(key)).__name__)))
        checks.append(("agents 是数组", isinstance(ov.get("agents"), list), str(len(ov.get("agents") or []))))
        checks.append(("consensus 是对象", isinstance(ov.get("consensus"), dict), str(len(ov.get("consensus") or {}))))
        code2, al = get("/api/access-log")
        checks.append(("GET /api/access-log -> 200", code2 == 200, str(code2)))
        checks.append(("access-log 返回记录（对象或数组）", isinstance(al, (list, dict)), str(len(al))))
        # 受控运行端点：默认关闭（另外用 --allow-run 起的实例才开放）
        try:
            get("/api/run-once?confirm=yes")
            checks.append(("默认关闭时 /api/run-once 应被拒", False, "unexpected 200"))
        except urllib.error.HTTPError as e:
            checks.append(("默认关闭时 /api/run-once 返回 403", e.code == 403, str(e.code)))
        except Exception as e:                                        # noqa: BLE001
            checks.append(("默认关闭时 /api/run-once 返回 403", False, str(e)[:40]))

        # 第 13/14 项：开启 --allow-run 的实例上，端点可跑且写审计
        srv2 = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "dashboard_v2_server.py"),
                                 "--host", "127.0.0.1", "--port", str(PORT + 1), "--allow-run"],
                                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(40):
                try:
                    urllib.request.urlopen("http://127.0.0.1:%d/api/overview" % (PORT + 1), timeout=5)
                    break
                except Exception:                                      # noqa: BLE001
                    time.sleep(0.5)
            with urllib.request.urlopen("http://127.0.0.1:%d/api/run-once?confirm=yes" % (PORT + 1),
                                        timeout=240) as r3:
                body = json.loads(r3.read().decode("utf-8"))
            checks.append(("开启后 /api/run-once -> 200", r3.status == 200, str(r3.status)))
            checks.append(("run-once 返回审计记录",
                           isinstance(body.get("audit"), dict) and body["audit"].get("exit_code") == 0,
                           str(body.get("audit", {}).get("exit_code"))))
            audit = os.path.join(ROOT, "logs", "run-once-audit.jsonl")
            checks.append(("审计文件落盘", os.path.exists(audit),
                           str(os.path.getsize(audit)) + "B" if os.path.exists(audit) else "missing"))
        except Exception as e:                                         # noqa: BLE001
            checks.append(("开启后 /api/run-once -> 200", False, str(e)[:60]))
        finally:
            srv2.terminate()

        # 离线快照与真实接口同构
        snap = os.path.join(ROOT, "ohos-app", "entry", "src", "main", "resources", "rawfile", "overview-snapshot.json")
        if os.path.exists(snap):
            s = json.load(open(snap, encoding="utf-8"))
            for key in ("transport", "agents", "consensus"):
                checks.append(("离线快照含 %s" % key, key in s, str(s.get(key))[:40]))
        else:
            checks.append(("离线快照存在", False, snap))
    finally:
        srv.terminate()
    bad = [c for c in checks if not c[1]]
    for name, ok, detail in checks:
        print("%s %s   %s" % ("PASS" if ok else "FAIL", name, detail))
    print("== %d checks, %d failed ==" % (len(checks), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
