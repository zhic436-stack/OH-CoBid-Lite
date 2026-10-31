# 0-2 · Context Pack 版本语义 ， 落地报告

> 原名：`0-2-版本语义落地.md`（2026-11-01 改名为 ASCII，内容未变）

**状态**：已交付。**0-2 验收 17 项全 PASS；全量离线回归 174 passed**（0-2 前 157）。
按发令：跑完就停，**没有顺手开始 Context Manager**。

## 一、改了什么

| 文件 | 改动 |
|---|---|
| **新增** `context_pack.py` | 薄版本协议层：`PackIdentity` / `resolve()` / memo scheme 映射 / availability check / 两个 fingerprint 的分工接口 |
| `run_store.py` | `workflow_fingerprint(..., context_pack=None)`；`call_key(..., context_pack=None, semantics_fingerprint=None)`；`RunStore(context_pack=...)`；manifest / step / call 落盘各加 pack 字段；`_guard_pack()` |
| `vdc_resumable.py` | `MODULES` 追加 `context_pack.py`；`_peek_pack()`；指纹用 **run 自己的 pack** 算；传给 `call_key` |
| `review_gate.py` | P1-D 的 `call_key` 传 `self.journal.context_pack`（同源） |
| **新增** `test_context_pack.py` | 17 项验收 |
| `test_run_store.py` | **只改一行**：本地模块白名单加 `context_pack`（否则被 c8 误判成第三方依赖） |

## 二、四条裁定如何落地

| 裁定 | 落地 |
|---|---|
| **Q1** memo key **不含** `workflow_fingerprint` | `call_key` 里没有它；改用 `prompt_semantics_fingerprint`（pack + role prompt 版本 + 协议版本 + model + family，**不含整仓 hash**） |
| **Q2** pack 门比代码指纹门**更硬** | `RunStore.open()` 先 `_guard_fingerprint()`（可被 `allow_fingerprint_change` 放行），再 `_guard_pack()`（**永不被放行**，找不到实现直接抛） |
| **Q3** key 方案由 **pack** 决定 | `legacy@1 ⇒ memo_scheme 1`（新 run 也一样）；scheme 2 仅在 pack ≠ legacy 时启用；调用台账里记录 `memo_scheme` |
| **Q4** `context_pack.py` 进 `MODULES` | 已加入（有专门测试判据 1c），改 pack 实现会让指纹失效 |
| **补充** missing ≠ current default | `normalize_decl({})` ⇒ `legacy@1` + `inferred=True`；**只读解释、不回写**；有测试在"注册了更新的 pack"之后仍然断言老记录解释为 legacy |

## 三、旧 run 的实测行为（不是预测，是跑出来的）

对真实 run `real-runs/20260924-004529-6b4dee03`：

    manifest 有无 context_pack 字段: False
    解释为: legacy-full-history@1   inferred= True
    memo_scheme = 1
    run 记录指纹 : fb086af383438002
    当前代码指纹 : 433afd9b25109209
    RESULT: 被指纹门拒绝 -> 工作流指纹不一致，拒绝静默 resume
    显式放行后 pack = legacy-full-history@1  calls = 6  steps = 5

即：**这个旧 run 现在不能静默 resume（预期行为，已登记）**；显式放行后它仍然按 **legacy@1 / scheme 1** 解释，
6 条调用台账与 5 个 checkpoint 全部可读。**这正好证明了"版本兼容读取"与"指纹门拒绝"是两件事。**

## 四、回归中修掉的两个真缺陷

1. **`wf_fingerprint()` 的零参语义**：改完之后零参调用算的是"**没有 pack**"的指纹，而 run 里存的是
   "**legacy pack**"的指纹 ⇒ 两边永远对不上，**9 个 P0 测试直接失败**（c2/c3/c4 各崩溃点、c5、c6、c10）。
   这恰好是不变式"指纹必须用 run 自己的 pack 算"的现场证明。修法：零参按 **legacy** 处理，
   今天所有 run 都是 legacy，零参调用必须等于"当前代码的指纹"。
2. **c8 的本地模块白名单**：新增 `context_pack.py` 后，`run_store.py` 的 `import context_pack` 被
   `test_c8_zero_third_party_dependencies` 判成第三方依赖。修法是把它加进 `local@@ 集合（同类先例：gateway / registry / …）。

## 五、验收判据对照

| # | 判据 | 结果 |
|---|---|---|
| 1 | pack 进入 `workflow_fingerprint`；不传 pack 时与 0-2 之前**逐字节一致** | PASS（与手写 legacy 公式对比） |
| 1c | `context_pack.py` 在 `MODULES` 里 | PASS |
| 2 / 6 | **三条黄金向量一字不改**（不传 pack 与显式 legacy pack 两条路都验） | PASS |
| 3 | 老 run 固定用自己记录的 pack（缺字段 ⇒ historical legacy） | PASS |
| 4 | 找不到实现 ⇒ `PACK_VERSION_UNAVAILABLE`；**不被 `allow_fingerprint_change` 放行** | PASS（two tests） |
| 4c | 声明形状不对 ⇒ `PACK_DECLARATION_CORRUPT` | PASS |
| 5 | 同 messages、不同 pack **绝不命中**（scheme 1 vs scheme 2） | PASS |
| 7 | 0-2 **没有**任何消息变换 API（不许偷偷变成 Context Manager） | PASS |
| 8 | 缺字段=historical legacy；**即使注册了更新的 pack 也如此** | PASS |
| 9 | 读取层**不回写**旧 checkpoint（测试比对文件字节） | PASS |
| 10 | 旧 run 默认被指纹门拒绝（预期行为）+ 显式放行后仍用老 pack | PASS |

## 六、明确没做

- 没有实现 Context Manager：`context_pack.py` **没有任何消息变换 API**（有测试钉住）。
- 没有定义 scheme 2 的 pack 内容 ， 七层怎么分、每层怎么 canonicalize，**留给 1-1**。
- 没有自动 migration；没有回写旧 checkpoint 的路径。
- 没有改任何 prompt 内容（legacy = 恒等）。

## 七、0-2 之后我们真正拿到了什么

> **可以大胆优化未来的 token，而不用担心把过去已经付过的钱、和已经验证过的运行历史一起弄废。**

具体地：

- 换 prompt 布局 ⇒ 只影响新 run（pack 进指纹），**旧 ledger 不会被误命中**；
- 改日志 / 注释 / 持久化实现 ⇒ 只影响 resume 门，**不会打穿模型 memo**；
- 未来默认 pack 升级到 `layered-context@2` ⇒ 老 run 仍被解释为 `legacy@1`，**不会被偷偷套上新语义**；
- 万一有人删掉 legacy 实现 ⇒ 系统**拒绝恢复**，而不是静默套用新版。
