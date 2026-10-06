"""2-1 one-command 驱动器：一个命令跑完 VDC→…→SUCCESS（fake provider，0 真实调用）。

    python run_orchestration_fake.py

它**不是** demo 脚本：它内部只调用 `orchestrator.Orchestrator.run()` 一次，
之后 A→B→C 的 claim / 资源锁 / Worker / REVIEW / DONE / 依赖推进全部由程序自动完成。
被替换的只有 `gateway.request.urlopen` 这一层（provider 边界）。
"""

import contextlib
import json
import os
import socket
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gateway                              # noqa: E402
import orchestrator as orch                 # noqa: E402
from test_orchestration import (FakeProvider, make_env, board_of)   # noqa: E402

SENTINEL = "__ORCH_RESULT__"


def main():
    tmp = Path(tempfile.mkdtemp(prefix="orch-fake-"))
    env = make_env(tmp)
    prov = FakeProvider()
    gateway.request.urlopen = prov.urlopen      # ← 唯一被替换的东西

    def _tripwire(*a, **kw):                    # pragma: no cover
        raise AssertionError("发生了真实网络连接")

    socket.socket.connect = _tripwire
    socket.socket.connect_ex = _tripwire

    o = orch.Orchestrator(run_dir=env["run_dir"], workspace=env["ws"], doc=env["doc"],
                          agents=env["agents"], planner_id="deepseek-chat",
                          planner_chat_fn=env["planner_chat_fn"], worker_model="deepseek-chat",
                          reviewer_model="gpt-5.5", pack="legacy", steps=6)
    # 组件自己的进度日志走 stderr，保证 stdout 上**只有**一份机器可读结果
    with contextlib.redirect_stdout(sys.stderr):
        res = o.run()

    board = board_of(env)
    task_seq = {}
    for r in board.all_tasks():
        task_seq[r["task_id"]] = [[h.get("event") or "TRANSITION", h.get("state")]
                                  for h in json.loads(r.get("history") or "[]")]
    ws = Path(env["ws"])
    payload = {
        "outcome": res["outcome"]["status"],
        "outcome_detail": res["outcome"],
        "board_states": {r["task_id"]: r["state"] for r in board.all_tasks()},
        "task_transition_sequence": task_seq,
        "artifacts": {p: (ws / p).read_text(encoding="utf-8")
                      for p in ("sandbox/a.txt", "sandbox/b.txt", "sandbox/verify.log")
                      if (ws / p).exists()},
        "provider_calls": {"worker": len([c for c in prov.calls if c["kind"] == "worker"]),
                           "reviewer": len([c for c in prov.calls if c["kind"] == "reviewer"])},
        "real_provider_calls": res["real_provider_calls"],
        "max_active_workers": res["max_active_workers"],
        "exactly_once_claim": res["exactly_once_claim"],
        "recovery_principle": res["recovery_principle"],
        "journal_steps": [s["step_id"] for s in o.journal.valid_steps()],
        "journal_final_status": (o.journal._manifest or {}).get("status"),
        "run_dir": env["run_dir"],
    }
    print(SENTINEL)
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if res["outcome"]["status"] == orch.SUCCESS else 1


if __name__ == "__main__":
    sys.exit(main())
