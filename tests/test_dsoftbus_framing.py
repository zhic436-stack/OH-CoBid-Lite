"""跨语言分帧一致性测试。

**为什么需要它**：ArkTS 侧（``adapters/ohos/DSoftBusGateway.ets``）与 Python 侧
（``src/ohcobid/transport/dsoftbus.py``）**各自实现了一遍**
``[4 字节大端长度][UTF-8 JSON]``。两边的字节序、长度含义、残留缓冲处理只要有一处不同，
跨设备通信就会**偶发失败**——而且是"小消息正常、大消息偶挂"这类最难查的故障。

**这个测试能做什么、不能做什么**（重要，别高估它）：

- ✅ **能**：验证规格自洽，以及"按 ArkTS 逻辑转写的实现"与生产实现**行为一致**。
  它是"我有没有把两边写成同一套东西"的检查。
- ❌ **不能**：验证真正的 ArkTS 代码能跑——那需要 DevEco 编译 + 上机。

**在没有设备的情况下，这是能做到的最好程度。** 下面 ``ArkTSFrameReader`` 是
``.ets`` 里 ``FrameReader.feed`` 的**逐行转写**，不是随手另写一个"看着差不多"的版本；
一旦 .ets 那边改了算法，这里必须同步改，否则这个测试就失去意义。
"""

from __future__ import annotations

import json
import struct

import pytest

from ohcobid.transport.dsoftbus import (
    MAX_FRAME_BYTES,
    decode_frame,
    encode_frame,
)

# --------------------------------------------------------------- ArkTS 侧转写


class ArkTSFrameReader:
    """``DSoftBusGateway.ets::FrameReader`` 的逐行 Python 转写。

    保留原实现的三个关键行为，它们是跨语言一致性最容易出问题的地方：

    1. 长度前缀按**大端无符号 32 位**读；
    2. 不足一帧时**不消费**，留给下次 ``feed``（半包）；
    3. 一次 ``feed`` 可以切出**多帧**（粘包）。
    """

    def __init__(self) -> None:
        self.carry = b""

    def feed(self, chunk: bytes) -> list[dict]:
        merged = self.carry + chunk
        frames: list[dict] = []
        offset = 0
        while len(merged) - offset >= 4:
            (length,) = struct.unpack_from(">I", merged, offset)
            if length > MAX_FRAME_BYTES:
                raise ValueError(f"帧长度非法: {length}")
            if len(merged) - offset - 4 < length:
                break  # 半包：等后续数据
            body = merged[offset + 4 : offset + 4 + length]
            frames.append(json.loads(body.decode("utf-8")))
            offset += 4 + length
        self.carry = merged[offset:]
        return frames


# ------------------------------------------------------------------- 一致性


def test_encode_matches_the_documented_wire_format():
    """**验的是「符合规格」，不是「两处实现一致」。**

    ⚠️ 2026-10-28 更正：这个测试原来叫 `test_encode_is_byte_identical_to_python_side`，
    但 `arkts_like` 是**用 Python 现场造出来的**（`struct.pack` + `json.dumps`），
    所以它比的是「Python 与 Python」——

    **那是恒等式，不是跨语言对照。** 和主实验那个「0 漏检」是同一类形状：
    看起来在对照，其实是自证。

    真正的跨语言比对在 `tests/test_frame_codec_cross_language.py`：
    它用 zig 编译 **C 的 `frame_codec.c`**、跑它、再与 Python 逐字节比。
    """
    payload = {"kind": "send", "to": "agent_B", "n": 7}

    arkts_like = struct.pack(">I", len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))) + json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")

    assert arkts_like == encode_frame(payload)


def test_header_is_big_endian_uint32():
    """长度前缀必须是大端——写成小端的话，对端会读出天文数字然后卡死。"""
    frame = encode_frame({"kind": "hello"})
    (length,) = struct.unpack(">I", frame[:4])
    assert length == len(frame) - 4


def test_single_frame_roundtrip():
    reader = ArkTSFrameReader()
    payload = {"kind": "recv", "from": "agent_A", "message": {"x": 1}}
    frames = reader.feed(encode_frame(payload))
    assert frames == [payload]
    assert reader.carry == b""


def test_one_byte_at_a_time_never_loses_a_frame():
    """半包的最极端情形：逐字节喂进去，最终仍应完整切出一帧。

    这是"小消息正常、大消息偶挂"故障的直接防线。
    """
    reader = ArkTSFrameReader()
    payload = {"kind": "recv", "message": {"blob": "x" * 300}}
    frame = encode_frame(payload)

    collected: list[dict] = []
    for index in range(len(frame)):
        collected.extend(reader.feed(frame[index : index + 1]))

    assert collected == [payload]
    assert reader.carry == b""


def test_pipelined_frames_in_one_chunk():
    """粘包：三帧一次到达，必须全部切出来，且顺序不变。"""
    reader = ArkTSFrameReader()
    payloads = [{"kind": "send", "i": i} for i in range(3)]
    blob = b"".join(encode_frame(p) for p in payloads)
    assert reader.feed(blob) == payloads


def test_mixed_half_and_pipelined():
    """真实 TCP 最常见的形态：上一帧的尾巴 + 若干整帧 + 下一帧的开头。"""
    reader = ArkTSFrameReader()
    a = encode_frame({"kind": "send", "i": 0})
    b = encode_frame({"kind": "send", "i": 1})
    c = encode_frame({"kind": "send", "i": 2})
    blob = a + b + c

    split = len(a) + 5  # 切在 b 的中间
    assert reader.feed(blob[:split]) == [{"kind": "send", "i": 0}]
    assert reader.feed(blob[split:]) == [{"kind": "send", "i": 1}, {"kind": "send", "i": 2}]
    assert reader.carry == b""


def test_utf8_payload_survives():
    """中文的字节长度与字符长度不同，长度前缀必须按**字节**算。"""
    reader = ArkTSFrameReader()
    payload = {"kind": "recv", "message": {"note": "中文测试 · 跨语言"}}
    frame = encode_frame(payload)
    (length,) = struct.unpack(">I", frame[:4])
    assert length == len(frame) - 4  # 字节数，不是字符数
    assert reader.feed(frame) == [payload]


def test_oversized_length_is_rejected():
    """坏掉的对端不该能把我们的内存吃光。"""
    reader = ArkTSFrameReader()
    bad = struct.pack(">I", MAX_FRAME_BYTES + 1) + b"{}"
    with pytest.raises(ValueError):
        reader.feed(bad)


def test_arkts_reader_agrees_with_production_decode_frame():
    """把同一段字节流同时喂给"ArkTS 转写"和"生产实现"，结果必须一致。

    这条是整份文件的核心：它把"两边规格是否真的是同一套"变成可执行断言。
    """
    payloads = [
        {"kind": "hello", "node_id": "agent_A"},
        {"kind": "send", "to": "agent_B", "message": {"note": "中文", "n": 42}},
        {"kind": "discover"},
    ]
    blob = b"".join(encode_frame(p) for p in payloads)

    arkts = ArkTSFrameReader()
    from_arkts = arkts.feed(blob)
    assert from_arkts == payloads

    # 生产实现：逐帧从流里读，应当得到同样的三帧
    import io
    import socket as socket_module

    class _FakeSocket:
        def __init__(self, data: bytes) -> None:
            self._buf = io.BytesIO(data)

        def recv(self, count: int) -> bytes:
            return self._buf.read(count)

    fake = _FakeSocket(blob)
    decoded = [decode_frame(fake) for _ in range(len(payloads))]  # type: ignore[arg-type]
    assert decoded == payloads
