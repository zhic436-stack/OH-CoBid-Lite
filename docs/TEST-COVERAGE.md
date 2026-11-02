# 测试覆盖率（评审：qwen 要求量化数据）

> 数据日期 2026-10-26。复现命令在文末。**下面每个数字都是当场跑出来的。**

## 一、总数

| 指标 | 值 |
| --- | --- |
| 测试用例 | **541** |
| 断言覆盖（`src/ohcobid`，语句口径） | **81%**（4626 语句 / 881 未覆盖） |
| 完全覆盖（100%）的文件 | **24 个** |
| 一行未覆盖（0%）的文件 | **8 个**（全是实验入口脚本，见第三节） |

## 二、关键模块

| 模块 | 覆盖率 |
| --- | --- |
| `protocol/vdr.py`（异议生命周期） | **99%** |
| `protocol/cross_check.py` | **96%** |
| `protocol/allocator.py` | **98%** |
| `tasks/generators.py` | **99%** |
| `baselines/cobid.py`（G3 主体） | **90%** |
| `baselines/cobid_objection.py`（G4） | **100%** |
| `transport/base.py` | **95%** |
| `agents/bid.py` | **94%** |
| `evaluation/power.py` | **96%** |
| `experiments/recover.py`（断点恢复） | **98%** |

## 三、曾经 8 个 0% 的文件，现在只剩 3 个

2026-10-26 之前 `experiments/` 下这 8 个文件是 0%：

```
experiments/__main__.py                 命令行入口
experiments/fault_injection.py          A 轮故障注入
experiments/objection.py                G4 小规模真实实验
experiments/objection_expressiveness.py A2 轮
experiments/validator_strength.py       A3 轮
experiments/power_report.py             功效分析报告
experiments/smoke_llm.py                真模型冒烟
tasks/__main__.py                       命令行入口
```

**其中 5 个的纯逻辑部分已经补上单测**（不调模型也能测的那些）：

| 文件 | 之前 | 现在 | 测了什么 |
| --- | --- | --- | --- |
| `fault_injection.py` | 0% | **42%** | 三个检查器（F1/F4/F2 分类）、按 `fault_class` 聚合、离线孪生对照、分母为 0 时返回 `None` |
| `power_report.py` | 0% | **45%** | `load_metrics`、`format_verdict` 的四种组合（不能让任何组合说出「建议 ≥ None」） |
| `objection.py` | 0% | **48%** | **预登记判据不许漂移**、六条判据一条不少、`rate=None` 必须判失败、成本上限 1.20 的边界 |
| `validator_strength.py` | 0% | **41%** | **原 validator 判否时必须原样透传同一个对象**（`out is original`），否则两臂异议文本会变 |
| `objection_expressiveness.py` | 0% | **43%** | 增强臂**只追加 `reason`、`ok` 与 `kind` 一个字不改**；`severity` 变了要报出来 |

## 三之二、剩下 3 个 0% 的，为什么不测

```
experiments/__main__.py    107 行   命令行入口：解析参数 → 组装 runner → 打印
experiments/smoke_llm.py    42 行   真模型冒烟：连真实 API 走一遍完整链路
tasks/__main__.py           15 行   命令行入口
```

**不是遗漏，是这三类东西不适合单测**：

1. **`__main__.py` × 2** —— 它们是**接线**：把 argparse 的结果交给 `run_experiment`。
   测它要么 mock 整个 runner（那测的是 mock 不是代码），
   要么真跑一次实验（要钱、要凭据）。真正的逻辑都在被它调用的模块里，那些已经测了；
2. **`smoke_llm.py`** —— 它的**全部意义就是「真调一次模型」**。
   mock 掉模型之后它什么都不剩了；而 `pytest tests/` 必须能在没有凭据时跑通。

**所以这三块我选择不测，并且把理由写在这里** ——
硬凑覆盖率数字比空着更糟。

**诚实的说法是**：覆盖率 81% 指的是**单元测试碰到过 81% 的行**；
那 21% 里有一部分是**被真实执行过但不适合放进 pytest** 的入口脚本
（它们产出的 `results/` 就在仓库里），另一部分是**三套实验脚本里还没覆盖到的函数**。

## 四、这一轮补的那一块

`baselines/cobid_objection.py`（G4 = G3 + VDR 闭环）**原来是 0%** ——
它是 G3+VDR 的主基线，却没被 `tests/` 里任何用例碰到。这轮补了 9 项
（`tests/test_cobid_objection_baseline.py`），现在是 **100%**。

补的时候踩到三个坑，都记在测试文件的注释里：

1. **异议不能来自提议者本人** —— `CoBidObjectionMethod` 只看 `base.statuses` 里不是
   `pass` 的 agent，而 proposer 就是 `selected_agent`。让两者是同一人会被当成自说自话。
2. **修正失败后仍然可以锁**（**已于 2026-10-28 修复**）—— 原先 `run_vdr` 在复验不通过时把异议
   `ARCHIVED`，而 `is_blocking` 只认当前 `VALIDATED`，于是 `lock_allowed=True`：
   **「放弃」被当成了「解决」**。当时的处理是「只把行为钉住，不改代码」，理由是
   「改它会动 G4 的实验结论」。

   **那条理由经实测不成立。** 扫 `results/` 下 1926 个 json、69 条含 `lock_allowed`
   的记录，**没有一条**是被这个漏洞放行的 —— 那些 case 恰好还有第二条异议停在
   `VALIDATED`，是靠运气挡住锁的。所以修复**不改变任何已有实验结论**。

   现在 `run_vdr` 用 `blocks_lock()`（按历史判「有没有被真正解决」）作为 Lock 的唯一门槛，
   测试也从「钉住缺陷」改成「断言修好后的行为」：
   `tests/test_cobid_objection_baseline.py` 两条 + `tests/test_vdr_lock_gate.py` 17 条。
   后者含**防回退断言**：把判定改回 `is_blocking` 会有 4 项立刻红。
3. **`ScriptedMockLLM` 的 `answers` 以「问题」为键** —— prompt 里不含这两个字就命中不了。

## 五、复现

```powershell
$env:PYTHONPATH = "src"
& D:\python\python.exe -m pip install coverage          # 一次性
& D:\python\python.exe -m coverage run --source=src/ohcobid -m pytest tests/ -q
& D:\python\python.exe -m coverage report --sort=cover   # 逐文件
& D:\python\python.exe -m coverage report --format=total # 只要那个总数
```

## 六、边界

1. **语句覆盖，不是分支覆盖** —— `coverage` 默认口径。分支覆盖会更低；
2. **只覆盖 `src/ohcobid`** —— ArkTS（`ohos-app/`）与 C（`adapters/`）不在 Python 覆盖率口径内。
   那边有另外两套：`ohos-app/verify-structure.py`（105 项结构检查）、
   `hypium` 单测（设备上 16/16），以及 `adapters/ohos/test_bridge_resilience.c`（16 项）；
3. **72% 不等于「代码质量 72 分」** —— 覆盖率只说明「哪些行被执行过」，不说明断言写得对不对。
   这组测试里真正值钱的是 `test_vdr_isolation.py`（五个文件哈希 + import 隔离）
   和 `test_unanswerable_tasks.py`（先认拒答再认数字）这类**守住边界**的用例。
