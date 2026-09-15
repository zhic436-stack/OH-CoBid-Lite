# QEMU L3 evidence

This directory stores reproducible evidence for the two-node
openEuler Embedded + QEMU + DSoftBus spike.

**Current status: the L3 device-trust and directed-message chain passes.**
Read `L3-REPORT.md` first; it carries the claim boundary, the exact
reproduction sequence and the evidence index. The machine-readable verdict
is `qemu-runs/l3-report.json`.

What is **not** claimed:

* CoAP service discovery (`DEVICE_FOUND`) is still `found=0` on both nodes,
  so the plan's "both nodes discover each other and print networkId /
  deviceName / deviceTypeId" criterion is not met and the Python
  `discover()` path is unverified.
* L4 (cross-device G3 pipeline) has no artifact yet.
* Everything here is the openEuler Embedded DSoftBus-compatible stack on
  QEMU, never OpenHarmony hardware.

## Required artifacts

| Artifact | Producer |
|---|---|
| `qemu-runs/session.json` | `run_qemu_pair.ps1` |
| `qemu-runs/<stamp>/node{1,2}.serial.log` | QEMU serial chardev |
| `qemu-runs/l3-node{1,2}-provision.log` | `provision_qemu_node.ps1` |
| `qemu-runs/l3-node{1,2}-*-deploy*.log` | `deploy_qemu_probe.ps1` (SHA256 verified) |
| `qemu-runs/l3-node2-join-fixedjson.log` | `hichain_pair join` on the target node |
| `qemu-runs/l3-node1-host-after-join.log` | `hichain_pair host` on the group owner |
| `qemu-runs/l3-node2-active-server.log` | `softbus_probe <ip> <port>` (active side) |
| `qemu-runs/l3-node1-server-log.log` | `softbus_probe server` (passive side) |
| `qemu-runs/send-ok.json` | Python DSoftBus gateway integration (still pending) |
| `qemu-runs/l3-report.json` | `verify_qemu_l3.py` |

## Verifier contract

```console
python adapters/ohos/verify_qemu_l3.py \
  --join-log   evidence/qemu-runs/l3-node2-join-fixedjson.log \
  --host-log   evidence/qemu-runs/l3-node1-host-after-join.log \
  --active-log evidence/qemu-runs/l3-node2-active-server.log \
  --server-log evidence/qemu-runs/l3-node1-server-log.log \
  --out        evidence/qemu-runs/l3-report.json
```

The report has three sections and `ok` covers only the first two:

| Section | Meaning |
|---|---|
| `device_trust` | Join accepted, host saw the pair request, both sides finished with operation 3, and **each side reports the other device's UDID** (`mutual_add_id`). That last check is what rejects a fake success built from two local operations. |
| `directed_chain` | `JOIN_DONE result=0` with a 64-hex network id, session opened on both nodes, `SEND_OK`, and the 17-byte payload (`OHCOBID_L3_PROBE` plus NUL) received intact on both nodes. |
| `discovery` | Whether the peer appeared through `StartDiscovery` with networkId / deviceName / deviceTypeId. Reported separately; never folded into `ok`. |

`send-ok.json` must contain:

```json
{
  "message_id": "m-1",
  "ok": true,
  "payload_hex": "7b2e2e2e7d",
  "payload_sha256": "<sha256 of the decoded payload>"
}
```
