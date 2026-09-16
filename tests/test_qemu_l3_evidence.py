import hashlib
import json

from adapters.ohos.verify_qemu_l3 import EXPECTED_PAYLOAD, build_report

JOINER_UDID = "0aa77018940b57ea55b81ccaa50b9970fac5e9b58fd1240f93f23f1df9ba984f"
HOST_UDID = "f675676db57d1b9d1155bbf0cfa1ad15c17509a48510f321c933433e4c7913bd"
NETWORK_ID = "1ae099572fd1c4c0d8995ae6f73d7c628c51543692d2b3e2258b7e1ba34af07c"
WIRE_LEN = len(EXPECTED_PAYLOAD) + 1


def _write_evidence(
    tmp_path,
    *,
    joiner_udid=JOINER_UDID,
    joiner_add_id=HOST_UDID,
    host_add_id=JOINER_UDID,
    active_received_len=WIRE_LEN,
    discovery=False,
):
    """Build the four evidence logs the verifier consumes."""
    join_log = tmp_path / "join.log"
    host_log = tmp_path / "host.log"
    active_log = tmp_path / "active.log"
    server_log = tmp_path / "server.log"

    join_log.write_text(
        'MEMBER_JOIN_PARAMS {"groupId":"CE12","deviceId":"%s"}\n' % joiner_udid
        + "MEMBER_JOIN_REQUEST result=0\n"
        + 'PAIR_FINISH requestId=2 operation=3 data={"groupId":"CE12","addId":"%s"}\n'
        % joiner_add_id
        + "PAIR_JOIN_RESULT operation=3 result=0\n",
        encoding="utf-8",
    )
    host_log.write_text(
        "PAIR_REQUEST requestId=2\n"
        + 'PAIR_FINISH requestId=2 operation=3 data={"groupId":"CE12","addId":"%s"}\n'
        % host_add_id
        + "PAIR_HOST_RESULT operation=3 result=0\n",
        encoding="utf-8",
    )

    discovery_line = (
        "DEVICE_FOUND networkId=%s deviceName=openEuler deviceTypeId=7\n" % NETWORK_ID
        if discovery
        else ""
    )
    active_log.write_text(
        discovery_line
        + "JOIN_DONE networkId=%s result=0\n" % NETWORK_ID
        + "SESSION_OPENED id=1 result=0\n"
        + "SEND_OK id=1 len=%d result=0\n" % WIRE_LEN
        + "RECEIVED id=1 len=%d payload=%s\n" % (active_received_len, EXPECTED_PAYLOAD),
        encoding="utf-8",
    )
    # Each node reports the *peer* network id, so the two discovery lines must
    # differ or the report flags a cross-node conflict.
    server_discovery_line = (
        "DEVICE_FOUND networkId=%s deviceName=openEuler deviceTypeId=7\n"
        % ("b" * 64)
        if discovery
        else ""
    )
    server_log.write_text(
        server_discovery_line
        + "SESSION_OPENED id=1 result=0\n"
        + "RECEIVED id=1 len=%d payload=%s\n" % (WIRE_LEN, EXPECTED_PAYLOAD),
        encoding="utf-8",
    )
    return join_log, host_log, active_log, server_log


def _send_ok_file(tmp_path):
    payload = b'{"kind":"recv","message":{"message_id":"m-1"}}'
    send_ok = tmp_path / "send-ok.json"
    send_ok.write_text(
        json.dumps(
            {
                "message_id": "m-1",
                "ok": True,
                "payload_hex": payload.hex(),
                "payload_sha256": hashlib.sha256(payload).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    return send_ok


def test_qemu_l3_report_passes_trust_and_directed_chain(tmp_path):
    join_log, host_log, active_log, server_log = _write_evidence(
        tmp_path, discovery=True
    )
    send_ok = _send_ok_file(tmp_path)

    report = build_report(active_log, server_log, join_log, host_log, send_ok)

    assert report["ok"] is True
    assert all(report["device_trust"]["criteria"].values())
    assert all(report["directed_chain"]["criteria"].values())
    assert report["discovery"]["ok"] is True
    assert report["send_ok"]["ok"] is True


def test_qemu_l3_report_keeps_discovery_out_of_the_gate(tmp_path):
    """Missing CoAP discovery must be reported, not silently folded into ok."""
    join_log, host_log, active_log, server_log = _write_evidence(tmp_path)

    report = build_report(active_log, server_log, join_log, host_log)

    assert report["ok"] is True
    assert report["discovery"]["ok"] is False
    assert report["discovery"]["active"]["checks"]["deviceName"] is False
    # The trust and directed-chain halves are still fully satisfied.
    assert all(report["device_trust"]["criteria"].values())
    assert all(report["directed_chain"]["criteria"].values())


def test_qemu_l3_report_fails_without_mutual_add_id(tmp_path):
    """Two local operations are not device trust; the peer UDIDs must cross."""
    join_log, host_log, active_log, server_log = _write_evidence(
        tmp_path, host_add_id="deadbeef"
    )

    report = build_report(active_log, server_log, join_log, host_log)

    assert report["ok"] is False
    assert report["device_trust"]["criteria"]["mutual_add_id"] is False


def test_qemu_l3_report_fails_when_payload_is_truncated(tmp_path):
    join_log, host_log, active_log, server_log = _write_evidence(
        tmp_path, active_received_len=WIRE_LEN - 1
    )

    report = build_report(active_log, server_log, join_log, host_log)

    assert report["ok"] is False
    assert report["directed_chain"]["criteria"]["received_intact_payload"] is False


def test_qemu_l3_report_labels_discovery_sources_when_they_differ(tmp_path):
    """Discovery may need a longer-lived run than the session chain; the report
    must then cite the discovery evidence separately instead of implying that one
    run proved everything."""
    join_log, host_log, active_log, server_log = _write_evidence(tmp_path)
    disco_active = tmp_path / "disco-active.log"
    disco_server = tmp_path / "disco-server.log"
    disco_active.write_text(
        "DEVICE_FOUND networkId=%s deviceName=openEuler deviceTypeId=175\n" % NETWORK_ID,
        encoding="utf-8",
    )
    disco_server.write_text(
        "DEVICE_FOUND networkId=%s deviceName=openEuler deviceTypeId=175\n" % ("b" * 64),
        encoding="utf-8",
    )

    report = build_report(
        active_log,
        server_log,
        join_log,
        host_log,
        discovery_active_log=disco_active,
        discovery_server_log=disco_server,
    )

    assert report["ok"] is True
    assert report["discovery"]["ok"] is True
    assert report["sources_differ"] is True
    assert report["sources"]["discovery"][0].endswith("disco-active.log")
    assert "different run" in report["sources_note"]
