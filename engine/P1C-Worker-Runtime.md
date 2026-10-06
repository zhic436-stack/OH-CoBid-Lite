# P1-C · Worker Runtime —— 一个真实 Worker 第一次在受控 workspace 里干完一个真实任务

> 2026-09-23 实施。目标（用户原话）：**让一个真实 Worker Agent 第一次在受控 workspace 里完成一个真实任务，
> 并留下完整、可恢复、可审计的执行轨迹。** 这一刀让项目从"能决策/调度的系统"跨到"真能组织 AI 干活的系统"。

## 一、交付物

| 文件 | 作用 |
|---|---|
| `workspace.py` | 受控工作目录：**物理边界**（realpath 必须在 root 内）+ **授权边界**（只改声明过的资源，且必须持有对应资源锁） |
| `event_log.py` | append-only 执行轨迹：一事件一文件 + 链式指针 + checksum；**不是裁决权威** |
| `worker_runtime.py` | Worker 循环：任务书 → 文本 JSON 动作协议 → 程序执行 → 观测 → 完成契约 |
| `test_p1c.py` | 15 项离线验收（边界、授权、命令策略、契约、状态机、日志非权威、篡改检测） |
| `sandbox/test_port_util.py` | 真实任务的验收测试（证据命令的被执行物） |

## 二、四件事怎么落的

**1. Workspace** —— 两重边界，缺一不可：
- 物理：`../x`、绝对路径、目录逃逸一律 `OutOfBounds`；
- 授权：只允许改任务声明过的资源；**写之前必须持有 P1-B 的资源锁**（目录型资源可继承给子文件）。
  真实运行里就上演了一次：模型先试图写 `port_util.py`（不在声明里）→ 被拒 `NOT_DECLARED`，
  它自己改去写 `sandbox/port_util.py` 才成功。

**2. Worker Runtime** —— 给任务书（目标/交付物/验收方式/允许资源/已锁定方案/步数预算），
让模型每一步输出**一个 JSON 动作**（list_dir / read_file / write_file / run_command / submit），
程序解析→校验→执行→把观测喂回去。可用模型不保证 function-calling，所以用文本 JSON 协议；
但这与 Evidence Gate 是同一种权力结构：**模型提议，程序决定并执行**。
命令在 workspace 根目录下跑，带允许前缀 + 黑名单（`rm` / `curl` / `>` 等一律拒绝）。

**3. Event Log** —— 25 个事件、一事件一文件、链式指针、逐个 checksum。
读、写、命令、观测、拒绝、提交、打回全部留痕，可 `verify()`、可 `derive()` 出事实。
**硬规矩：它不是裁决权威** —— 有测试专门钉死"往日志里写一条 ′我成功了′ 不会让任务变成 DONE"，
以及"事件被篡改必须能被发现"。

**4. 完成契约** —— Worker 不能自己说"我做完了"。提交时必须给
`{deliverables, changed_resources, commands_run, evidence_results, unresolved_issues}`，
而且**事实类字段由程序推导**：`changed_resources` 来自磁盘 diff、`commands_run` 来自事件日志、
`evidence_results` 由**程序亲自重跑**验收命令。模型的声明与程序事实矛盾就打回重来。
过了才 `RUNNING -> REVIEW`，**绝不直接 DONE**。

## 三、真实运行（run: demo-runs/p1c-log）

`@
[board] claim   {'ok': True, 'reason': 'CLAIMED', ...}
[board] acquire {'ok': True, 'reason': 'ACQUIRED', 'keys': ['d:/cobid-desk/demo-ws/t1/sandbox/port_util.py']}
[board] RUNNING

step 1 -> list_dir .
step 2 -> list_dir sandbox
step 3 -> read_file sandbox/port_util.py
step 4 -> read_file sandbox/test_port_util.py
step 5 -> read_file sandbox/check_port_fix.py
step 6 -> write_file sandbox/port_util.py
step 7 -> run_command python -m pytest sandbox/test_port_util.py -q
step 8 -> submit

status=SUBMITTED  步数=8  模型调用=8  tokens 12288/317
changed=["sandbox/port_util.py"]
  验收：python -m pytest sandbox/test_port_util.py -q -> PASS
任务状态流转：{"ok": true, "task_id": "T1", "from": "RUNNING", "to": "REVIEW"}
`@

事件日志：25 个事件（task_started 1 / model_call 8 / list_dir 2 / read_file 3 / write_file 1 /
run_command 1 / observation 7 / submit 1 / task_finished 1），`verify() = true`，0 损坏。

