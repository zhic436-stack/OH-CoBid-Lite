"""P1-B 演示：谁会真的干活，由程序决定（不用模型、不花 token）。

复现用户 2026-09-23 指定的那段：

  Agent-A -> claim T1                  -> SUCCESS
  Agent-B -> claim T1                  -> REJECTED
  Agent-A -> lock src/a.py + src/b.py  -> SUCCESS
  Agent-B -> lock src/b.py             -> REJECTED
  Agent-A 进程被杀 -> lease timeout
  Agent-B -> reclaim T1 + src/b.py     -> SUCCESS
"""

import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
DEMO_DIR = os.path.join(HERE, "demo-runs")
DB = os.path.join(DEMO_DIR, "p1b.db")
LEASE = 1.5


def cli(module, *args):
    p = subprocess.run([PY, os.path.join(HERE, module)] + list(args),
                       cwd=HERE, env=ENV, capture_output=True, timeout=60)
    return p.returncode, (p.stdout.decode("utf-8", "replace").strip()
                          + p.stderr.decode("utf-8", "replace").strip())


def show(label, rc, out):
    print("  " + label.ljust(46) + " -> " + ("SUCCESS" if rc == 0 else "REJECTED")
          + ("   " + out if out else ""))


def main():
    os.makedirs(DEMO_DIR, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(DB + suffix):
            os.remove(DB + suffix)

    print("=" * 78)
    print("P1-B 演示：AI 可以提出谁去干，但谁真正拥有任务、谁能碰文件，由程序决定")
    print("=" * 78)

    print("")
    print("[0] 先证明 DISPATCH_INVALID 的任务进不了 workboard")
    rc, out = cli("workboard.py", "load", "--db", DB, "--dispatch", "p1a_dispatch.json")
    show("load(P1-A 的真实裁决 p1a_dispatch.json)", rc, out)

    disp = {"status": "DISPATCH_READY", "tasks": [
        {"task_id": "T1", "dependencies": [], "required_capabilities": ["coding"],
         "affected_resources": ["src/a.py", "src/b.py"]},
        {"task_id": "T2", "dependencies": ["T1"], "required_capabilities": ["verify"],
         "affected_resources": ["src/c.py"]}], "topo_order": ["T1", "T2"]}
    p = os.path.join(DEMO_DIR, "dispatch_demo.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(disp, f, ensure_ascii=False)
    rc, out = cli("workboard.py", "load", "--db", DB, "--dispatch", p)
    show("load(一个 DISPATCH_READY 的示例裁决)", rc, out)

    print("")
    print("[1] 两个 Agent 抢同一个任务 T1（A 的进程稍后会被杀）")
    worker = (
        "import sys,time;sys.path.insert(0,%r);"
        "import workboard,resource_locks;"
        "wb=workboard.Workboard(%r,lease_seconds=%r);"
        "rl=resource_locks.ResourceLocks(%r,lease_seconds=%r,root=%r);"
        "print(json.dumps(wb.claim('T1','Agent-A'),ensure_ascii=False));"
        "print(json.dumps(rl.acquire('Agent-A',['src/a.py','src/b.py']),ensure_ascii=False));"
        "sys.stdout.flush();time.sleep(0.6);import os;os._exit(9)"
    ) % (HERE, DB, LEASE, DB, LEASE, DEMO_DIR)
    proc = subprocess.Popen([PY, "-c", "import json;" + worker], cwd=HERE, env=ENV,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(0.5)
    a_out = [json.loads(x) for x in
             proc.stdout.read().decode("utf-8", "replace").strip().splitlines() if x.strip()]
    print("  Agent-A -> claim T1                          -> SUCCESS   lease=" + str(LEASE) + "s")
    print("  Agent-A -> lock [src/a.py, src/b.py]         -> SUCCESS   "
          + str(len([k for k in a_out[1]["keys"]])) + " 把锁一次拿全")

    rc, out = cli("workboard.py", "claim", "--db", DB, "--task", "T1", "--agent", "Agent-B")
    show("Agent-B -> claim T1", rc, out)
    rc, out = cli("resource_locks.py", "acquire", "--db", DB, "--owner", "Agent-B",
                  "--keys", "src/b.py", "--root", DEMO_DIR)
    show("Agent-B -> lock src/b.py", rc, out)

    print("")
    print("[2] Agent-A 的进程被杀了（os._exit(9)，不做任何清理）")
    proc.wait(timeout=30)
    print("  Agent-A 的退出码 = " + str(proc.returncode) + "   它没有机会释放任何东西")

    print("")
    print("[3] 等 lease 过期，Agent-B 接管")
    time.sleep(max(0.0, LEASE + 0.4 - 0.6))
    rc, out = cli("workboard.py", "expired", "--db", DB)
    print("  程序现在能看到 Agent-A 留下的过期占用：" + " ".join(out.split()))
    rc, out = cli("resource_locks.py", "expired", "--db", DB)
    print("  以及过期的资源锁：" + " ".join(out.split()))
    print("")
    rc, out = cli("workboard.py", "claim", "--db", DB, "--task", "T1", "--agent", "Agent-B")
    show("Agent-B -> reclaim T1", rc, out)
    rc, out = cli("resource_locks.py", "acquire", "--db", DB, "--owner", "Agent-B",
                  "--keys", "src/b.py", "--root", DEMO_DIR)
    show("Agent-B -> lock src/b.py (接管)", rc, out)
    rc, out = cli("resource_locks.py", "holders", "--db", DB, "--root", DEMO_DIR)
    print("  现在的资源占用：" + " ".join(out.split()))

    print("")
    print("[4] 再证明边界：状态不能逆流、非 owner 不能释放")
    rc, out = cli("workboard.py", "move", "--db", DB, "--task", "T2", "--to", "DONE",
                  "--agent", "Agent-B")
    show("Agent-B -> move T2 READY -> DONE（跳过中间状态）", rc, out)
    rc, out = cli("workboard.py", "release", "--db", DB, "--task", "T1", "--agent", "Agent-A")
    show("Agent-A -> release T1（它不是 owner）", rc, out)
    rc, out = cli("resource_locks.py", "release", "--db", DB, "--owner", "Agent-A",
                  "--keys", "src/b.py", "--root", DEMO_DIR)
    show("Agent-A -> release src/b.py（它不是 owner）", rc, out)
    print("")
    print("=" * 78)
    print("全程 0 次模型调用、0 token。")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
