"""宿主侧：QEMU pci-serial 桥通道的另一端。

拓扑：
    宿主 python(本文件, 监听)  <-QEMU client 模式反向连出(reconnect=5)-
    -> pci-serial(16550) -> 客户机 /dev/ttyS0 -> softbus_bridge

线格式与客户机桥一致：[4 字节大端长度][UTF-8 JSON]，kind 取 hello/... 。

为什么要有 go 文件：客户机桥没打开串口之前写进去的字节会滞留在 tty 输入缓冲里、
没有读者，等桥起来时读到的就是错位的半截帧，之后整条流永远对不齐。所以本进程在
编排脚本于客户机控制台看到 BRIDGE_CHANNEL 之前一个字节都不发。
"""
import argparse
import json
import os
import socket
import struct
import threading
import time

MAX_FRAME = 1 << 16


def encode(obj):
    # Compact separators on purpose: the guest bridge extracts top-level string
    # scalars by searching for the literal marker '"kind":', and json.dumps' default
    # puts a space after the colon. That mismatch made every frame unparsable
    # (BRIDGE_KIND_MISSING x13) even though the transport was working. The bridge is
    # now whitespace-tolerant as well, so the two ends agree by construction.
    body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    return struct.pack(">I", len(body)) + body


def read_exact(sock, count):
    buf = b""
    while len(buf) < count:
        chunk = sock.recv(count - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def read_frame(sock):
    head = read_exact(sock, 4)
    if head is None:
        return None
    (length,) = struct.unpack(">I", head)
    if length == 0 or length >= MAX_FRAME:
        # Keep the header. An out-of-range length almost always means the byte stream
        # is misaligned, and the 4 header bytes say how it went wrong.
        return {"kind": "__invalid__", "length": length, "head_hex": head.hex()}
    body = read_exact(sock, length)
    if body is None:
        return None
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        # The frame boundary was honoured (4-byte head read, then exactly `length`
        # body bytes arrived) but the payload is not JSON. Only the raw bytes can
        # tell "our recv frame arrived mangled" from "unrelated bytes happened to
        # look like a header" -- that is the whole point of the 2026-09-16 parser
        # attribution run, so they are recorded rather than summarised away.
        return {
            "kind": "__unparsable__",
            "raw": body.decode("utf-8", "replace"),
            "head_hex": head.hex(),
            "declared_len": length,
            "body_len": len(body),
            "body_hex": body[:512].hex(),
        }


def wait_for_file(path, deadline):
    while time.time() < deadline:
        if os.path.exists(path):
            return True
        time.sleep(0.5)
    return False


def raw_probe(conn, record, total_seconds=60, repeats=3, window=6):
    """Send a fixed pattern and report every byte that comes back.

    The framed protocol cannot answer "did anything cross at all": a guest that
    receives a corrupt frame simply looks silent. A raw byte count is the honest
    measurement, and it works in both directions independently of the bridge.
    """
    pattern = b"OHCOBID-H2G-" + bytes(range(48, 112))
    # The pattern deliberately contains no newline. If the guest tty were left in
    # canonical mode, variant 0 would vanish into the line-discipline buffer while
    # variant 1 (newline-terminated) would suddenly arrive - that difference is the
    # test, so both are sent in the same run.
    variants = [pattern, pattern + b"\n", pattern][:repeats]
    record["raw_tx_len"] = sum(len(v) for v in variants)
    record["raw_tx_ascii"] = pattern[:32].decode("ascii", "replace")
    received = b""
    for variant in variants:
        try:
            conn.sendall(variant)
            record.setdefault("raw_variant_lens", []).append(len(variant))
        except OSError as exc:
            record["error"] = "raw send: " + str(exc)
            break
        stop_at = time.time() + window
        while time.time() < stop_at and len(received) < 4096:
            try:
                chunk = conn.recv(256)
            except socket.timeout:
                continue
            except OSError as exc:
                record["error"] = "raw recv: " + str(exc)
                break
            if not chunk:
                break
            received += chunk
    record["raw_rx_len"] = len(received)
    record["raw_rx_hex"] = received[:128].hex()
    record["raw_rx_ascii"] = received[:128].decode("utf-8", "replace")
    print(
        "HOST_RAW port=" + str(record["port"]) + " tx=" + str(record["raw_tx_len"])
        + " rx=" + str(record["raw_rx_len"]) + " rx_ascii=" + repr(record["raw_rx_ascii"]),
        flush=True,
    )


def record_bad(record, frame):
    """Persist a frame the parser could not use, with everything needed to attribute it.

    __unparsable__ is not "nothing arrived": read_frame returns it only after the
    4-byte head AND that many body bytes were read. Recording head/declared/body lets
    the next run answer "is this our recv frame, mangled?" instead of guessing.
    """
    entry = {
        "ts": round(time.time(), 3),
        "kind": frame.get("kind"),
        "head_hex": frame.get("head_hex"),
        "declared_len": frame.get("declared_len", frame.get("length")),
        "body_len": frame.get("body_len"),
        "body_hex": frame.get("body_hex", ""),
    }
    record.setdefault("bad_frames", []).append(entry)
    print("HOST_BAD_FRAME port=" + str(record["port"])
          + " kind=" + str(entry["kind"])
          + " head_hex=" + str(entry["head_hex"])
          + " declared_len=" + str(entry["declared_len"])
          + " body_len=" + str(entry["body_len"])
          + " body_hex=" + str(entry["body_hex"])[:240], flush=True)


def serve(port, go_file, deadline, results, raw=False, send_test=False):
    record = {
        "port": port,
        "accepted": False,
        "go": False,
        "attempts": 0,
        "hello_reply": None,
        "discover_reply": None,
        "first_reply_kind": None,
        "send_message_id": None,
        "send_ack_ok": None,
        "recv_frames": [],
        "bad_frames": [],
        "raw_tx_len": 0,
        "raw_variant_lens": [],
        "raw_rx_len": None,
        "raw_rx_hex": "",
        "raw_rx_ascii": "",
        "error": None,
    }
    results.append(record)
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind(("127.0.0.1", port))
        server.listen(2)
    except OSError as exc:
        # Binding can fail when a previous QEMU pair still owns the chardev port
        # (its socket is exclusive, so the error is EACCES, not EADDRINUSE).
        # Report it instead of dying silently in a thread.
        record["error"] = "bind: " + str(exc)
        print("HOST_BIND_FAILED port=" + str(port) + " " + str(exc), flush=True)
        server.close()
        return
    server.settimeout(5)
    print("HOST_LISTEN port=" + str(port), flush=True)
    # Exit on either terminal outcome. Keying this only on hello_reply kept the loop
    # going back to accept() after a successful devices reply (hello is never acked),
    # so the process stayed alive until --seconds and never wrote its result file -
    # which made a proven round trip look like a red verdict (2026-09-16 12:36).
    while (time.time() < deadline
           and record["discover_reply"] is None
           and record["hello_reply"] is None):
        try:
            conn, _ = server.accept()
        except socket.timeout:
            continue
        except OSError as exc:
            record["error"] = "accept: " + str(exc)
            break
        record["accepted"] = True
        print("HOST_ACCEPT port=" + str(port), flush=True)
        conn.settimeout(4)
        try:
            if not wait_for_file(go_file, deadline):
                record["error"] = "go-file never appeared"
                break
            record["go"] = True
            if raw:
                raw_probe(conn, record, total_seconds=max(30, int(deadline - time.time())))
                break
            if send_test:
                # Ask the guest bridge to put a real message on the DSoftBus toward the
                # peer. The send_ok reply only proves the local bridge accepted it; a
                # recv frame on the OTHER node's channel is the actual cross-device proof.
                msg = {
                    "message_id": "cross-%d-%d" % (port, int(time.time())),
                    "sender": "agent_A",
                    "receiver": "agent_B",
                    "payload": "CROSS_DEVICE_PAYLOAD",
                }
                record["send_message_id"] = msg["message_id"]
                conn.sendall(encode({"kind": "send", "to": "agent_B", "message": msg}))
                print("HOST_SENT port=" + str(port) + " message_id=" + msg["message_id"], flush=True)
                ack_deadline = time.time() + 30
                while time.time() < ack_deadline and record.get("send_ack_ok") is None:
                    try:
                        frame = read_frame(conn)
                    except (socket.timeout, OSError):
                        frame = None
                    if frame is None:
                        continue
                    record.setdefault("frames_seen", []).append(frame.get("kind"))
                    if frame.get("kind") in ("__unparsable__", "__invalid__"):
                        record_bad(record, frame)
                    if frame.get("kind") == "send_ok":
                        record["send_ack_ok"] = bool(frame.get("ok"))
                        print("HOST_SEND_ACK port=" + str(port) + " ok="
                              + str(record["send_ack_ok"]), flush=True)
                    elif frame.get("kind") == "recv":
                        record.setdefault("recv_frames", []).append(frame)
                        print("HOST_RECV port=" + str(port) + " message="
                              + json.dumps(frame.get("message"))[:140], flush=True)
                # keep the channel open long enough for the peer's message to arrive here
                recv_deadline = time.time() + 25
                while time.time() < recv_deadline:
                    try:
                        frame = read_frame(conn)
                    except socket.timeout:
                        # A read timeout means "nothing arrived in this 4s slice",
                        # NOT "the stream is over". Breaking here collapsed the 25s
                        # cross-device window into ~4s of silence and silently
                        # dropped the peer's frame: in the 2026-09-16 19:37 run the
                        # device logged CALLBACK_ENTER=2 on both nodes while the host
                        # recorded recv_frames=[]. Keep waiting until the deadline;
                        # only a real socket error ends the window early.
                        continue
                    except OSError:
                        break
                    if frame is None:
                        continue
                    # Every frame kind is recorded here too. This window used to count
                    # only recv frames, so anything else arriving during it was
                    # invisible -- another observability gap of the same family.
                    record.setdefault("frames_seen", []).append(frame.get("kind"))
                    if frame.get("kind") in ("__unparsable__", "__invalid__"):
                        record_bad(record, frame)
                    if frame.get("kind") == "recv":
                        record.setdefault("recv_frames", []).append(frame)
                        print("HOST_RECV port=" + str(port) + " message="
                              + json.dumps(frame.get("message"))[:140], flush=True)
                break
            # hello is fire-and-forget: src/ohcobid/transport/dsoftbus.py sends it in
            # connect() and dispatches only recv/send_ok/devices - there is no ack, and
            # the guest bridge likewise only logs it. discover is the call that actually
            # answers, with a devices frame, so that is the liveness criterion.
            while time.time() < deadline:
                record["attempts"] += 1
                try:
                    conn.sendall(encode({"kind": "hello", "node_id": "host_probe"}))
                    conn.sendall(encode({"kind": "discover"}))
                    reply = read_frame(conn)
                except (socket.timeout, OSError):
                    reply = None
                if reply is not None:
                    record["first_reply_kind"] = reply.get("kind")
                    if reply.get("kind") == "devices":
                        record["discover_reply"] = reply
                        print(
                            "HOST_DISCOVER port=" + str(port) + " devices="
                            + str(len(reply.get("devices") or [])) + " reply="
                            + json.dumps(reply),
                            flush=True,
                        )
                        break
                    record["hello_reply"] = reply
                    print(
                        "HOST_UNEXPECTED_REPLY port=" + str(port) + " reply="
                        + json.dumps(reply),
                        flush=True,
                    )
                    break
                time.sleep(3)
        finally:
            conn.close()
    server.close()
    print(
        "HOST_DONE port=" + str(port) + " devices="
        + str(record["discover_reply"] is not None),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, action="append", required=True)
    parser.add_argument("--go-file", required=True)
    parser.add_argument("--seconds", type=int, default=240)
    parser.add_argument("--out", required=True)
    parser.add_argument("--send-test", action="store_true",
                        help="push one send frame and watch for a cross-device recv")
    parser.add_argument("--raw", action="store_true",
                        help="send a fixed pattern and report raw bytes received")
    args = parser.parse_args()
    deadline = time.time() + args.seconds
    results = []
    threads = []
    for port in args.port:
        thread = threading.Thread(
            target=serve,
            args=(port, args.go_file, deadline, results, args.raw, args.send_test),
        )
        thread.daemon = True
        threads.append(thread)
        thread.start()
    for thread in threads:
        thread.join(timeout=args.seconds + 30)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2, ensure_ascii=False)
    print("HOST_RESULT " + json.dumps(results, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
