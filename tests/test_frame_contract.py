# -*- coding: utf-8 -*-
"""A-5 契约测试：消息分帧契约的可执行测试套件。

GLM A-5：「contract-test.py 契约测试移植 hypium → 全绿」

**为什么是 pytest 而不是 hypium**：
hypium 的测试宿主在本项目里跑不起来（`hvigor test` 依赖 4+ 层，见 `docs/process/A1-VDR-ARKTS-PORT.md`）。
**但契约测试要验的是「两端的字节规则是否同构」** —— 这在 Python 侧就能力验证，
不需要设备、不需要 ArkTS 运行时。

**这个文件的定位**：把 `tools/verify_frame_contract.py` 的一次性脚本
升级成**可重复执行的测试套件**（pytest 收集、可进 CI、可用 `-k` 过滤）。

覆盖：
- 六种消息的编码/解码往返
- 半包（TCP 不保证一次收完）
- 粘包（多帧粘连）
- 超长帧拒绝
- **ArkTS 源码与 Python 契约的同构性**（正则解析源码）
"""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GATEWAY_ETS = ROOT / "ohos-app" / "ohcobid-framework" / "src" / "main" / "ets" / "DSoftBusGateway.ets"
GATEWAY_PY = ROOT / "tools" / "local_dsoftbus_gateway.py"

_HEADER = struct.Struct(">I")
MAX_FRAME = 1 << 20


# ---------------------------------------------------------------- 编解码（与两端同义）
def encode(payload: dict) -> bytes:
    """与 Python 侧 `local_dsoftbus_gateway.py` 完全一致的分帧。"""
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _HEADER.pack(len(body)) + body


