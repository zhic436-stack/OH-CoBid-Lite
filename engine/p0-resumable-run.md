# P0 · 可恢复的 Run 持久化（run_store）

> 原名：`P0-可恢复Run.md`（2026-11-01 改名为 ASCII，内容未变）

> 2026-09-23 实施。**范围严格限定在 P0**：只做"可恢复的 Run 持久化"。
> 没有做 planner_dispatch / workboard / resource_locks / workspace ， 那些是 P1。
> 零新增第三方依赖（纯标准库；判据 8 由 AST 扫描自动验证）。

## 一、交付物

| 文件 | 作用 |
|---|---|
| `run_store.py` | 核心：manifest + 每步 checkpoint + 模型调用台账 + 副作用台账；原子写、校验和、指纹守卫 |
| `vdc_resumable.py` | 集成层：把 vdc_lite 接到 run_store 上（CLI：run / resume / status / list） |
| `fake_models.py` | 离线确定性假模型（仅 `COBID_FAKE_MODELS=1` 时装载，只用于测试与离线演示） |
| `test_run_store.py` | P0 验收 12 项（覆盖用户预登记的 8 条判据） |
| `runs/<run_id>/` | 每次运行的产物：`manifest.json`、`steps/`、`calls/`、`side_effects/`、`result.json` |

对 `vdc_lite.py` 的改动是**加法式观察钩子**（`on_event=None` 默认关；`_ledger_snapshot` / `_emit` 只上报，异常一律吞掉），**没有改任何判定逻辑**；改完后原有 39 项测试仍全绿。
对 `vdc_run.py` 的改动是把组队逻辑拆出 `prepare()` 以便再用，`run()` 行为不变。

## 二、钉住的 schema

run 级 `manifest.json`：`schema_version / run_id / workflow_fingerprint / status / created_at / updated_at / step_count / latest_seq / latest_step_id / meta / checksum`

每一步 `steps/0001-<step_id>.json`：`schema_version / run_id / step_id / seq / parent_step_id / workflow_fingerprint / state_before / state_after / status / created_at / extra / checksum`

`state_after` 里的 VDC 块：`ledger`（每条含 `objection_id / severity / raised_by / raised_family / status / evidence_kind / evidence_executed / evidence_passed / evidence_output / repair_round / claim`）、`lock`、`verification_grade`、`execution_allowed`、`objection_states`、`plan_sha256`、`team`。

模型调用 `calls/<key>.json`：`key / step_id / agent_id / model / family / request_id / usage / content / created_at / checksum`
副作用 `side_effects/<hash>.json`：`key / step_id / committed / meta`（文件名用 key 的哈希，因为 Windows 文件名不能含 `:`）

## 三、四个核心性质 → 实现方式

1. **每一步成功后才 commit**：`atomic_write_json` = 写 `.tmp-<随机>` → `fsync` → `os.replace`（跨卷/EXDEV 时降级为 copy+delete）。任何时刻磁盘上只有完整文件；半写临时文件在扫描时被明确标为 corrupt 并忽略。
2. **Resume 必须确定**：`run_id → 扫 steps/ 取【校验通过】的最大 seq → 恢复 state_after`；steps/ 目录是真相来源，manifest 只是快信息 ， 这样"step 已落盘但 manifest 还没更新"时崩掉也不丢步。
3. **已完成副作用不重复执行**：模型调用有幂等键 `sha256(step+agent+model+family+messages)`，命中台账直接再用（0 token）；副作用走 `side_effect_done/mark_side_effect`。重放时还会做**一致性校验**：重放的 step_id 必须与已提交的一致，否则报错而不是悄悄改写历史。
4. **版本不同禁止偷偷 resume**：`workflow_fingerprint` = 对 `gateway/registry/team_builder/vdc_lite/vdc_run/run_store/vdc_resumable` 七个文件内容的 sha256 + schema 版本；不一致直接抛 `WorkflowFingerprintMismatch`，除非显式 `allow_fingerprint_change=True`。

## 四、验收结果（判据先登记、跑完不改）

