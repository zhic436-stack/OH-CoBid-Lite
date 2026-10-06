# 2-1A Execution Correctness Debt Closure · 报告

> 用户 2026-09-28 裁定。**只拆两颗地雷**：D1 `RUNSTORE_OPEN_DOES_NOT_RESTORE_SEQ`、D2 `NO_KEYS`。
> **real_provider_calls = 0**（fake/deterministic/filesystem/SQLite）。
> 产物：`results/2-1A-correctness-closure.json`、`results/runstore-impact-audit.json`

**结论（唯一允许的句子）**：`EXECUTION_RESUME_PRIMITIVES_CLOSED`

含义仅为：RunStore reopen sequence correctness 已修复；empty-resource execution semantics 已修复；
2-1 orchestrator 不再依赖私有 seq workaround；原有 autonomous fake-provider control path 仍成立。
**不是** `all execution debts closed`（G-4 仍在）、**不是** exactly-once、**不是** production ready。

---

## 一、D1 · RunStore resume sequence 是 P0 correctness bug（已修）

### 根因（精确）

`RunStore.open()` 只做 `_load_manifest + _guard_fingerprint + _resolve_pack_from_manifest +
_guard_pack` —— **从不恢复 `_seq`**，而 `__init__` 把它置 0。于是 `open()` 之后第一次
`commit_step` 从 **seq 1** 重新编号（文件名 `%04d-%s.json`），后果两种：

1. step_id **不同** ⇒ 文件名不撞 ⇒ **seq 重复**（`0001-a.json` 与 `0001-c.json` 并存，
   `valid_steps()` 返回 seq `[1,1,2,2]`）+ manifest `step_count/latest_seq` **回退**；
2. step_id **相同** ⇒ 文件名相撞 ⇒ **真覆盖，审计轨迹丢失**。

### 修复（最小，未顺手重构）

新增 `RunStore._recover_seq_from_steps()`，在 `open()` 末尾调用。**权威是 `steps/` 里已校验的
durable 记录**（P0 已确立 steps 为 source of truth，manifest 只是 fast metadata）：

| 情形 | 行为 |
|---|---|
| 正常 | `next_seq = max_existing_seq + 1` |
| manifest **落后** | 以 steps 为准；记录 `manifest_behind`；**open 不回写** manifest，由下一次 commit 的 `_write_manifest` 自愈 |
| manifest **超前** | **fail closed**（`CorruptCheckpoint`）——不制造不存在的 checkpoint |
| 合法记录间**重复 seq** | **fail closed** ——不按文件名排序猜 |
| 存在**损坏** step | **遵从既有 corruption 哲学：跳过**（记入 `self.corrupt`）、不参与 seq 恢复、**不升级**为拒绝；同时 `next_seq = 1 + max(磁盘上所有已占用 seq)` ⇒ 坏文件也不会被覆盖 |

> ⚠️ **自我更正**：我第一版把"存在损坏 step"写成直接 `CorruptCheckpoint`，被既有测试
> `test_run_store.py::test_c6_corrupt_checkpoint_is_never_treated_as_valid_state`（期望 rc==9）
> **拦下**。那破坏了 P0 早已建立的"坏文件跳过、绝不当作 valid state"哲学。RS-9 的原意是
> "坏 step 不得**参与 seq 恢复**"，不是"必须中止"。已改为既守哲学、又用编号避让保证不覆盖。

### `_aligned()` workaround 已删除

`orchestrator._aligned()`（会改 RunStore 内部 `_seq`）**已删除**，降级为纯断言
`orchestrator.verify_journal_seq()`（只校验、不修改）。正确关系是
`RunStore.open()` 自己恢复正确 → orchestrator 只用 public contract。
新增回归：`test_CP6` 做源码级钉子，禁止 orchestrator 再出现 `.claim(` / `def _aligned` /
`store._seq =` / `_manifest =`。

### Reopen hard gates（RS-1..RS-10，全 PASS）

