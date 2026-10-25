# F5 Unreachable：把「对端不可达」与「对端执行失败」分开（2026-10-25）

## 一、起因：同一个 bug 在两处

**第 65 轮**在 ArkTS 侧发现：
```
对端 force-stop → probePeerAsync 收不到帧 → 返回空串
Number('') === 0  → 看起来像合法的 peerBid = 0
→ 本机赢 → 对端没异议（它不存在）→ 判 lock    ← 假共识
```

**修完后我回头审 Python 侧，发现同一个模式以「合理的设计」面貌存在**：

```python
SEVERITY_BY_KIND = {
    F2_EMPTY: 1.0,      # 空回答 → 阻断
    F1_SCHEMA: 0.9,
    F4_VERIFIABLE: 0.8,
    F3_EXECUTION: 0.3,  # ← "timeout、设备不可用、通信失败、程序异常"
}
BLOCKING_THRESHOLD = 0.6
⇒ 0.3 < 0.6 ⇒ 不阻断 ⇒ Lock 照样通过
```

**注释写着**：「执行类问题（F3）不是"答案错"，所以严重度低，不足以阻断 Lock。」

**问题在于 F3 的定义里混了两件事**：

| 真实情况 | 我们知道对端的意见吗 | 0.3 不阻断是否合理 |
|---|---|---|
| LLM 报错 / validator 崩 | ✅ 知道（它没答案）| ✅ 合理 |
| **通信失败 / 超时 / 对端不可达** | ❌ **不知道** | ❌ **不合理** |

## 二、修法：新增 F5，定义在**新文件**里

**关键约束**：`cross_check.py` 是 **G3 基线的受保护文件** ——
`tests/test_vdr_isolation.py` 的 L1 用 sha256 钉住它，答辩时的原话是：

> 「你的提升，是因为算法本身，还是因为你偷偷改了 baseline？」

它的说明里写着：**「如果只是想加 VDR 相关逻辑，请写在新文件里，不要动旧文件。」**

**所以 F5 不进 `FatalErrorKind`（在 cross_check.py 里），而是新建：**

`src/ohcobid/protocol/unreachable.py`
```python
F5_UNREACHABLE = "F5_unreachable"
UNREACHABLE_MARKERS = ("transporttimeout", "transportclosed", "transporterror",
                       "timeout", "unreachable", "connection refused", ...)
def is_unreachable_error(error: str | None) -> bool: ...
```

`src/ohcobid/protocol/vdr.py`
```python
SEVERITY_BY_KIND = {
    ...,
    FatalErrorKind.F3_EXECUTION: 0.3,      # 对端在、执行失败
    F5_UNREACHABLE: 1.0,                   # 对端不可达
}
```

`src/ohcobid/evaluation/metrics.py`
```python
def judge(task, answer_text, *, execution_error=None, unreachable=False):
    if execution_error is not None:
        kind = F5_UNREACHABLE if unreachable else FatalErrorKind.F3_EXECUTION
        ...
```

`src/ohcobid/experiments/runner.py`
```python
outcome = judge(task, result.answer_text,
                execution_error=result.error,
                unreachable=is_unreachable_error(result.error))
```

**`unreachable` 显式传入而不是在 `judge` 内部再判一次，是为了让调用方必须想过这个问题。**

## 三、这个改动为什么不会动到已发表的数字

**先查了事实**：所有实验结果里 `F3_execution` 的出现次数

```
results/real_5seeds_main.json:    F3_execution=0
results/real_5seeds_explore.json: F3_execution=0
results/h20-g2-all/e2e.json:      F3_execution=0
results/traps-s1/e2e.json:        F3_execution=0
results/gsm8k-s1/e2e.json:        F3_execution=0
```

**F3 在离线实验里从未触发** ⇒ 改它的分类不可能影响任何已跑出来的数字。
（新增的 F5 在同样的实验里也是 0 次。）

## 四、护栏没被绕过

```
pytest tests/ -q
477 passed in 164.35s

pytest tests/test_vdr_isolation.py -v
11 passed
```

**`cross_check.py` 已用 `git checkout` 回退到原字节**，L1 的 sha256 校验通过。
**新逻辑全部在新文件里。**

