"""2-2C 最终修正与归档：标签更正 + 两项缺陷登记 + 报告 + WORKLOG append-only。

**只读历史 run，不修任何产品代码，不重跑。**
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
ART = os.path.join(RESULTS, "2-2C-real-provider-canary.json")
WL = os.path.join(HERE, ".project_memory", "WORKLOG.md")
OH_REPO = r"D:\CoBid-Lite"


def main():
    a = json.load(open(ART, encoding="utf-8"))

    # 标签更正：真实 Worker **确实执行**（6 步真实调用 + worker-out.json），只是没到 Review
    wl = os.path.join(a["filesystem_diff_audit"].get("_x", "") or "", "")
    a["allowed_conclusion"] = "REAL_PROVIDER_WORKER_EXECUTION_PATH_OBSERVED"
    a["allowed_conclusion_detail"] = (
        "真实 VDC(LOCK_RESOLVED) → 真实 Planner(DISPATCH_READY, 3 tasks, capability 全在 worker domain) → "
        "Workboard admission → WorkerRuntime authoritative claim → ResourceLocks → **真实 Worker 执行**"
        "（6 步真实调用，提交被契约打回：deliverables 为空）→ BLOCKED。"
        "**未到达** REVIEW/ReviewGate/Reviewer ⇒ 不得写 full control path。")
    a["label_correction_note"] = (
        "初版 finalizer 按 board state ∈ {DONE,REVIEW,RUNNING,CLAIMED} 判标签，"
        "而 T1 终态是 BLOCKED ⇒ 误落到 DISPATCH 一档；已按'Worker 真实执行'的事实更正。")

    a["findings"] = [
        {"id": "CANARY3_WORKSPACE_NOT_SEEDED",
         "severity": "high",
         "detail": ("2-2C 的 freeze 脚本未像 2-2 preflight 那样把 fixtures 拷进 "
                    "`canary/2-2C/<run_id>/workspace/input/`。真实 Worker 因此**没有输入文件可读**"
                    "（其 `test -s input/...` 步失败），最终 `changed=[]`、`deliverables 为空` 被契约打回。"
                    "硬证据：`workspace_entries = []`。"),
         "attribution": "harness/preflight 缺陷（非模型、非 capability contract、非 Worker 逻辑）",
         "fixed_this_round": False},
        {"id": "DERIVE_RUN_STATUS_BLOCKAGE_NOT_TRANSITIVE",
         "severity": "medium",
         "detail": ("`derive_run_status` 的 causal blocking 不是传递闭包：T3→T2→T1(BLOCKED) 只标到 T2，"
                    "故 `unfinished ⊄ covered` ⇒ 返回非终态 `WAITING`，而正确终态应为 `BLOCKED`。"
                    "真实数据才暴露。"),
         "attribution": "orchestrator.derive_run_status 缺陷",
         "fixed_this_round": False},
        {"id": "RUNNER_TREATS_NONTERMINAL_AS_TERMINAL",
         "severity": "low",
         "detail": "runner 把非终态 WAITING 当作 terminal 汇报；语义上 WAITING 不应 commit 终态。",
         "fixed_this_round": False},
        {"id": "PLANNER_RAW_RESPONSE_NOT_PERSISTED",
         "severity": "low",
         "detail": "2-2B 已登记；本轮未实现 additive observability（未侵入 Gateway）。",
         "fixed_this_round": False},
    ]
    a["capability_contract_validated_by_real_model"] = {
        "planner_produced_capabilities": {"T1": ["reasoning"], "T2": ["coding", "reasoning"],
                                          "T3": ["verify", "logic"]},
        "all_within_worker_domain": True,
        "planning_absent": True,
        "no_answer_baked_into_prompt": "未在 prompt 中指定任何 task 应有的 capability",
        "note": "role-scoped contract 在真实模型上生效：Planner 只使用了 worker domain 内的能力",
    }
    a["correct_terminal_if_derive_were_correct"] = "BLOCKED"
    with open(ART, "w", encoding="utf-8") as f:
        json.dump(a, f, ensure_ascii=False, indent=2)

    md = """# 2-2C Capability Contract Closure + Final Real-Provider Canary

> 用户 2026-09-28 裁定（role-scoped execution capability contract + explicit infeasibility）。
> **Canary #3 已发出（唯一一次）：17 次真实 provider 调用。**
> 本阶段同时是 **CoBid-Desk 当前架构主线的收口点**。

## 1. 契约（已落地）

`CAPABILITY_CONTRACT_VERSION = role-scoped-execution-capabilities@1`

> `required_capabilities(task)` = 执行该 task 的 **assignee role** 所需的最小 execution capabilities。
> 它不表示 Planner 自己的认知能力、分解行为、标题里的词、或全 registry 其他 role 的能力。

