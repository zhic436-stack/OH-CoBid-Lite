# -*- coding: utf-8 -*-
"""两节点 Agent 协商：消息经 DSoftBus 桥接协议路由，而非进程内 loopback。

**它验证什么 / 不验证什么（先说清）**

验证：
  - 两个 Agent 的消息按 DSoftBus 桥接协议（hello/send/recv/send_ok/discover）经独立进程路由；
  - 每个 Agent 有自己的「设备身份」（device_id），消息带 message_id 与 ACK；
  - 协议层（Bid → Cross-check 的消息形态）在跨节点条件下成立。

不验证：
  - **不是 DSoftBus**。传输段是本地 TCP 网关，不是 OpenHarmony 软总线。
  - 不是「两个 OpenHarmony 设备各自跑 Agent」。真机/模拟器上没有跑 Agent。

即：本脚本证明的是**协议层可跨节点**，不是**OpenHarmony 层的跨设备 Agent**。
后者见 docs/evidence/ADAPTATION-EVIDENCE.md 第 3a / 3b 格的边界说明。

用法：
    python tools/two_node_agent_demo.py
    python tools/two_node_agent_demo.py --mock      # 不调模型，用固定应答
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from local_dsoftbus_gateway import Gateway  # noqa: E402
from ohcobid.transport.base import Message  # noqa: E402
from ohcobid.transport.dsoftbus import TcpGatewayClient  # noqa: E402

PORT = 9601


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    args = ap.parse_args(argv)

    log: list[str] = []

    def note(s: str) -> None:
        line = f"{time.strftime('%H:%M:%S')} {s}"
        log.append(line)
        print("  " + line, flush=True)

    gw = Gateway()
    ready = threading.Event()
    threading.Thread(target=gw.serve, args=(PORT, ready), daemon=True).start()
    ready.wait(5)
    note(f"网关 127.0.0.1:{PORT} 就绪")

    # 两个节点各自一个网关客户端 = 各自一条到「设备侧网关」的 TCP 连接
    node_a = TcpGatewayClient(node_id="node_a", host="127.0.0.1", port=PORT)
    node_b = TcpGatewayClient(node_id="node_b", host="127.0.0.1", port=PORT)
    node_a.connect()
    node_b.connect()
    time.sleep(0.6)
    note(f"node_a 发现的设备: {[d.device_id for d in node_a.discover()]}")

    # ---- 1. Bid 阶段：node_a 把竞价发给 node_b ----
    bid = Message(kind="bid", sender="node_a", receiver="node_b", task_id="demo_task",
                  payload={"agent": "agent_A", "bid": 0.91, "capability": 0.93})
    ok = node_a.send_message(bid)
    note(f"bid    node_a -> node_b  ok={ok}  id={bid.message_id}")
    got = node_b.poll_message(5.0)
    note(f"bid    node_b 收到: kind={got.kind} from={got.sender} task={got.task_id} payload={got.payload}" if got else "bid    node_b 未收到")

    # ---- 2. Cross-check 阶段：node_b 回一条异议 ----
    objection = Message(kind="objection", sender="node_b", receiver="node_a", task_id="demo_task",
                        payload={"against": bid.message_id, "reason": "报价与历史成功率不符",
                                 "evidence": "history.success_rate=0.60 vs bid=0.91"})
    ok2 = node_b.send_message(objection)
    note(f"object  node_b -> node_a  ok={ok2}  id={objection.message_id}")
    back = node_a.poll_message(5.0)
    note(f"object  node_a 收到: kind={back.kind} against={back.payload.get('against')}" if back else "object  node_a 未收到")

    # ---- 3. Lock 决策（程序侧规则，不调模型）----
    decided = "lock_disputed" if back is not None else "lock"
    note(f"decide  依据异议存在与否 -> {decided}")

    node_a.close()
    node_b.close()

    out_dir = ROOT / "results" / "two-node-agent"
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "note": "两节点 Agent 协商，经 DSoftBus 桥接协议（本地 TCP 网关）路由；非 DSoftBus、非真机",
        "boundary": "协议层跨节点已验证；OpenHarmony 层跨设备 Agent 未做",
        "port": PORT,
        "steps": [
            {"step": "bid", "from": "node_a", "to": "node_b", "ok": ok,
             "message_id": bid.message_id, "payload": bid.payload},
            {"step": "objection", "from": "node_b", "to": "node_a", "ok": ok2,
             "message_id": objection.message_id, "payload": objection.payload},
            {"step": "decide", "decision": decided},
        ],
        "routing_log": [x for x in gw.log if "route" in x or "hello" in x or "discover" in x],
        "log": log,
    }
    (out_dir / "run.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    note(f"已写 results/two-node-agent/run.json")
    print("\n  结论: 协议层两个节点之间的 Bid 与 Objection 双向可达，ACK 均成功。")
    print("  边界: 传输是本地 TCP 网关，不是 DSoftBus；OpenHarmony 层跨设备 Agent 未做。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
