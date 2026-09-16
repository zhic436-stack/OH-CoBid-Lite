"""Bridge-channel evidence tests.

These exist because "the host connected" is not evidence that anything was
delivered - the same mistake already forced one retraction in this project
(L3 report section 17). A channel is verified only when the far side answers, so
every way of *not* answering must be reported as a failure, never as an empty
success.

Topology under test: bridge_host.py LISTENS (started first), the peer - here
FakeBridge, in QEMU the pci-serial chardev - DIALS OUT.

  1. a silent peer yields hello_reply=None             (no false success)
  2. a replying peer yields parsed replies             (no false failure)
  3. nothing is sent before the go-file appears        (stream alignment guarantee)
  4. frames are [4-byte big-endian length][UTF-8 JSON] (protocol agreement)
"""
import json
import pathlib
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOST_SCRIPT = ROOT / "adapters" / "ohos" / "bridge_host.py"

MAX_FRAME = 1 << 16


def free_port():
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def wait_until(predicate, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.25)
    return predicate()


class FakeBridge(threading.Thread):
    """Dials out to the host listener and answers frames like the guest bridge."""

    def __init__(self, port, reply=True, raw_echo=None):
        super().__init__(daemon=True)
        self.port = port
        self.reply = reply
        self.raw_echo = raw_echo
        self.echoed = False
        self.frames = []
        self.bodies = []
        self.headers = []
        self.raw = b""
        self.connected = threading.Event()
        self.stop = threading.Event()

    def run(self):
        conn = None
        deadline = time.time() + 30
        while time.time() < deadline and conn is None:
            try:
                conn = socket.create_connection(("127.0.0.1", self.port), 2)
            except OSError:
                time.sleep(0.3)
        if conn is None:
            return
        self.connected.set()
        conn.settimeout(0.5)
        try:
            while not self.stop.is_set():
                try:
                    chunk = conn.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                self.raw += chunk
                if self.raw_echo and not self.echoed:
                    # The raw probe deliberately sends an unparsable pattern; answer
                    # it at the byte level so the host counter sees something real.
                    self.echoed = True
                    conn.sendall(self.raw_echo)
                while len(self.raw) >= 4:
                    length = struct.unpack(">I", self.raw[:4])[0]
                    if length == 0 or length >= MAX_FRAME or len(self.raw) < 4 + length:
                        break
                    body = self.raw[4:4 + length]
                    self.raw = self.raw[4 + length:]
                    self.headers.append(length)
                    self.bodies.append(body)
                    try:
                        framed = json.loads(body.decode("utf-8"))
                    except ValueError:
                        framed = {"kind": "__unparsable__"}
                    self.frames.append(framed)
                    if not self.reply:
                        continue
                    # Mirror the real guest bridge and the product transport
                    # (src/ohcobid/transport/dsoftbus.py): hello is fire-and-forget and
                    # only discover is answered. Inventing a hello ack here once hid a
                    # real end-to-end failure behind a green test.
                    if framed.get("kind") == "discover":
                        encoded = json.dumps({"kind": "devices", "devices": []}).encode("utf-8")
                        conn.sendall(struct.pack(">I", len(encoded)) + encoded)
        finally:
            conn.close()