- `role_capability_domain(doc, role)` = 所有**允许承担该 role**的 registry Agent 的 capabilities 并集，
  **不按 AVAILABLE 过滤**（availability 是运行时状态，不得改变 taxonomy 语义）。
- `worker_capability_domain(doc)` = `role_capability_domain(doc, "worker")`
  = **`[coding, critique, logic, reasoning, verify]`**；**`planning` 在其外**
  （同样在外：`architecture / cheap / zh_writing`）。
- producer（Planner prompt 词表）已换成 worker domain；consumer（`validate_capabilities_known`）
  改为 role-scoped，并区分 `UNKNOWN_CAPABILITY` 与 `ROLE_DOMAIN_CAPABILITY`。
  **dispatch hard gate 未放松**；`capability_universe` 保留供其他用途。
- **explicit infeasibility**：`{"capability_infeasible":{task_intent, assignee_role,
  required_capability_concept, reason}}` ⇒ `DISPATCH_INVALID` +
  `PLANNER_CAPABILITY_INFEASIBLE` 早退，不生成 task、不进 Workboard、不调 Worker/Reviewer。
- **未**给 deepseek-chat 加 planning；**未**改 registry；**未**删 planning；**未** hardcode T3/planning。

## 2. ZERO-CALL 门（全 PASS）

CC **16 passed**｜targeted **78 passed**｜**全量回归 446 passed**（无旧测试破坏）｜
historical：扫描 1 dispatch / 6 tasks，**1 个不兼容实例 = 2-2A 的 T3**，其 status 为
`DISPATCH_INVALID`（**从未 accepted**）⇒ 不触发 `HISTORICAL_CAPABILITY_CONTRACT_CONFLICT`｜
goldens 未变｜2-2/2-2A/2-2B 证据 byte-identical｜OH 仓库未写｜`real_provider_calls = 0`。

## 3. Canary #3（唯一一次，immutable）

freeze digest **`1dada1fde80112a075f70c0f2b52af7e2b93c468bf90a8b6408fee05cb1a94b6`**
（parent 2-2A `918a4253…d9661`，两者不同）；budget **53** =
`vdc(12)+planner(1)+worker(2×6)+repair(2×2×6)+reviewer(2×2)`；实用 **17/53**。

| 层 | 真实结果 |
|---|---|
| VDC | `LOCK_RESOLVED` / `execution_allowed=true` / ledger 8 / scheme 588 字符 |
| **Planner** | **`DISPATCH_READY`，3 tasks**；`T1=[reasoning]`、`T2=[coding,reasoning]`、`T3=[verify,logic]`，**全部落在 worker domain 内，`planning` 消失**（prompt 未指定任何答案） |
| Workboard | **admission 成功**（3 tasks，`T2 deps T1`、`T3 deps T2`） |
| Worker | **authoritative claim + ResourceLocks + 真实执行 6 步**（deepseek-chat） |
| Review | **未到达**（Worker 提交被契约打回：`deliverables 为空` ⇒ `BLOCKED`） |

**最强允许结论：`REAL_PROVIDER_WORKER_EXECUTION_PATH_OBSERVED`**
（真实 Worker 已执行，未通过 ReviewGate ⇒ **不得**写 full autonomous control path）。

## 4. 本轮登记的缺陷（均未修、未重跑）

1. **`CANARY3_WORKSPACE_NOT_SEEDED`（high）**：2-2C freeze 脚本未把 fixtures 拷进
   `workspace/input/`（2-2 preflight 做过）⇒ 真实 Worker **没有输入可读** ⇒ `changed=[]`、
   提交被契约打回。硬证据 `workspace_entries = []`。**归因：harness/preflight 缺陷**，
   不是模型失败、不是 capability contract、不是 Worker 逻辑。
2. **`DERIVE_RUN_STATUS_BLOCKAGE_NOT_TRANSITIVE`（medium）**：causal blocking 非传递闭包
   （T3→T2→T1(BLOCKED) 只标到 T2）⇒ 误判非终态 `WAITING`，而正确终态应为 `BLOCKED`。
3. `RUNNER_TREATS_NONTERMINAL_AS_TERMINAL`（low）。
4. `PLANNER_RAW_RESPONSE_NOT_PERSISTED`（low，2-2B 已登记）。

## 5. 结论与停机

**CoBid-Desk 当前架构主线在此收口。** 无论结果如何都 STOP：不创建 2-2D、不进入 2-3、
不扩 Agent、不换模型、不重跑 canary、不修下一个问题。

`NEXT_MAINLINE = COMPETITION_EVIDENCE_CLOSURE`
（L4 Evidence Audit + Submission Version Binding + Platform Positioning +
OpenHarmony 6.0.0.1 Evidence Gap Decision）—— **仅登记，未执行。**

