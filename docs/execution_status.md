# Execution status

Last updated: 2026-09-15

Handoff owner: dsh

L3 bring-up retrospective: [`retrospective-l3.md`](retrospective-l3.md)

This is the compact status board for the competition execution plan. It
separates completed engineering work from unverified environment claims.

| Phase | Status | Authoritative evidence | Next gate |
|---|---|---|---|
| 1. QEMU environment | **COMPLETED** | QEMU 11.1.0 installed; official openEuler Embedded 22.03 LTS SP4 image SHA256-verified; both nodes boot and ping each other | Keep the environment reproducible |
| 2. L3 two-node DSoftBus | **PASSED — TRUST + DISCOVERY + DIRECTED CHAIN** | hichain P2P group join completes on both sides with the peer UDID (`addId`); `JOIN_DONE result=0`; `SESSION_OPENED result=0` on both nodes; directed payload `OHCOBID_L3_PROBE` arrives intact. Machine-readable report: `adapters/ohos/evidence/qemu-runs/l3-report.json` | Close CoAP discovery (`DEVICE_FOUND` is still `found=0`), then run L4 |
| 3. Bridge and observability | **PARTIAL** | Python bridge tests pass; Zig cross-compiler and real QEMU probe are runnable | Use the probe only after device trust succeeds |
| 4. L4 minimal G3 | **OFFLINE MINIMAL DONE (2026-09-16)** | `results/l4_min_g3.json`: 3 tasks x 1 seed, mock LLM. G3_ohcobid_full success 1.000 / undetected-error 0.000; ablation `no_calibration` drops to 0.333 with objection rate 0.67; G0_single undetected-error 0.667 | Cross-device G3 (over the DSoftBus bridge) still open: the bridge `send` is a stub returning ok=false |
| 5. Submission package | **DEFERRED** | `deliverables/README.md` records the owner decision; PPT/video draft files are internal only | Finish OpenHarmony implementation, then create and review the final PPT/video |

## Current claim boundary

- Verified level: **L1 bridge validation plus QEMU L2 infrastructure plus the L3 device-trust and directed-message chain**.
- QEMU L2: two nodes boot, have unique SN values, join the same virtual LAN, ping each other, and start DSoftBus 3.1.
- L3 device trust: hichain P2P group join completes with a mutually confirmed
  peer UDID. The earlier `HC_ERR_JSON_FAIL (8193)` was an unescaped
  `connectParams` string that made the request invalid JSON, not a missing
  callback. Details: `adapters/ohos/evidence/L3-REPORT.md`.
- L3 directed chain: `JoinLNN result=0`, session open on both nodes, and the
  17-byte payload arrives intact in both directions.
- L3 **CoAP discovery now passes** in the same run as the rest: both nodes report
  `DEVICE_FOUND` with the peer's `networkId`/`deviceName`/`deviceTypeId`, and the two
  network ids are each other's UDID. It requires the `LD_PRELOAD` shim
  (`fixbind.so`) because this image sends discovery requests to `0.0.0.0`;
  `run_qemu_l3.ps1 -NoShim` reproduces the failure and documents that dependency.
- Verified run: `adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json`
  (`ok=true`, `sources_differ=false` — all three sections cite one run's logs).
- Trust state lives in `/data/data/deviceauth` inside the initramfs and does
  not survive a reboot; the group join has to be repeated per boot.
- Offline regression baseline: **260 passed**.
- L4 must remain marked incomplete until its own runtime evidence exists.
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
