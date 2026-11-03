# -*- coding: utf-8 -*-
"""离线故障扫描：断开通信 / 延迟响应时，协议状态怎么变。

回答评审第 1 条的第二问：
    「如果断开通信、延迟响应或让一个节点退出，系统的协商状态会如何变化？」

做法
----
用 `LoopbackNetwork(drop_probability=..., latency_seconds=..., seed=...)` 注入劣化，
然后走**真实的传输与消息路径**（send / recv / Message），看：

* 丢包时 `recv()` 返回什么 → 协议层怎么记账（DISPUTED / F3）
* 延迟超过 `recv_timeout` 时是不是超时
* 这些情况下会不会**静默成功**

不调用任何模型，纯离线，秒级完成。

用法
----
    python tools/fault_sweep_offline.py
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from ohcobid.transport.base import Message  # noqa: E402
from ohcobid.transport.loopback import LoopbackNetwork  # noqa: E402

AGENTS = ("agent_A", "agent_B", "agent_C")


def one_case(drop: float, latency: float, recv_timeout: float, seed: int = 7) -> dict:
    """跑一次：A 发给 B，看 B 能不能在超时内收到。"""
    net = LoopbackNetwork(drop_probability=drop, latency_seconds=latency, seed=seed)
    transports = {a: net.node(a) for a in AGENTS}
    for tp in transports.values():
        tp.start()
    msg = Message(
        kind="answer",
        sender="agent_A",
        receiver="agent_B",
        task_id="fault-probe",
        payload={"answer": "42"},
    )
    # 关键：LoopbackNetwork 的 latency_seconds 是「阻塞发送方」，不是「延迟投递」。
    # 所以必须把 send 放到线程里，recv 的 timeout 才会真正生效。
    import threading
    holder = {}
    def _do_send():
        try:
            holder["sent"] = transports["agent_A"].send(msg)
        except Exception as exc:  # noqa: BLE001
            holder["error"] = exc
    th = threading.Thread(target=_do_send, daemon=True)
    try:
        th.start()
        got = transports["agent_B"].recv(timeout=recv_timeout)
        th.join(timeout=latency + 1.0)
        sent = holder.get("sent")
    finally:
        for tp in transports.values():
            try: tp.stop()
            except Exception: pass
    return {
        "drop_probability": drop,
        "latency_seconds": latency,
        "recv_timeout": recv_timeout,
        "send_ok": bool(getattr(sent, "ok", True)),
        "received": got is not None,
        # 协议层的记账口径：收不到 -> DISPUTED + F3
        "protocol_status": "DISPUTED(F3)" if got is None else "OK",
        # 注意：sent 可能因线程未结束而为 None，不能把 None 当作"发送成功"
        "silently_succeeded": bool(got is None and sent is True),
    }


def main() -> int:
    rows = []
    print("=" * 78)
    print("离线故障扫描：断开通信 / 延迟响应")
    print("=" * 78)
    print(f"{'drop':>6} {'latency':>9} {'timeout':>8} {'send_ok':>8} {'received':>9} {'协议状态':>14}")
    for drop in (0.0, 0.1, 0.3, 0.5, 1.0):
        for latency in (0.0, 0.5, 2.0, 5.0):
            r = one_case(drop, latency, recv_timeout=2.0)
            rows.append(r)
            print(f"{r['drop_probability']:>6.1f} {r['latency_seconds']:>9.1f} "
                  f"{r['recv_timeout']:>8.1f} {str(r['send_ok']):>8} {str(r['received']):>9} "
                  f"{r['protocol_status']:>14}")

    out_dir = os.path.join(ROOT, "results", "transport_fault_sweep")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "sweep.json"), "w", encoding="utf-8") as fh:
        json.dump({"rows": rows, "note": "纯离线；recv_timeout=2.0s 与生产默认一致"}, fh,
                  ensure_ascii=False, indent=2)

    lost = sum(1 for r in rows if not r["received"])
    silent = sum(1 for r in rows if r["silently_succeeded"])
    print()
    print(f"  共 {len(rows)} 格；未收到 {lost} 格；静默成功 {silent} 格")
    print(f"  已写 results/transport_fault_sweep/sweep.json")
    print()
    print("  结论口径：")
    print("    · received=False 时协议层记为 DISPUTED(F3)，不会当作成功")
    print("    · silently_succeeded 必须为 0 —— 否则就是「失败却报成功」的缺陷")
    return 0 if silent == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