**不得**写：production ready / reliability proven / exactly-once / at-least-once / parallel /
multi-worker / dynamic DAG / online learning / token optimal / OpenHarmony execution proven /
real-device proven / competition complete。
"""
    with open(os.path.join(HERE, "2-2C-capability-contract-closure.md"), "w",
              encoding="utf-8") as f:
        f.write(md)

    wk = """

---

## 2026-09-28 · **2-2C Capability Contract Closure + Final Real-Provider Canary**（唯一一次；`real_provider_calls = 17`）

**结论：`REAL_PROVIDER_WORKER_EXECUTION_PATH_OBSERVED`**（真实 Worker 已执行，未通过 ReviewGate）。
契约 `2-2C-capability-contract-closure.md`；freeze `results/2-2C-canary-freeze.json(+.sha256)`；
artifact `results/2-2C-{contract-before,role-capability-domain,explicit-infeasibility-contract,
change-plan,historical-capability-compatibility,controlled-objective-feasibility,
zero-call-preflight,evidence-integrity,call-budget,real-provider-canary,filesystem-diff}.json`。

### 契约（role-scoped-execution-capabilities@1）

`role_capability_domain(doc, role)` = 所有**允许承担该 role** 的 Agent 的 capabilities 并集，
**不按 AVAILABLE 过滤**（taxonomy ≠ runtime state）。`worker_capability_domain` =
`[coding, critique, logic, reasoning, verify]`，**`planning` 在外**。
producer（prompt 词表）换 domain、加 minimal-sets 规则；consumer 改 role-scoped 并区分
`UNKNOWN_CAPABILITY`/`ROLE_DOMAIN_CAPABILITY`；新增结构化
`capability_infeasible ⇒ DISPATCH_INVALID/PLANNER_CAPABILITY_INFEASIBLE` 早退。
**未**加 planning、**未**改 registry、**未**删 planning、**未** hardcode T3/planning、
**未**放松 hard gate；`capability_universe` 保留。

### ZERO-CALL 门全 PASS

CC **16**；targeted **78**；**全量回归 446**（无旧测试破坏）；historical 1 dispatch/6 tasks，
唯一不兼容实例是 2-2A 的 T3（status `DISPATCH_INVALID`，**从未 accepted**）；
goldens 未变；2-2/2-2A/2-2B 证据 byte-identical；OH 未写；`real_provider_calls = 0`。

### Canary #3

freeze **`1dada1fde80112a075f70c0f2b52af7e2b93c468bf90a8b6408fee05cb1a94b6`**
（parent 2-2A `918a4253…d9661`）；budget **53**；实用 **17/53**（gpt-5.5×2、deepseek-chat×7、
glm-4-flash×8；tokens in 22808 / out 3145；cached unknown）。
VDC `LOCK_RESOLVED`/`execution_allowed=true`/ledger 8 ⇒ **真实 Planner `DISPATCH_READY` 3 tasks**，
`T1=[reasoning] T2=[coding,reasoning] T3=[verify,logic]` **全部在 worker domain 内、planning 消失**
（prompt 未指定任何答案）⇒ **admission 成功** ⇒ **claim + ResourceLocks + 真实 Worker 执行 6 步**
⇒ 提交被契约打回（`deliverables 为空`）⇒ `BLOCKED`；**未到达 Review**。

### 登记缺陷（未修、未重跑）

1. **`CANARY3_WORKSPACE_NOT_SEEDED`（high）**：免费脚本未把 fixtures 拷进 `workspace/input/`
   （2-2 preflight 做过）⇒ 真实 Worker 无输入可读（`workspace_entries = []`）⇒ 产出为空。
   归因 harness/preflight，**不是**模型/capability/Worker 逻辑问题。
2. **`DERIVE_RUN_STATUS_BLOCKAGE_NOT_TRANSITIVE`（medium）**：T3→T2→T1(BLOCKED) 只标到 T2
   ⇒ 误判非终态 `WAITING`，正确终态应为 `BLOCKED`。
3. `RUNNER_TREATS_NONTERMINAL_AS_TERMINAL`（low）｜4. `PLANNER_RAW_RESPONSE_NOT_PERSISTED`（low）。

### 停机

**CoBid-Desk 当前架构主线在此收口**：不创建 2-2D、不进入 2-3、不扩 Agent、不重跑 canary、不修下一问题。
`NEXT_MAINLINE = COMPETITION_EVIDENCE_CLOSURE` **仅登记，未执行**。
不得写 production ready / reliability proven / exactly-once / parallel / multi-worker /
dynamic DAG / OpenHarmony execution proven / competition complete。**停机。**
"""
    with open(WL, "a", encoding="utf-8") as f:
        f.write(wk)
    print(json.dumps({"allowed_conclusion": a["allowed_conclusion"],
                      "findings": [x["id"] for x in a["findings"]],
                      "artifact": ART, "report": os.path.join(
                          HERE, "2-2C-capability-contract-closure.md"),
                      "worklog_lines": len(open(WL, encoding="utf-8").read().splitlines())},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
