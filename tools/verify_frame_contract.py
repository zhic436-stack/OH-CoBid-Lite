# -*- coding: utf-8 -*-
"""A-3 消息契约的字节级验证（GLM 清单 A-3）。

GLM A-3：「消息契约 ArkTS 化：四种消息 schema + 与 Python 相同分帧
（4 字节大端 + UTF-8 JSON）→ 产物：与 Python 端**字节级互通**的收发测试」

## 这个脚本验证什么

它不跑 ArkTS（跑不了），而是**逐字节验证两端的契约是否同构**：

1. **用 Python 的 `struct.Struct(">I")` 生成帧**，打印十六进制
2. **解析 ArkTS 源码**，确认它用的是同一套规则：
   - `setUint32(0, ..., false)` —— 大端
   - `MAX_FRAME_BYTES = 1 << 20` —— 上限一致
   - `TextEncoder().encode(JSON.stringify(...))` —— UTF-8 JSON
3. **对四种消息各生成一次**，比对长度前缀与 payload 长度

**这不是「ArkTS 真的收到了」，是「两端的字节规则同构」。**
前者需要两台设备，后者可以在这里证明。

用法：

    python tools/verify_frame_contract.py
"""

from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATEWAY = ROOT / "ohos-app" / "ohcobid-framework" / "src" / "main" / "ets" / "DSoftBusGateway.ets"
PY_GATEWAY = ROOT / "tools" / "local_dsoftbus_gateway.py"

_HEADER = struct.Struct(">I")
MAX_FRAME = 1 << 20

#: 四种消息（对应桥接协议的 hello / send / recv / send_ok 加上 devices / discover）
MESSAGES = {
    "hello": {"kind": "hello", "node_id": "node_1", "agent_id": "agent_A"},
    "discover": {"kind": "discover"},
    "devices": {"kind": "devices", "devices": [
        {"device_id": "dev-1", "device_name": "MatePad", "device_type": "tablet",
         "network_id": "net-1", "trusted": True},
    ]},
    "send": {"kind": "send", "message": {
        "message_id": "msg-abc123", "sender": "agent_A", "receiver": "agent_B",
        "vdr": "bid", "task": "route-decision", "payload": "highway-fastest",
    }},
    "send_ok": {"kind": "send_ok", "message_id": "msg-abc123", "ok": True},
    "recv": {"kind": "recv", "from": "agent_A", "message": {
        "message_id": "msg-abc123", "sender": "agent_A", "receiver": "agent_B",
    }},
}


def encode(payload: dict) -> bytes:
    """与 Python 侧完全一致的分帧。"""
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _HEADER.pack(len(body)) + body


def decode_frames(buf: bytes) -> list[dict]:
    """与 ArkTS 的 `FrameReader.feed` 同义的解帧。"""
    out: list[dict] = []
    off = 0
    while len(buf) - off >= 4:
        (length,) = _HEADER.unpack_from(buf, off)
        if length > MAX_FRAME:
            raise ValueError(f"帧长度非法: {length}")
        if len(buf) - off - 4 < length:
            break
        body = buf[off + 4 : off + 4 + length]
        out.append(json.loads(body.decode("utf-8")))
        off += 4 + length
    return out


def check_arkts_source() -> list[str]:
    """解析 ArkTS 源码，确认分帧规则与 Python 同构。"""
    problems: list[str] = []
    src = GATEWAY.read_text(encoding="utf-8")

    if not re.search(r"setUint32\(\s*0\s*,\s*[^,]+,\s*false\s*\)", src):
        problems.append("ArkTS 没有用 `setUint32(0, len, false)`（大端 4 字节长度前缀）")
    if not re.search(r"MAX_FRAME_BYTES\s*:\s*number\s*=\s*1\s*<<\s*20", src):
        problems.append("ArkTS 的 MAX_FRAME_BYTES 不是 1 << 20")
    if "TextEncoder()" not in src or ".encode(" not in src:
        problems.append("ArkTS 没有用 UTF-8 编码 payload")
    if "getUint32(0, false)" not in src:
        problems.append("ArkTS 解帧没有用大端读取长度")

    # Python 侧
    py = PY_GATEWAY.read_text(encoding="utf-8")
    if 'struct.Struct(">I")' not in py:
        problems.append("Python 侧没有用 `struct.Struct(\">I\")`")
    if "MAX_FRAME = 1 << 20" not in py:
        problems.append("Python 侧的 MAX_FRAME 不是 1 << 20")
    return problems


def main() -> int:
    print("=" * 72)
    print("A-3 消息契约字节级验证")
    print("=" * 72)

    # ① ArkTS 源码同构性
    problems = check_arkts_source()
    if problems:
        print("\n[✗] ArkTS 源码与 Python 契约不同构：")
        for p in problems:
            print(f"    - {p}")
        return 1
    print("\n[✓] ArkTS 源码与 Python 契约同构：")
    print("    大端 4 字节长度前缀 / MAX_FRAME 1<<20 / UTF-8 JSON / 大端读取")

    # ② 逐消息验证
    print(f"\n[消息契约] 共 {len(MESSAGES)} 种：")
    all_ok = True
    for name, payload in MESSAGES.items():
        frame = encode(payload)
        prefix = frame[:4].hex()
        body_len = len(frame) - 4
        ok_prefix = struct.unpack(">I", frame[:4])[0] == body_len
        # 往返
        back = decode_frames(frame)
        ok_round = len(back) == 1 and back[0] == payload
        mark = "✓" if (ok_prefix and ok_round) else "✗"
        if not (ok_prefix and ok_round):
            all_ok = False
        print(f"    {mark} {name:10} 长度={body_len:>4}  前缀=0x{prefix}  往返一致={ok_round}")

    # ③ 半包处理（TCP 不保证一次收完）
    print("\n[半包处理]")
    frame = encode(MESSAGES["devices"])
    for cut in (2, 4, 10, len(frame) - 1):
        part = frame[:cut]
        try:
            got = decode_frames(part)
            ok = len(got) == 0
        except Exception:
            ok = False
        print(f"    {'✓' if ok else '✗'} 只收到 {cut:>3} 字节 → 不误解析（等后续数据）")
        all_ok = all_ok and ok

    # ④ 多帧粘包
    print("\n[粘包处理]")
    joined = encode(MESSAGES["hello"]) + encode(MESSAGES["devices"]) + encode(MESSAGES["send_ok"])
    got = decode_frames(joined)
    ok = len(got) == 3 and [g["kind"] for g in got] == ["hello", "devices", "send_ok"]
    print(f"    {'✓' if ok else '✗'} 三帧粘连 → 正确切出 3 帧")
    all_ok = all_ok and ok

    # ⑤ 超长帧拒绝
    print("\n[超长帧]")
    bad = _HEADER.pack(MAX_FRAME + 1) + b"x" * 10
    try:
        decode_frames(bad)
        print("    ✗ 超长帧没有被拒绝")
        all_ok = False
    except ValueError:
        print("    ✓ 超过 1 MiB 的帧被拒绝")

    print("\n" + "=" * 72)
    if all_ok:
        print("[结论] 两端的字节契约同构，四种消息的往返/半包/粘包/超长帧全部符合预期。")
        print("      ⚠️ 但这是「规则同构」，不是「ArkTS 真的收到过」——后者需要两台设备。")
        return 0
    print("[结论] 存在不一致，见上面的 ✗。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