RS-1 正常 reopen `next_seq=3`｜RS-2 反复 reopen 严格单调 `1,2,3`｜RS-3 换 step_id 无重复 seq｜
RS-4 同 step_id 不覆盖历史文件｜RS-5 空 run 基线正确、首 commit 为合法首 seq｜
RS-6 manifest 落后不回退（且下一次 commit 自愈）｜RS-7 manifest 超前 fail closed｜
RS-8 重复 seq fail closed｜RS-9 坏文件不参与恢复且不被覆盖｜
**RS-10 最重要反向 control：reopen+commit 后所有旧 step bytes 逐个不变**。

---

## 二、D2 · 空资源集合语义（已修）

### 契约核查（§九）

**`resources=[]` 在现有 task contract 中合法。** 证据：`planner_dispatch.validate_schema` 只要求
`deliverables` 与 `evidence` 非空，**没有任何 validator 要求 `affected_resources` 非空**。
⇒ 这不是 admission validation 漏洞，**无 `NO_KEYS_CONTRACT_MISMATCH`**，D2 按执行语义 bug 修。

### 根因

`resource_locks.acquire(owner, [])` 在归一化后为空时返回 `{"ok": False, "reason": "NO_KEYS"}`；
`worker_runtime --db` 路径把任何 `not ok` 当作"资源拿不到" ⇒ `board.release` + `rc=4`
⇒ **零声明资源的 task 永远到不了 RUNNING**。

### 修复后的语义（数学上正确）

> 没有需要互斥的资源 ⇒ **不创建任何 lock row**，但资源门**成功通过**。
> `empty resource set != lock acquisition failure`

`acquire` / `renew` / `release` 三者在空集合上都是 **coherent no-op**：
`{"ok": True, "reason": "NO_RESOURCES_REQUIRED", ...}`。
**没有**任何 `__dummy_resource__` / `global_lock` 之类假资源（既没降低并发能力，也没污染资源语义）。

### NO_KEYS hard gates（NK-1..NK-7，全 PASS）

NK-1 空资源 task 在 `--db` 路径 claim → RUNNING → execute → **REVIEW**（真实日志见下）｜
NK-2 空资源不产生 phantom row｜NK-3 两个空资源 task 互不冲突｜
NK-4 非空资源互斥**完全不变**（`RESOURCE_BUSY`）｜NK-5 multi-resource all-or-none 不变（不得部分占用）｜
NK-6 空集合生命周期一致、不留 lease｜NK-7 过期/takeover 语义不变。

真实 Worker 日志（NK-1 证据）：

```
[board] claim   {'ok': True, ... 'task_id': 'T-Z', 'state': 'CLAIMED'}
[board] acquire {'ok': True, 'reason': 'NO_RESOURCES_REQUIRED', 'keys': [], 'lease_expires_at': None}
   [board] RUNNING RUNNING
   step 1 -> run_command python -c pass
   step 2 -> submit
任务状态流转：{"ok": true, "task_id": "T-Z", "from": "RUNNING", "to": "REVIEW"}
```

---

## 三、新登记的发现（**未修**，需裁定）

### `ZERO_RESOURCE_TASK_CANNOT_BE_ACCEPTED_NO_CHANGE`

`review_gate.pre_accept` 在 `changed_resources` 为空时报 **`NO_CHANGE`(blocking)**。
空资源 task 不能写任何文件 ⇒ 无法产生 material change ⇒ **永远过不了预验收** ⇒ BLOCKED。

- **这不是 D2 的 bug**：D2 已修，NK-1 已证明空资源 task 能到 REVIEW；
- §十九 要求零资源 E2E 走到 DONE，**实测止于 BLOCKED**，原因就是这条；
- **未修**：属 ReviewGate 验收语义（§十五 明确不得重开）；
- **对下一步的实际影响（重要）**：真实 Provider canary 里，
  **每个 dispatch task 必须至少产生一个非空产物文件，否则必然 BLOCKED。**

---

## 四、历史影响审计（§八，只读）

`audit_runstore_impact.py`：以 **RunStore 签名**（`manifest.json` + `steps/` + `schema_version`
+ `run_id`）识别，**不猜普通 JSON**。

```
runs_found = 8   by_class = {clean: 8}   polluted_history_detected = false
```