真实产出的工件（`demo-ws/T1/sandbox/port_util.py`）：

`@python
def get_port(config):
    port = config.get("port")
    if port is None:
        return DEFAULT_PORT
    port = int(port)
    if not 0 <= port <= 65535:
        raise ValueError("port must be between 0 and 65535")
    return port
`@

**这是一段真代码、真跑过验收、真的把 port=0 的坑修掉了。**
这是项目第一次由 AI 在受控环境里产出一个通过机检验收的真实工件。

## 四、过程中修掉的四个真问题（都是真跑抓出来的）

1. **接线字段名不一致**：`worker_runtime` 第一版给 gateway 传的是 `base/key`，
   而 `gateway.call` 要的是 `base_url/api_key` → 0 次调用就 `HTTP_AUTH` 失败。
2. **seed 把目录展平**：`Workspace.seed()` 把 `sandbox/` 展平到 workspace 根，
   而任务声明的是 `sandbox/port_util.py` → 模型写出两份、验收命令找不到文件。
   已加 `into=` 前缀参数（**必须与任务声明的资源路径对齐**）。
3. **裸文件名与绝对路径被规范化成两个 key**：`normalize_key("port_util.py")` 判成不透明逻辑 key，
   而 workspace 侧规范化成绝对路径 → **拿着锁却判 LOCK_NOT_HELD**。
   规则改为：**给了 root 就一律按路径处理**。
4. **契约把命令副产品算成"改动"**：跑 pytest 产生 `__pycache__/*.pyc`，把模型卡在契约上打回 7 次。
   已区分三类：声明范围内的交付改动 / 命令噪音（`__pycache__` / `.pytest_cache` / `*.pyc` / `.tmp-*`）/
   **越界改动（仍然报错）**。

## 五、资格开放（用户预授权："等 P1-C 真能执行工具以后，再同时开放资格"）

已只对**真正跑通的那个模型**开放，并在 `models.json` 的 `notes` 里写明证据来源：

`@
deepseek-chat:  role_eligibility.worker = true
                supports.tools          = true
                notes: "... | 2026-09-23 P1-C：在受控 workspace 里真跑通一个任务
                        （claim->lock->RUNNING->REVIEW），证据 demo-runs/p1c-log"
`@

没有给任何其他模型开，也没有伪造任何能力声明。

## 六、P1-A 的门现在开了（用单变量复算证明，不靠重跑碰运气）

重跑 P1-A 这一次 **分解出 0 个任务**（模型采样问题，返回没解析成任务表）→ 判 `EMPTY`，
**这是真实的采样不确定性，原样记录，不重跑刷结果**。

真正干净的证据是**单变量复算**：把**上一轮那批任务原封不动**，只换注册表（资格变了）重验：

`@
旧裁决 issues: ['NO_ELIGIBLE_AGENT', 'NO_ELIGIBLE_AGENT']
单变量复算 issues: （无）
topo: ['T1', 'T2']
  候选 T1 -> ['deepseek-chat']
  候选 T2 -> ['deepseek-chat']
裁决 = DISPATCH_READY
`@

即：**同一批任务，唯一的变量是"有没有合格人才"，门就从 INVALID 翻成了 READY。**
这比"重跑到好看为止"干净得多（这也正是我们做 VDR 时定的规矩）。

## 七、诚实边界

- 真实 Worker 只跑了**一个任务、一次**；单次观测只能算观察，不能算"稳定可复现"。
- 模型用了 5 步探索 + 1 步写 + 1 步验证 + 1 步提交（12 步预算下用了 8 步）；
  **步数预算会实质影响成败**（上一版 8 步预算就没提交上）。
- `event_log` 的链是线性链，不是树；做因果回溯够用，做分支重放不够。
- 文本 JSON 动作协议是**我们的约定**，不是 provider 的 function-calling；
  换模型时要重新确认它肯不肯照这个格式输出。
- 验收命令**由程序重跑**，所以在证据里看到的是程序的实跑结果，不是模型的自述 —— 这是刻意的。

## 八、明确没做的事

没做 Cross Review（P1-D）、没做 `exec_policy` 极简策略（P3）、没做多任务并行、没做 UI、
没扩更多 provider、没为展示做任何额外实验。

## 九、链路现状

`@
用户目标 → 多模型组队 → 方案协商/异议解决 → Plan Lock → 任务 DAG
        → 认领 + 资源锁 → 【真正的 Worker 开工】← 本轮打通 → 产生真实工件
        → 交叉验收（P1-D，未做）→ 失败返修（未做）→ 最终交付（未做）
`@