## 五、测试钉住了什么

`tests/test_unreachable.py`（14 个用例）：

| 断言 | 意图 |
|---|---|
| `severity_of(F3) == 0.3 < BLOCKING_THRESHOLD` | F3 不该阻断 |
| `severity_of(F5) >= BLOCKING_THRESHOLD` | **F5 必须阻断** |
| `severity_of(F5) == severity_of(F2)` | F5 与「空回答」同级 |
| `is_unreachable_error("TransportTimeout: ...")` → True | 传输失败识别 |
| `is_unreachable_error("LLM 返回 500")` → False | **LLM 报错不算不可达** |

## 六、这条修正的实际意义

**原来的设计有一个可被攻击的点**：如果某次运行的某个节点超时，
系统会判 `lock`（一致同意），而真实情况是「我们没问到那个节点」。

**这在论文/答辩语境下是致命的** —— 因为整个项目的核心主张是
「不要求共识，只要求关键有效反对被验证并闭环解决」。
**如果「没问到」可以冒充「没有反对」，这个主张就不成立。**

现在：**「没问到」→ F5 → 无条件阻断 → 不会被误认为「没有反对」。**

## 七、证据

| 文件 | 内容 |
|---|---|
| `src/ohcobid/protocol/unreachable.py` | F5 定义 + 分类器（新文件）|
| `tests/test_unreachable.py` | 14 个用例 |
| `docs/DISCONNECT-RECONNECT-VERIFIED.md` | ArkTS 侧同一个 bug 的实测与修复 |

---

## 八、补记（18:35）：堵上接线缺口 —— 现在它真的挡得住

**第一版只加了严重度 1.0，但那个 1.0 用不上。**

`run_vdr` 内部的循环是：

```python
for checker in checkers:
    outcome = evaluate_answer(answer, validator)   # ← 只跑 validator
    result = cross_check(checker, proposer, outcome)
```

**`evaluate_answer` 不接收执行错误** ⇒ 「对端联系不上」这件事
**根本进不了这个循环** ⇒ F5 的严重度永远用不上。

### 补了两处

**① `run_vdr(..., execution_error=None)`** —— 循环前注入一条 F5 异议：

```python
if execution_error is not None and is_unreachable_error(execution_error):
    f5 = Objection(
        category=F5_UNREACHABLE,
        severity=severity_of(F5_UNREACHABLE),   # 1.0
        verification_method="rule:unreachable",
        ...
    )
    f5.transition(VERIFYING); f5.transition(VALIDATED)
    objections[f5_oid] = f5
```

**② `is_blocking` 对 F5 绕开加权**：

```python
if objection.category == F5_UNREACHABLE:
    return True          # 基础设施故障不因 domain_match < 1 而减轻
return effective_weight(...) >= threshold
```

**为什么必须绕开**：`effective_weight = severity × reliability × domain_match`。
如果调用方传 `domain_match=0.1`，`1.0 × 1.0 × 0.1 = 0.1 < 0.6` ⇒ **F5 照样不阻断** ✗
但「对端联系不上」跟「对方懂不懂这个领域」毫无关系，**加权在这里是语义错误**。

### 验证（`tests/test_unreachable.py` 新增 4 个端到端用例）

| 用例 | 断言 |
|---|---|
| 正常运行 | 没有阻断性异议 |
| 超时（TransportTimeout） | 产生 F5 异议，且 `is_blocking` 为 True |
| **`domain_match=0.1` + 不可达** | **仍为 True**（绕开加权生效）|
| LLM 500 错误 | **不**产生 F5 异议 |

```
pytest tests/test_unreachable.py -q  →  18 passed
pytest tests/ -q                     →  全部通过
preflight --strict                   →  新增 0，通过
```

### 这一层修正的实际意义

**原来 VDR 声称「阻断 Lock」的唯一门槛是 `is_blocking`**，
但它依赖的 `severity` 来自 `severity_of(kind)`，而 kind 只能从 validator 的执行路径来。
**「对端不可达」不在那条路径上** —— 所以即使把严重度调成 1.0，也不会有任何异议产生。

**现在它是真的接上了**：`execution_error` 进 `run_vdr` → F5 异议 → 无条件阻断。
