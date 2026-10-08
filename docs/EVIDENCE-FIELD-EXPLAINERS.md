# 证据字段解释：r191 的三个可疑字段（评委追问预案）

> 目的：把 `r191` 记录里三个容易被误读的字段讲清楚**它们是什么、怎么产生的、能证明什么、不能证明什么**。
> 全部结论来自**现有记录与代码**（无需重跑），引用位置可逐条复核。

---

## 1. `vdc_real_provider_calls = null`

### 怎么产生的
`engine/project_pipeline.py`（写入 `pipeline-result.json`）的取值方式是：**在 VDC 的 lock/result 里找一个整数字段**，找到就取，找不到就保持初始值 `None`：

```python
for name in (...):                     # 逐个候选字段名
    if isinstance(lock.get(name), int):
        vdc_calls = lock[name]
        break
...
"vdc_real_provider_calls": vdc_calls,   # 没找到 ⇒ None ⇒ JSON 里是 null
```

⇒ **`null` = “该整数计数字段在本次 VDC 记录中不存在”**，
⇒ **不等于 0，也不构成“发生过真实 provider 调用”的证明**。（这一点与评委的判断一致。）

### 审计里它被怎么用
`engine/_closure_final.py`：

```python
_calls = _j.get("vdc_real_provider_calls")
rec("reviewer/cost audit（reviewer≤4/任务、VDC 调用有记录）",
    (not calls or all(c <= 4 for c in calls)),          # ← 判定用的是 calls（各任务 reviewer 次数）
    "reviewer=%s | vdc_provider_calls=%s" % (calls, _calls))  # ← _calls 只用于打印
```

⇒ **判定用的是 `calls`（reviewer ≤ 4/任务）**；`_calls`（即该字段）**只被打印**，没有参与 PASS/FAIL。

### 能证明 / 不能证明
- ❌ 不能证明“VDC 阶段发生了 N 次真实 provider 调用”；
- ✅ 能证明的是：**VDC 阶段确实观察到了**（`vdc_stage_observed=true`），并留下**可校验的产物指纹**，
  `vdc_result_path`（`...\vdc\run\20261006-043700-3101cb2d\result.json`）、
  `vdc_result_digest = 1290b6569bfed1943fc803cc708d521f8408ed93db6f15265ae915bd503605ef`、
  `vdc_lock_state = LOCK_RESOLVED`、`vdc_execution_allowed = true`、`planner_received_vdc_output = true`。
- ⚠️ 措辞修正：审计项标题里的“**VDC 调用有记录**”应改成“**VDC 阶段产物可校验**”，否则读者会把 `null` 当成次数。

---

## 2. `source_untouched = false`（`source_digest_before ≠ after`）

### 摘要算法覆盖什么
`engine/project_runner.py`：

```python
def digest_tree(root):
    for dirpath, dirnames, filenames in os.walk(root):     # 整树遍历
        ...
        out[rel] = sha256_file(p)                          # 逐文件 sha256，无排除规则
```

⇒ 它把 `root` 下**所有文件**都算进去，**没有**排除 `__pycache__`、`*.pyc`、备份目录等生成物。

### 该源项目里有什么
`D:\CoBid-Desk`（r191 的 `source_project_path`）实测：

