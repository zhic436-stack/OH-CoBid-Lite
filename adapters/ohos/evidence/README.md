# QEMU L3 evidence

This directory stores reproducible evidence for the two-node
openEuler Embedded + QEMU + DSoftBus spike.

**Current status: L3 is closed — all three sections green, and every section's
evidence comes from the same run.** Read `L3-REPORT.md` first: section 十四 is
the current acceptance wording, while sections 一–十三 are the dated trail that
led there (and include claims this project later overturned). The
machine-readable verdict is `qemu-runs/l3-report.json`.

What is **not** claimed:

* The Python `discover()` path is still **not** wired to this link. Discovery was
  closed at the C-probe level (double-ended `DEVICE_FOUND` carrying `networkId` /
  `deviceName` / `deviceTypeId`, each side reporting the other's UDID), not
  through `ohcobid.transport.dsoftbus.discover()`.
* Discovery depends on the `LD_PRELOAD` shim (`adapters/ohos/fixbind.c`): the same
  orchestration command with `-NoShim` fails the discovery section, which is the
  control experiment for the shim's necessity.
* L4 has one separately verified **mock-decision** QEMU runtime artifact:
  `qemu-runs/20260921-223749-l4/l4-verdict.json` is `ok=true`, paired with
  `results/l4-dsoftbus-mock-20260921-223749.json`. It shows 76 cross-device sends
  and 76 receives, with zero rejected sends and zero invalid runtime frames. The
  Python Agents still run on the host; this is communication participation evidence,
  not device-side Agent execution.
* Everything here is the openEuler Embedded DSoftBus-compatible stack on
  QEMU, never OpenHarmony hardware.

## Evidence citations

Every claim above is registered in `citations.json` (`claim -> run directory ->
expected verdict`) and checked against the files on disk by:

    python tools/check_evidence_citations.py

A run directory cited by a submission-facing document must be registered there,
and every file inside a registered directory must be committed — otherwise the
citation dangles for anyone who clones the repository.

Directory names: `qemu-runs/<YYYYMMDD-HHMMSS>-<kind>/` are individual runs from
the orchestration scripts. **Failed runs are kept on purpose** — they are the
record behind the "hypotheses we had to overturn" sections, and several are
registered as explicit counter-examples. Only the `verdict.txt` / `l3-report.json`
inside each run says which is which.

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