| # | 判据 | 结果 | 证据 |
|---|---|---|---|
| 1 | 每个状态转换都产生可读 checkpoint | PASS | `test_c1`：6 个 checkpoint（team_built / planner_done / critics_done / evidence_done / repair_done / lock），每个文件独立可读、带 checksum |
| 2 | 任意指定一步模拟进程退出 | PASS | `test_c2` 参数化 1..5：`--crash-after-step N` 后进程以 `os._exit(9)` 死亡，恰好留下 N 个完整 checkpoint、零半写残留 |
| 3 | 新进程通过 run_id 找到最后一次完整 checkpoint | PASS | 崩溃后另起一个**真·子进程** `resume --run-id` 恢复成功 |
| 4 | resume 后不重复已经成功的模型调用 | PASS | 崩溃前调用过的模型在恢复时全部 `[replay]` 命中台账；台账总数恒为 5（无重复）；恢复进程的新增调用 = 5 − 崩溃前已调用数 |
| 5 | Objection Ledger / Evidence / Lock 状态完整保持 | PASS | `test_c5`：崩溃+恢复的结果与不中断的一次性运行，在 `state / verification_grade / execution_allowed / 异议条数 / ledger 形状（含 evidence kind 与 passed）/ final_scheme` 上**逐项相等** |
| 6 | 损坏 / 半写 checkpoint 不会被当成有效状态 | PASS | `test_c6`：截断最后一个 step 文件 + 放一个半写 `.tmp-` 文件 → `resume_from_seq` 退回 2，两个坏文件都被列进 `corrupt` 且不参与恢复；恢复后该步被重写为完整步 |
| 7 | workflow fingerprint 不一致时拒绝静默恢复 | PASS | `test_c7`：换指纹即抛 `WorkflowFingerprintMismatch`；显式放行才可恢复 |
| 8 | 全过程零新增第三方依赖 | PASS | `test_c8`：AST 扫描三个模块的 import，全部落在 stdlib 或本项目内 |

全套离线测试：**51 passed**（原有 39 + 新增 12）。

## 五、直观演示（离线确定性假模型，可重复）

命令：
`@
python vdc_resumable.py run    --task-file task_bug.txt --level 1 --crash-after-step 3 --runs-root demo-runs
python vdc_resumable.py resume --run-id <run_id> --task-file task_bug.txt --level 1 --runs-root demo-runs
`@

第一次（跑到第 3 个 checkpoint 之后故意猝死）：
`@
[checkpoint] seq=1  team_built   已调用=0 再用=0
== 1. Planner ==
   [checkpoint] seq=2  planner_done   已调用=1 再用=0
== 2. Critics（互相独立、互不可见）==
   共 1 条异议
   [checkpoint] seq=3  critics_done   已调用=2 再用=0

!!!! 模拟进程猝死（os._exit(9)：不做任何清理、不写任何收尾）
     在第 3 个 checkpoint 落盘之后猝死
CHILD_EXIT=9
`@

第二次（新进程，同一个 run_id）：
`@
[resume] run_id=20260924-004106-3c27a653  最后一个完整 checkpoint = critics_done (seq 3)
== 1. Planner ==
   [replay] bootstrap / gpt-5.5 命中台账，未调用模型（0 token）
== 2. Critics（互相独立、互不可见）==
   [replay] planner_done / deepseek-chat 命中台账，未调用模型（0 token）
   共 1 条异议
== 3. Evidence Gate + 判定 ==
   O-0001 [major] deepseek-chat -> VALIDATED
   [checkpoint] seq=1  evidence_done   已调用=1 再用=2
== 4. 第 1 轮定向修订（只回应 1 条）==
   重验 O-0001 -> RESOLVED
   [checkpoint] seq=2  repair_done   已调用=3 再用=2
   [checkpoint] seq=3  lock   已调用=3 再用=2

======================================================================
run_id=20260924-004106-3c27a653  状态=LOCK_RESOLVED  证据等级=VERIFIED  允许执行=True
本次进程：新增模型调用 3 次；从台账再用 2 次；checkpoint 3 个
======================================================================
CHILD_EXIT=0
`@

体检：
`@
{
  "resume_from_seq": 6,
  "resume_from_step": "lock",
  "valid_steps": 6,
  "corrupt": [],
  "summary": {
    "run_id": "20260924-004106-3c27a653",
    "status": "DONE",
    "steps": 6,
    "calls": 5,
    "tokens_in": 945,
    "tokens_out": 90,
    "corrupt": 0,
    "last_step": "lock"
  }
}
`@

**这段演示要说的那句话**：多模型协商不是一次性聊天 ， 进程被杀掉之后，已经验证过的协商状态（谁提了什么异议、证据是什么、方案修到第几版）都还在，重启后**不再向模型花第二遍钱**，直接从下一状态继续。

## 六、明确没做的事（范围纪律）

- 没做 `planner_dispatch` / `workboard` / `resource_locks` / `workspace` / `event_log` / `exec_policy` ， 属 P1/P3。
- 没改 `vdc_lite` 的任何判定语义（只加了观察钩子，默认关）。
- 没引入任何第三方库。
- 演示用的是离线确定性假模型；**用真实模型跑同一条命令只需去掉 `COBID_FAKE_MODELS=1`**（未执行，等指令）。
