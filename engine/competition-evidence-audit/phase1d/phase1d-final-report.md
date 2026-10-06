# Phase 1D — One-Shot L4 Evidence Closure Run（Preflight 停止）

> `real_provider_calls=0`｜`formal_runs=0`｜`semantic_reruns=0`｜`OH_repo_writes=0`｜
> `native_OH_builds=0`｜`large_source_sync=0`。耗时 1.0s。

## 结果

**`FORMAL_RUN_NOT_STARTED`／`formal_run_count = 0`／`preflight_pass = false`。**

机械阻塞集合：`["qemu-system-aarch64_ABSENT", "qemu-system-x86_64_ABSENT", "qemu-img_ABSENT", "hdc_ABSENT", "NO_QEMU_IMAGE_FOUND"]`

- 必需二进制：`{"qemu-system-aarch64": "ABSENT", "qemu-system-x86_64": "ABSENT", "qemu-img": "ABSENT", "hdc": "ABSENT"}`
- 找到 image：`无`
- L4 harness **存在**：`{"adapters/ohos/run_l4_cross_device.ps1": true, "adapters/ohos/run_bridge_channel.ps1": true, "adapters/ohos/run_qemu_l3.ps1": true, "adapters/ohos/run_qemu_pair.ps1": true, "adapters/ohos/bridge_host.py": true, "tools/l4_gateway_relay.py": true}`
- **未运行** host-relay 类 harness：`['tools/l4_gateway_relay.py（host relay，domain ≠ COMPATIBILITY_STACK）']` —— 它的 domain 不是
  `COMPATIBILITY_STACK`，跑它只能得到**更弱且不同**的 claim，可能被误认为本次授权的结果。

## Validator 契约测试（§4，工具验证，**不计实验结果**）

- 正例（synthetic fixture）→ `CHAIN_CLOSED = True`
- 负例 A/B/C/D（message_id 不一致／payload 不一致／manifest 哈希错／receiver 缺失）
  → 全部 `CHAIN_NOT_CLOSED = True`
- I1–I8 为 gating；I9/I10 仅作 provenance/domain 限定（符合 §20）

## 为什么不硬跑

本阶段锁定的 claim 是 **compatibility-stack 环境**下的双端闭合。当前 QEMU 与 image 均缺失，
环境**无法实例化** ⇒ 按 §5 必须 STOP，且**不得自行修完环境后继续**（需你重新授权）。
把唯一那一次 formal run 用在一个不满足 environment identity 的替代品上，会污染
`evidence_domain` 并制造一次看起来像证据的东西——这比"没跑"更糟。

## OH 完整性

HEAD `121f9506fb31b418028dee655e293e118d56c171`｜branch `codex/l4-submission-hardening`｜dirty(-uall) `196`｜
`OH_REPO_MUTATED_BY_PHASE1D = false`。
Phase 1C `bundle-v1` **未触碰**。

## 登记

`ONE_SHOT_L4_FORMAL_RUN_NOT_STARTED_PREFLIGHT_INFEASIBLE`
（**不得**登记 `COMPATIBILITY_STACK_L4_RAW_EVIDENCE_CHAIN_CLOSED`，因为 run 未发生）。