| 项 | 数量 |
|---|---|
| `__pycache__` 目录 | **45** |
| `*.pyc` 文件 | **1282** |
| 内含的无关备份目录 | `backup-OH-CoBid-Lite-mirror-20261006-2257\`（其中有 git pack 等） |

⇒ Python 只要**导入模块**就会重写 `__pycache__/*.pyc` ⇒ **只要跑过一次，整树摘要必然变化**。

### 运行时的显式声明
同一次运行记录里：`"auto_apply_to_source": false`（且本次 objective 本身就写明 `AUTO_APPLY_TO_SOURCE=false`），交付物写在**隔离的** `run_dir\workspace`（`D:\CoBid-ProjEctRuns\phase4b-r191\...\workspace`）。

### 到底哪些文件变了（决定性证据：`artifacts/project-diff.patch`，724 B，全文）

```
# project-diff  (project-runner@1, deterministic, 不依赖 .git)
~ modify .pytest_cache/v/cache/lastfailed  6071551efb126f54 -> 1dca5266be82487e
~ modify .pytest_cache/v/cache/nodeids     f69cf8b418afcc6b -> c6b5b56a337b6df9
+ create pyproject.toml                    sha256=15a4a768cb5bc876
~ modify results/phase3a-engineering-closure/planner-raw-persistence-proof.json  0daba995f7f13d0e -> 6aed9fc85f78e872
+ create src/__pycache__/cli.cpython-313.pyc  sha256=f348686f5a6a25fe
+ create src/cli.py                        sha256=55829ba968df969b
+ create tests/__pycache__/test_cli.cpython-313-pytest-9.1.1.pyc  sha256=57be2754a8cfc178
+ create tests/__pycache__/test_cli.cpython-313.pyc  sha256=8d1d90c3f121c9bb
+ create tests/test_cli.py                 sha256=52b6cd1d7259b11e
```

逐条归类：

| 类别 | 文件 | 解释 |
|---|---|---|
| **本次交付物（3 个）** | `pyproject.toml`、`src/cli.py`、`tests/test_cli.py` | 正是本次 objective 要求实现的内容（CLI + 测试），**是运行产生的交付物** |
| 运行自写记录（1 个） | `results/phase3a-engineering-closure/planner-raw-persistence-proof.json` | 运行过程落盘的记录 |
| 生成物（4 个） | `.pytest_cache/v/cache/*`（2）、`src/__pycache__/*.pyc`、`tests/__pycache__/*.pyc`（2） | 跑测试/导入模块必然生成或重写 |

### 能证明 / 不能证明（以此 patch 为准）
- ❌ `source_untouched=false` **不能**说明“管线改写了源项目既有代码”：**没有任何既有源码被 `~ modify`**；
- ❌ 但它**也不能**被描述为“源项目不变”：本次运行**在源项目内创建了 3 个交付物文件**（新增，非改写）；
- ✅ 正确表述：**“隔离执行 + 未回写源项目（`AUTO_APPLY_TO_SOURCE=false`）：没有既有源码被修改；但运行在源项目树内创建了 3 个交付物文件（`pyproject.toml`/`src/cli.py`/`tests/test_cli.py`），并产生测试缓存与字节码，故整树摘要必然变化、`source_untouched=false`。”**
- ✅ 另可与闭包审计的独立结论并列引用：`[PASS] isolated source：源树无 run 交付物 → D:\CoBid-Desk 无 cli 交付物`（审计检查的是**交付物未落回源树**，与上面的“创建了源文件”并不矛盾，前者检查的是 run 交付物的复制回写）。
- 🔧 若要把它变成**可用的正面证据**，需要：摘要算法排除生成物（`__pycache__`/`*.pyc`/备份），并只对**受版本控制/与交付相关的文件集**做前后比对。

---

## 3. `finalization` / 终态

- 记录里 `finalization` 出现在异常路径分支（`engine/project_pipeline.py`：`source_untouched=(_after == src_before), finalization="EXCEPTION_PATH"`）；
- r191 的终态是 **`SUCCESS`**（`engine/EVIDENCE-RUNS/r191/pipeline-result.json` 与 `closure-24of24.log`），**不是**异常路径；
- ⇒ 引用终态时请连同 `contract` / `phase` / `run_dir` 一起引用，避免与异常路径的同名字段混淆。

---

## 4. 因此，关于 r191 的**可辩护表述**（建议替换现有过强措辞）

> ✅ 可用：**“在隔离 workspace 中完成一次完整自主生命周期（真实模型）：全部必需任务 DONE → canonical `PROJECT SUCCESS` → 只读闭包审计 R1–R11 24/24；交付物写入独立 run_dir，未对源项目做应用（`AUTO_APPLY_TO_SOURCE=false`）。”**
>
> ❌ 不要用：~~“源项目不变 / 源树未被触碰”~~（与 `source_untouched=false` 冲突）；
> ❌ 不要用：~~“VDC 真实 provider 调用 N 次”~~（该字段为 `null`）。

---

## 5. 复核命令（读者可自行验证）

```powershell
# 字段本身
Get-Content engine\EVIDENCE-RUNS\r191\pipeline-result.json | Select-String 'vdc_real_provider_calls|source_digest|source_untouched|auto_apply'
# 取值与消费逻辑
Get-Content engine\project_pipeline.py    | Select-Object -Skip 225 -First 26
Get-Content engine\_closure_final.py      | Select-Object -Skip 205 -First 28
Get-Content engine\project_runner.py      | Select-String 'def digest_tree' -Context 0,12
# 源项目里的生成物规模
(Get-ChildItem D:\CoBid-Desk -Recurse -Directory | Where-Object Name -eq '__pycache__').Count
(Get-ChildItem D:\CoBid-Desk -Recurse -File -Include *.pyc).Count
```