8 个 run：2 个 `demo-runs/2026092*`、4 个 canary worker-T1 journal、1 个 `demo-ws/review-journal`、
1 个 `real-runs/20260924-004529`。**全部 clean ⇒ 无 STOP-1，历史 accepted evidence 未被污染。**
审计只读，**未修任何历史文件**。

（首版审计签名要求 `context_pack` 字段 ⇒ 假阴性（扫到 0 个）；已放宽并重跑，这是我自己发现并纠正的。）

---

## 五、2-1 不变量仍成立（§十八/§十四）

- one-command `python run_orchestration_fake.py` → **rc=0、SUCCESS**；A/B/C 全 **DONE**；
  产物 `sandbox/a.txt`/`b.txt`/`verify.log` 完好；`real_provider_calls = 0`；
  `max_active_workers = 1`；journal 终态 SUCCESS。
- CTRL 关键项重跑全过，**其中 CTRL-7（A DONE 后 crash → resume）现在是在
  `_aligned()` workaround 已删除的前提下 PASS** —— 这是 D1 真修好的关键证据。
- claim/probe contract CP-1..CP-6 全 PASS：probe **不**改 board、**不**取 lease、**不**取资源锁；
  probe 说 runnable 但真 claim 被拒时**以 claim 为准**；`DEPS_NOT_DONE` 仍是 skip；
  orchestrator 源码里**没有**权威 claim 路径。
- **claim authority 仍唯一属于 WorkerRuntime**（裁定 §二 的
  `Orchestrator owns deterministic scheduling intent; WorkerRuntime owns authoritative task claim`）。

## 六、旧 run 兼容（§十七）

对既有 clean run `demo-runs/20260924-004050-81c6b5ec` 做**只读** open 特征化：
`valid_steps` 数量不变、`_seq == max(durable seq)`、`corrupt == []`、**step bytes 逐个不变**。
并区分两件事：**持久化兼容**（不传指纹即可 open）与 **workflow fingerprint 兼容**
（指纹不匹配仍按既有 contract 拒绝静默 resume；显式 `allow_fingerprint_change=True` 才放行）。

## 七、workflow fingerprint before/after（§十六）

| | before（1-5 记录） | after |
|---|---|---|
| legacy | `e26934b8e2cfc0b90e9facdf01c90c49dd508202436c5d3ef2752c590436bfe4` | `9efcda64349988ecafc5c17d0d182de835d6982543291e5c33cb36a2bd3ccf3f` |
| `@3` | `8a12691721f309c859ea0a49df55c2e07c4ac23227dd6874b87b8f66c3a6a591` | `64bb232ea8e03d971f46d06fa97763d41710b24116e76b25595589fef7f621d5` |

**变化原因（预期结果）**：唯一被改的 MODULES 文件是 `run_store.py`（D1 修复）。
`resource_locks.py` 不在 MODULES 内，故不进入指纹。

**memo / call-key 黄金向量：byte-identical（PASS ⇒ 无 `UNEXPECTED_MEMO_SEMANTICS_DRIFT`）**

```
memo legacy  c6b5e18f0798e35cecbe60761478ecd5   ✓
sf v3        b70142cd3ef61c97715dce70abe0ce83023819aca17b06807e346fd0ae580587  ✓
memo v3      a27fab7a157e97490e4ba25ff7cb17a1   ✓
```

两个 execution primitive 都**不参与** model prompt semantics，与实测一致。

## 八、验收

| 项 | 结果 |
|---|---|
| `test_correctness_closure.py` | **24 passed** |
| `test_orchestration.py` | **17 passed** |
| 全量回归 | **409 passed**（此前 385，**零既有测试被破坏**） |
| one-command happy path | **SUCCESS** |
| `real_provider_calls` | **0** |
| 审计 | 8 runs / 8 clean / 0 polluted |

## 九、本轮未做

未做 real provider / parallel / multi-worker / dynamic DAG / automatic BLOCKED→READY /
exactly-once / effect journal / online learning / bidding / manager Agent / token 优化 /
Context Manager 优化 / reset tuning / cache 优化 / OpenHarmony UI / 真机 / PPT。
**G-4 `LEASE_LIVENESS_DEBT` 保持未扩 scope**（未改 Workboard lease protocol）。
`D:\OH-CoBid-Lite` 全程只读。