class BridgeHostChannelTest(unittest.TestCase):
    def start_host(self, port, go_file, seconds, raw=False):
        out = pathlib.Path(tempfile.mkdtemp()) / "host.json"
        argv = [sys.executable, str(HOST_SCRIPT), "--port", str(port),
                "--go-file", str(go_file), "--seconds", str(seconds), "--out", str(out)]
        if raw:
            argv.append("--raw")
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return proc, out

    def finish(self, proc, out):
        stdout, stderr = proc.communicate(timeout=120)
        self.assertTrue(out.exists(), stdout + stderr)
        self.assertNotIn("HOST_BIND_FAILED", stdout)
        return json.loads(out.read_text(encoding="utf-8"))

    def test_silent_peer_is_not_reported_as_success(self):
        port = free_port()
        go = pathlib.Path(tempfile.mkdtemp()) / "go"
        go.write_text("go", encoding="ascii")
        proc, out = self.start_host(port, go, 14)
        bridge = FakeBridge(port, reply=False)
        bridge.start()
        self.assertTrue(bridge.connected.wait(30))
        self.assertTrue(wait_until(lambda: len(bridge.frames) >= 1, 20), "peer saw no frame")
        results = self.finish(proc, out)
        bridge.stop.set()
        record = results[0]
        self.assertTrue(record["accepted"])
        self.assertTrue(record["go"])
        self.assertGreater(record["attempts"], 0)
        self.assertIsNone(record["discover_reply"])

    def test_replying_peer_is_reported_as_success(self):
        port = free_port()
        go = pathlib.Path(tempfile.mkdtemp()) / "go"
        go.write_text("go", encoding="ascii")
        proc, out = self.start_host(port, go, 14)
        bridge = FakeBridge(port, reply=True)
        bridge.start()
        self.assertTrue(bridge.connected.wait(30))
        self.assertTrue(wait_until(lambda: len(bridge.frames) >= 2, 25))
        results = self.finish(proc, out)
        bridge.stop.set()
        record = results[0]
        self.assertEqual(record["discover_reply"]["kind"], "devices")
        # hello is never acked by the product, so a "hello_reply" would be a protocol
        # invention rather than a healthy handshake.
        self.assertIsNone(record["hello_reply"])
        self.assertEqual([f.get("kind") for f in bridge.frames][:2], ["hello", "discover"])

    def test_nothing_is_sent_before_the_go_file_exists(self):
        port = free_port()
        go = pathlib.Path(tempfile.mkdtemp()) / "go"
        proc, out = self.start_host(port, go, 25)
        bridge = FakeBridge(port, reply=True)
        bridge.start()
        self.assertTrue(bridge.connected.wait(30))
        time.sleep(8)
        # Bytes written before the guest bridge owns the tty would be consumed as a
        # partial frame, misaligning the stream permanently.
        self.assertEqual(bridge.raw, b"")
        self.assertEqual(bridge.frames, [])
        go.write_text("go", encoding="ascii")
        self.assertTrue(wait_until(lambda: len(bridge.frames) >= 1, 20), "no frame after go")
        self.finish(proc, out)
        bridge.stop.set()

    def test_framing_is_length_prefixed_big_endian_json(self):
        port = free_port()
        go = pathlib.Path(tempfile.mkdtemp()) / "go"
        go.write_text("go", encoding="ascii")
        proc, out = self.start_host(port, go, 14)
        bridge = FakeBridge(port, reply=True)
        bridge.start()
        self.assertTrue(bridge.connected.wait(30))
        self.assertTrue(wait_until(lambda: len(bridge.frames) >= 2, 25))
        self.finish(proc, out)
        bridge.stop.set()
        self.assertEqual(bridge.frames[0]["kind"], "hello")
        self.assertEqual(bridge.headers[0], len(bridge.bodies[0]))
        self.assertEqual(json.loads(bridge.bodies[0].decode("utf-8"))["kind"], "hello")


    def test_raw_probe_reports_zero_when_the_peer_never_answers(self):
        # A raw byte count is the honest measurement of "did anything cross at all":
        # a silent peer must yield 0, never an empty success.
        port = free_port()
        go = pathlib.Path(tempfile.mkdtemp()) / "go"
        go.write_text("go", encoding="ascii")
        proc, out = self.start_host(port, go, 40, raw=True)
        bridge = FakeBridge(port, reply=False)
        bridge.start()
        self.assertTrue(bridge.connected.wait(30))
        results = self.finish(proc, out)
        bridge.stop.set()
        record = results[0]
        self.assertGreater(record["raw_tx_len"], 0)
        self.assertEqual(record["raw_rx_len"], 0)
        self.assertGreater(len(bridge.raw), 0, "peer saw no raw bytes")

    def test_raw_probe_counts_bytes_received_from_the_peer(self):
        port = free_port()
        go = pathlib.Path(tempfile.mkdtemp()) / "go"
        go.write_text("go", encoding="ascii")
        proc, out = self.start_host(port, go, 40, raw=True)
        bridge = FakeBridge(port, reply=False, raw_echo=b"GUEST_PONG_GUEST_PONG")
        bridge.start()
        self.assertTrue(bridge.connected.wait(30))
        results = self.finish(proc, out)
        bridge.stop.set()
        record = results[0]
        self.assertGreaterEqual(record["raw_rx_len"], len("GUEST_PONG"))
        self.assertIn("GUEST_PONG", record["raw_rx_ascii"])


    def test_wire_bytes_match_the_bridge_parser_marker(self):
        # The guest bridge is C and looks for the literal marker '"kind":'. Emitting
        # the JSON with a space after the colon silently broke every frame while the
        # transport stayed healthy, so pin the bytes that actually go on the wire.
        port = free_port()
        go = pathlib.Path(tempfile.mkdtemp()) / "go"
        go.write_text("go", encoding="ascii")
        proc, out = self.start_host(port, go, 14)
        bridge = FakeBridge(port, reply=True)
        bridge.start()
        self.assertTrue(bridge.connected.wait(30))
        self.assertTrue(wait_until(lambda: len(bridge.frames) >= 2, 25))
        self.finish(proc, out)
        bridge.stop.set()
        for body in bridge.bodies[:2]:
            self.assertIn(b'"kind":"', body)


if __name__ == "__main__":
    unittest.main()
