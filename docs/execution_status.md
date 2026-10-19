# Execution status

Last updated: 2026-09-21

Handoff owner: dsh

L3 bring-up retrospective: [`retrospective-l3.md`](../appendix/internal/retrospective-l3.md)

This is the compact status board for the competition execution plan. It
separates completed engineering work from unverified environment claims.

| Phase | Status | Authoritative evidence | Next gate |
|---|---|---|---|
| 1. QEMU environment | **COMPLETED** | QEMU 11.1.0 installed; official openEuler Embedded 22.03 LTS SP4 image SHA256-verified; both nodes boot and ping each other | Keep the environment reproducible |
| 2. L3 two-node DSoftBus | **PASSED — TRUST + DISCOVERY + DIRECTED CHAIN** | `qemu-runs/run-20260916-092052/l3-report.json` has `ok=true`: hichain trust, bidirectional `DEVICE_FOUND`, session open, and directed payload all come from one run | Re-establish trust after a reboot before L4 |
| 3. Bridge and observability | **PASSED FOR L4 MOCK** | `qemu-runs/20260921-223749-l4/l4-verdict.json` is `ok=true`; the device bridge serialises concurrent callback writes before they enter the virtio stream | Keep the runtime artifact and its source/binary revision together |
| 4. L4 minimal G3 | **PASSED — QEMU COMPATIBILITY STACK (MOCK DECISIONS)** | `results/l4-dsoftbus-mock-20260921-223749.json`: 18 runs, `transport=dsoftbus`, `criteria_passed=true`; relay records 76 cross-device sends and 76 receives with zero rejected sends and zero invalid runtime frames | Optional: run the separate real-model gate; do not overwrite this artifact |
| 5. Submission package | **READY WITH VIDEO; FINAL REVIEW PENDING** | The committed 1280×720 / 189.4s video decodes fully; required docs and evidence checks pass | Run the clean-clone rehearsal after L4 evidence is committed |

## Current claim boundary

- Verified level: **L1 bridge validation plus QEMU L2 infrastructure, L3 device trust/discovery/directed chain, and L4 mock-decision G3 communication participation**.
- QEMU L2: two nodes boot, have unique SN values, join the same virtual LAN, ping each other, and start DSoftBus 3.1.
- L3 device trust: hichain P2P group join completes with a mutually confirmed
  peer UDID. The earlier `HC_ERR_JSON_FAIL (8193)` was an unescaped
  `connectParams` string that made the request invalid JSON, not a missing
  callback. Details: `adapters/ohos/evidence/L3-REPORT.md`.
- L3 directed chain: `JoinLNN result=0`, session open on both nodes, and the
  17-byte payload arrives intact in both directions.
- L3 **CoAP discovery passes** in the same run as the rest: both nodes report
  `DEVICE_FOUND` with the peer's `networkId`/`deviceName`/`deviceTypeId`, and the two
  network ids are each other's UDID. It requires the `LD_PRELOAD` shim
  (`fixbind.so`) because this image sends discovery requests to `0.0.0.0`;
  `run_qemu_l3.ps1 -NoShim` reproduces the failure and documents that dependency.
- Verified run: `adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json`
  (`ok=true`, `sources_differ=false` — all three sections cite one run's logs).
- Trust state lives in `/data/data/deviceauth` inside the initramfs and does
  not survive a reboot; the group join has to be repeated per boot.
- L4 runtime evidence: `adapters/ohos/evidence/qemu-runs/20260921-223749-l4/l4-verdict.json`
  is `ok=true`; its paired result is `results/l4-dsoftbus-mock-20260921-223749.json`.
  It records 76 cross-device sends/receives and zero rejected sends or invalid runtime
  frames. Agent decisions are mock decisions in this artifact.
- Offline regression and L4 relay integration are run before each branch handoff.
- QEMU/openEuler Embedded is a DSoftBus-compatible evaluation environment, not
  a substitute for claiming verified OpenHarmony hardware.

## Version constraint discovered

The downloaded official image is openEuler Embedded 22.03 LTS SP4 with kernel
5.10.0 and DSoftBus 3.1. The current image starts DSoftBus through:

```bash
softbus_server_main > /tmp/softbus_server.log 2>&1 &
```

If the environment is later switched to DSoftBus 3.2, the start command becomes
`/system/bin/start_services.sh softbus`.

## Formal L4 G3 — reserved single run (2026-10-06)

- Command: `adapters/ohos/run_l4_cross_device.ps1 -StartQemuPair -ResultName l4-dsoftbus-formal-20261006` (mock decisions; `-Real` not used).
- Result: `results/l4-dsoftbus-formal-20261006.json` — `criteria_passed = true`, `problems = []`;
  runner printed `ok: true` and `L4 evidence verified`; ablation check `full = 1.0 >= no_calibration = 0.333`.
- Evidence: `adapters/ohos/evidence/qemu-runs/20261006-100822-l4` (incl. `l4-verdict.json`, `l4-relay.json`).
- Same-day prerequisite re-check: **L3 reproduced and verified**
  (`adapters/ohos/evidence/qemu-runs/run-20261006-100239/l3-report.json`, `verified = true`;
  `found=1 joined=1 join_result=0 session=1 sent=1 received=1`; 17-byte payload both directions).
- Boundary unchanged: this proves the **QEMU/openEuler compatibility stack** DSoftBus two-ended G3 loop;
  it does **not** prove native OpenHarmony execution and involves no device hardware.