class FrameReader:
    """与 ArkTS 的 `FrameReader` 同义：**跨次携带未消费的字节**。

    为什么需要它：TCP 不保证「一次发送 = 一次接收」。
    直接把第二段单独喂给 `decode()`，它会把这四个字节当长度前缀 —— 这是我的测试写错了，
    不是实现错了。真实的分帧必须带着上次的残余。
    """

    def __init__(self) -> None:
        self.carry: bytes = b""

    def feed(self, chunk: bytes) -> list[dict]:
        merged = self.carry + chunk
        frames = decode(merged)
        # 算出消费了多少字节：把所有完整帧的长度加起来
        consumed = 0
        for f in frames:
            body = json.dumps(f, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            consumed += 4 + len(body)
        self.carry = merged[consumed:]
        return frames


def decode(buf: bytes) -> list[dict]:
    """解析一个**完整**的字节缓冲（不含跨次携带）。"""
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


#: 六种消息（桥接协议的全部帧类型）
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


# ---------------------------------------------------------------- 往返
@pytest.mark.parametrize("name", list(MESSAGES.keys()))
def test_roundtrip(name: str) -> None:
    """每种消息都能编码后原样解回来。"""
    payload = MESSAGES[name]
    frame = encode(payload)
    assert len(frame) > 4
    got = decode(frame)
    assert len(got) == 1
    assert got[0] == payload


@pytest.mark.parametrize("name", list(MESSAGES.keys()))
def test_length_prefix_is_big_endian(name: str) -> None:
    """长度前缀是 4 字节**大端**，且等于 payload 字节数。"""
    frame = encode(MESSAGES[name])
    body_len = len(frame) - 4
    prefix = frame[:4]
    assert len(prefix) == 4
    (value,) = _HEADER.unpack(prefix)
    assert value == body_len
    # 再确认一次：大端意味着高位字节在前
    assert prefix[0] == (body_len >> 24) & 0xFF


# ---------------------------------------------------------------- 半包
@pytest.mark.parametrize("cut", [0, 1, 2, 3, 4, 5, 10, 50])
def test_partial_frame_yields_nothing(cut: int) -> None:
    """只收到一部分字节时，不能解析出任何帧。"""
    frame = encode(MESSAGES["devices"])
    assert cut < len(frame)
    assert decode(frame[:cut]) == []


def test_partial_then_complete() -> None:
    """先收一半、再收另一半 —— **用跨次缓冲的阅读器**才能解出完整帧。

    这个测试第一版写错了：它把第二段单独喂给 `decode()`，
    而 `decode()` 会把那四个字节当长度前缀（这正是 TCP 分帧必须带 carry 的原因）。
    """
    frame = encode(MESSAGES["devices"])
    half = len(frame) // 2
    r = FrameReader()
    assert r.feed(frame[:half]) == []           # 第一段不够
    got = r.feed(frame[half:])                  # 第二段补上
    assert len(got) == 1
    assert got[0] == MESSAGES["devices"]
    assert r.carry == b""                       # 消费干净

    # 反例：没有 carry 时，第二段会被误当长度前缀
    with pytest.raises(ValueError, match="帧长度非法"):
        decode(frame[half:])


# ---------------------------------------------------------------- 粘包
def test_multiple_frames_in_one_chunk() -> None:
    """三帧粘连在一个 buffer 里，必须正确切出三帧。"""
    buf = encode(MESSAGES["hello"]) + encode(MESSAGES["devices"]) + encode(MESSAGES["send_ok"])
    got = decode(buf)
    assert [g["kind"] for g in got] == ["hello", "devices", "send_ok"]


def test_frame_then_partial() -> None:
    """一完整帧 + 一残缺帧：只解出完整的那一帧。"""
    full = encode(MESSAGES["hello"])
    partial = encode(MESSAGES["devices"])[:10]
    got = decode(full + partial)
    assert len(got) == 1
    assert got[0]["kind"] == "hello"


# ---------------------------------------------------------------- 超长帧
def test_oversized_frame_rejected() -> None:
    """超过 1 MiB 的帧必须被拒绝（防内存被撑爆）。"""
    bad = _HEADER.pack(MAX_FRAME + 1) + b"x" * 10
    with pytest.raises(ValueError, match="帧长度非法"):
        decode(bad)


def test_exactly_max_frame_allowed() -> None:
    """恰好 1 MiB 的帧头不算非法（只是数据不够，应返回空）。"""
    header = _HEADER.pack(MAX_FRAME)
    assert decode(header) == []


# ---------------------------------------------------------------- 源码同构性
def test_arkts_uses_big_endian_prefix() -> None:
    src = GATEWAY_ETS.read_text(encoding="utf-8")
    assert re.search(r"setUint32\(\s*0\s*,\s*[^,]+,\s*false\s*\)", src), \
        "ArkTS 编码必须用 setUint32(0, len, false)（false = 大端）"
    assert "getUint32(0, false)" in src, "ArkTS 解码必须用 getUint32(0, false)"


def test_arkts_max_frame_matches_python() -> None:
    src = GATEWAY_ETS.read_text(encoding="utf-8")
    assert re.search(r"MAX_FRAME_BYTES\s*:\s*number\s*=\s*1\s*<<\s*20", src)
    py = GATEWAY_PY.read_text(encoding="utf-8")
    assert "MAX_FRAME = 1 << 20" in py


def test_python_uses_struct_big_endian() -> None:
    py = GATEWAY_PY.read_text(encoding="utf-8")
    assert 'struct.Struct(">I")' in py, "Python 侧必须用 struct.Struct(\">I\")（大端无符号 32 位）"


def test_arkts_uses_utf8_json() -> None:
    src = GATEWAY_ETS.read_text(encoding="utf-8")
    assert "TextEncoder()" in src
    assert ".encode(" in src
    assert "JSON.stringify" in src


# ---------------------------------------------------------------- 中文/emoji
def test_utf8_payload_with_chinese() -> None:
    """payload 里有中文时，长度必须按**字节**算，不是按字符。"""
    payload = {"kind": "recv", "from": "设备A", "message": {"message_id": "msg-中文"}}
    frame = encode(payload)
    body_len = len(frame) - 4
    s = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    assert body_len == len(s.encode("utf-8"))
    assert body_len > len(s)  # 中文占多字节
    assert decode(frame)[0] == payload
