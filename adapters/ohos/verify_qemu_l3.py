#!/usr/bin/env python3
"""Verify the evidence contract for the two-node QEMU L3 spike.

The L3 gate has three parts and they are reported separately on purpose:

* **device trust**  - the target joins the host's hichain P2P group with the
  shared PIN, and both sides report the *other* device's UDID in the join
  completion payload. That mutual addId is what proves a real cross-device
  authentication instead of two local bookkeeping operations.
* **directed chain** - JoinLNN succeeds, a session opens on both sides, one
  directed byte message is sent and arrives intact.
* **CoAP discovery** - the peer shows up through StartDiscovery with
  networkId/deviceName/deviceTypeId. On the QEMU "-netdev socket" pair this
  part has not been demonstrated, so it is never folded into "ok".

An "ok" report therefore means "device trust plus the directed L3 chain work",
not "every line of the original execution plan is satisfied".
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


REQUIRED_PEER_FIELDS = ("networkId", "deviceName", "deviceTypeId")
EXPECTED_PAYLOAD = "OHCOBID_L3_PROBE"
# The probe sends strlen(payload) + 1 bytes so the NUL terminator crosses the
# wire with the text.
EXPECTED_WIRE_LEN = len(EXPECTED_PAYLOAD) + 1
NETWORK_ID_RE = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
RECEIVED_RE = r"RECEIVED\s+id=\d+\s+len=(\d+)\s+payload=(\S+)"

BOUNDARY = (
    "openEuler Embedded 22.03 LTS SP4 DSoftBus 3.1 on two QEMU nodes. "
    "This is a DSoftBus-compatible evaluation environment, not verified "
    "OpenHarmony hardware."
)


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _extract_field(text: str, field: str) -> str:
    # Accept both "field=value" markers and JSON members such as
    # "deviceId":"<udid>", where a closing quote sits between the name and the
    # separator.
    match = re.search(
        r"\b" + re.escape(field) + r"\b\"?\s*[:=]\s*[\"']?([^\"'\s,}]+)",
        text,
        re.IGNORECASE,
    )
    return match.group(1) if match else ""


def _check_discovery_log(path: Path) -> dict[str, Any]:
    # Only DEVICE_FOUND lines carry real discovery results. Other markers also
    # mention networkId (the probe prints "JOIN_REQUEST ... networkId= result=0"
    # before the join completes), and matching those would invent a peer
    # identity that discovery never produced.
    lines = [line for line in _read_text(path).splitlines() if "DEVICE_FOUND" in line]
    text = "\n".join(lines)
    values = {field: _extract_field(text, field) for field in REQUIRED_PEER_FIELDS}
    checks = {field: bool(value) for field, value in values.items()}
    return {
        "path": str(path),
        "checks": checks,
        "peer_values": values,
        "ok": all(checks.values()),
        "bytes": path.stat().st_size,
    }


def _check_device_trust(join_path: Path, host_path: Path) -> dict[str, Any]:
    join_text = _read_text(join_path)
    host_text = _read_text(host_path)

    join_request_ok = bool(re.search(r"MEMBER_JOIN_REQUEST\s+result=0", join_text))
    join_finish_ok = bool(
        re.search(r"PAIR_JOIN_RESULT\s+operation=3\s+result=0", join_text)
    )
    host_finish_ok = bool(
        re.search(r"PAIR_HOST_RESULT\s+operation=3\s+result=0", host_text)
    )
    host_request_ok = bool(re.search(r"PAIR_REQUEST\s+requestId=", host_text))

    joiner_udid = _extract_field(join_text, "deviceId")
    joiner_add_id = _extract_field(join_text, "addId")
    host_add_id = _extract_field(host_text, "addId")

    mutual_add_id = bool(joiner_udid) and joiner_udid == host_add_id and (
        joiner_add_id != joiner_udid
    )

    criteria = {
        "join_request_accepted": join_request_ok,
        "host_received_pair_request": host_request_ok,
        "join_finished_operation_3": join_finish_ok,
        "host_finished_operation_3": host_finish_ok,
        "mutual_add_id": mutual_add_id,
    }
    return {
        "join_log": str(join_path),
        "host_log": str(host_path),
        "criteria": criteria,
        "joiner_udid": joiner_udid,
        "joiner_sees_add_id": joiner_add_id,
        "host_sees_add_id": host_add_id,
        "ok": all(criteria.values()),
    }


def _check_directed_chain(active_path: Path, server_path: Path) -> dict[str, Any]:
    active = _read_text(active_path)
    server = _read_text(server_path)

    join_match = re.search(r"JOIN_DONE\s+networkId=(\S*)\s+result=(-?\d+)", active)
    peer_network_id = join_match.group(1) if join_match else ""
    join_ok = (
        bool(join_match)
        and join_match.group(2) == "0"
        and bool(NETWORK_ID_RE.match(peer_network_id))
    )

    active_session = re.search(r"SESSION_OPENED\s+id=(\d+)\s+result=(-?\d+)", active)
    server_session = re.search(r"SESSION_OPENED\s+id=(\d+)\s+result=(-?\d+)", server)
    session_ok = (
        bool(active_session)
        and active_session.group(2) == "0"
        and bool(server_session)
        and server_session.group(2) == "0"
    )

    send_ok = bool(re.search(r"SEND_OK\s+id=\d+\s+len=\d+\s+result=0", active))

    received = re.findall(RECEIVED_RE, active) + re.findall(RECEIVED_RE, server)
    received_payloads = [payload for _, payload in received]
    received_ok = False
    if len(received_payloads) >= 2 and all(
        payload == EXPECTED_PAYLOAD for payload in received_payloads
    ):
        received_ok = {int(length) for length, _ in received} == {EXPECTED_WIRE_LEN}

    criteria = {
        "join_lnn": join_ok,
        "session_opened_both_sides": session_ok,
        "send_ok": send_ok,
        "received_intact_payload": received_ok,
    }
    return {
        "active_log": str(active_path),
        "server_log": str(server_path),
        "criteria": criteria,
        "peer_network_id": peer_network_id,
        "received_payloads": received_payloads,
        "expected_payload": EXPECTED_PAYLOAD,
        "expected_wire_len": EXPECTED_WIRE_LEN,
        "ok": all(criteria.values()),
    }


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(_read_text(path))
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return payload


def _check_send_ok(path: Path) -> dict[str, Any]:
    payload = _load_json(path)
    ok = payload.get("ok") is True
    result: dict[str, Any] = {
        "path": str(path),
        "ok": ok,
        "message_id": payload.get("message_id"),
    }

    payload_hex = payload.get("payload_hex")
    sha256 = payload.get("payload_sha256")
    if isinstance(payload_hex, str):
        try:
            actual = hashlib.sha256(bytes.fromhex(payload_hex)).hexdigest()
        except ValueError as exc:
            result["ok"] = False
            result["error"] = f"invalid payload_hex: {exc}"
            return result
        result["payload_sha256"] = actual
        if isinstance(sha256, str):
            result["ok"] = ok and actual == sha256.lower()
    elif isinstance(sha256, str):
        result["payload_sha256"] = sha256.lower()

    return result


def build_report(
    active_log: Path,
    server_log: Path,
    join_log: Path,
    host_log: Path,
    send_ok: Path | None = None,
    discovery_active_log: Path | None = None,
    discovery_server_log: Path | None = None,
) -> dict[str, Any]:
    """Build the L3 report.

    Discovery evidence may come from a different run than the directed chain:
    on this image discovery needs both probe processes to stay alive for far
    longer than a session test does, so the two halves are measured separately.
    When that happens the report says so explicitly (sources + sources_differ)
    instead of hiding it.
    """
    discovery_active = discovery_active_log or active_log
    discovery_server = discovery_server_log or server_log
    report: dict[str, Any] = {
        "level": "L3",
        "boundary": BOUNDARY,
        "device_trust": _check_device_trust(join_log, host_log),
        "directed_chain": _check_directed_chain(active_log, server_log),
        "discovery": {
            "active": _check_discovery_log(discovery_active),
            "server": _check_discovery_log(discovery_server),
        },
        "sources": {
            "device_trust": [str(join_log), str(host_log)],
            "directed_chain": [str(active_log), str(server_log)],
            "discovery": [str(discovery_active), str(discovery_server)],
        },
    }
    report["sources_differ"] = sorted(report["sources"]["directed_chain"]) != sorted(
        report["sources"]["discovery"]
    )
    if report["sources_differ"]:
        report["sources_note"] = (
            "Discovery evidence comes from a different run than the directed chain; "
            "each section cites its own log files under 'sources'."
        )
    report["discovery"]["ok"] = (
        report["discovery"]["active"]["ok"] and report["discovery"]["server"]["ok"]
    )
    network_active = report["discovery"]["active"]["peer_values"]["networkId"]
    network_server = report["discovery"]["server"]["peer_values"]["networkId"]
    if network_active and network_server and network_active == network_server:
        report["discovery"]["cross_node_conflict"] = (
            "Both nodes reported the same peer networkId; this is not a two-node discovery proof."
        )
        report["discovery"]["ok"] = False
    if send_ok is not None:
        report["send_ok"] = _check_send_ok(send_ok)
    report["ok"] = (
        report["device_trust"]["ok"]
        and report["directed_chain"]["ok"]
        and (send_ok is None or report["send_ok"]["ok"])
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--join-log", type=Path, required=True,
                        help="hichain_pair join output from the target node.")
    parser.add_argument("--host-log", type=Path, required=True,
                        help="hichain_pair host output from the group owner node.")
    parser.add_argument("--active-log", type=Path, required=True,
                        help="Probe log of the node that joins LNN and opens the session.")
    parser.add_argument("--server-log", type=Path, required=True,
                        help="Probe log of the passive session-server node.")
    parser.add_argument(
        "--send-ok",
        type=Path,
        help="Optional JSON with message_id, ok, and payload hash fields.",
    )
    parser.add_argument(
        "--discovery-active-log",
        type=Path,
        help="Probe log holding discovery evidence for the active node, when the "
             "discovery run differs from the directed-chain run.",
    )
    parser.add_argument(
        "--discovery-server-log",
        type=Path,
        help="Probe log holding discovery evidence for the passive node.",
    )
    parser.add_argument("--out", type=Path, help="Write the verification report as JSON.")
    args = parser.parse_args()

    report = build_report(
        args.active_log,
        args.server_log,
        args.join_log,
        args.host_log,
        args.send_ok,
        args.discovery_active_log,
        args.discovery_server_log,
    )
    text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
