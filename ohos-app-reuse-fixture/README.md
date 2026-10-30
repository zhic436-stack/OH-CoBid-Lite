# 第三方应用：**一行依赖，另一个 app 走出 lock_disputed**

> 外部评审：「你们在仓库里自带一个 fixture，当然能跑。真正的复用是第三方在你的代码上改一行就能用。」

本文是**实拍证据**，不是设计说明。

## 它是什么

一个**包名完全不同**的独立应用：`com.ohcobid.consumer`（主 App 是 `com.ohcobid.lite.terminal`）。

**业务也完全不同**：主 App 做「背包选品」，这个做「**发布审批投票**」——
三名评审投票决定要不要上线当前变更单。

## 唯一的接入方式

```json5
// oh-package.json5 —— 就这一行
"dependencies": {
  "@ohcobid/framework": "file:../../ohos-app/ohcobid-framework"
}
```

外加 `build-profile.json5` 里一条跨工程模块引用（与「npm 装一个包」是同一种关系）：

```json5
{ "name": "ohcobid_framework", "srcPath": "../ohos-app/ohcobid-framework" }
```

**这个工程里没有一行协议实现、没有一处复制粘贴。**
`consumer/src/main/ets/pages/Index.ets` 里全是业务 UI + 调用。

## 实拍（模拟器 OpenHarmony-7.0.0.105）

装机原文：

```
$ hdc install deliverables/OH-CoBid-Lite-consumer-fixture-signed.hap
[Info]App install path:..., queuesize:0, msg:install bundle successfully.
$ hdc shell aa start -a ConsumerAbility -b com.ohcobid.consumer
start ability successfully.
```

点「开始投票并判定」后，界面原文：

```
发布审批 · 投票
第三方应用 · 只依赖 @ohcobid/framework 一行

本次发布对应变更单：CR-2026-1042

评审 1：CR-2026-9999 ← 变更单不存在
评审 2：CR-2026-1042
评审 3：CR-2026-1042

决策：lock_disputed

主持评审：agent_A（竞价 1.000）
端侧判定：是（规则在本机跑）
  票 #1：F4_verifiable —— 文本不相等：期望 "CR-2026-1042"，实际 "CR-2026-9999"
  票 #2：有效
  票 #3：有效
异议数：2
  证书：rule=string_exact@v1 verdict=F4_verifiable
**不能上线** —— 有一张票引用不存在的变更单，配不上「已评审」
```

截图：[`../docs/evidence/reuse-fixture-lock-disputed.jpeg`](../docs/evidence/reuse-fixture-lock-disputed.jpeg)

## ⚠️ 一个必须说清的语义边界

**本框架的异议只在「赢家的答案无效」时触发**（`Negotiation.ets:222`）。
所以这个演示把**坏票放在主持评审（赢家）身上** —— 这在真实业务里也说得通：
主持评审引错变更单，这份审批就不该成立。

但如果你的业务需要「**任何一票无效即阻断**」，那是**另一种聚合规则**，本框架不提供。

**⇒ 我们有意识地留下这个边界，而不是假装它是通用的。**
