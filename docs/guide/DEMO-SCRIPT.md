# 最终演示脚本（三分钟 + 三十秒两版）

> **配套**：答辩问答见 [`DEFENSE-QA.md`](../process/prep/DEFENSE-QA.md)；证据索引见
> [`COMPETITION-EVIDENCE-MATRIX.md`](../review/COMPETITION-EVIDENCE-MATRIX.md)。
>
> **红线**：不演示没跑通的东西。
> **DSoftBus 会话在兼容评估环境里通过，但现场不演示** —— 那需要两台 QEMU 节点，
> 现场跑不起来。**只在问答里说清边界**。

---

## 一、三十秒版（时间不够时只讲这个）

| # | 你做什么 | 屏幕上会看到 | 你说什么 |
| --- | --- | --- | --- |
| 1 | 打开应用，**开飞行模式** | 首屏「离线现场演示」卡片，状态「未连接」 | 「**没连主机、没连网**」 |
| 2 | 点「在设备上跑一次完整协商」 | 「端侧策略：贪心算出 155」 | 「**这份答案是设备自己算的，不是写死的**」 |
| 3 | 指第三行判定 | `#3 F4_verifiable 所选总价值 155 … 但 DP 重算最优是 175` | 「**设备算错了，设备自己抓出来**」 |
| 4 | 指决策 | **决策：lock_disputed**（红字） | 「**所以锁不上**」 |

**一句话收尾**：

> 「多台设备一起决定一件事时，最难的不是连得上，是**谁有权决定可以执行**。
> 有未解决的有效异议，就锁不上。」

---

## 二、三分钟版（完整四幕）

### 第 1 幕（0:00–0:40）：问题

**不演示任何东西，先讲 40 秒。**

> 「多个大模型 Agent 共享上下文讨论同一个问题时，会**迅速收敛到同一个答案**。
> 三个 Agent 说同一句话，不是「互相验证」，是**「一个人说三遍」**。
>
> 这是分布式系统里最古老的一个假设失效：**多数一致 ≠ 正确**。
> 只不过这一次，失效的原因是**参与者失去了多样性**，而不是有人作恶。
>
> **而它失效的代价是：错的被执行。**」

### 第 2 幕（0:40–1:40）：端侧自证 —— 设备自己算、自己判

**操作同三十秒版四步。** 每步说一句：

1. 「断网，没有主机。」
2. 「这份答案由设备上的贪心策略现算 —— **选 4 件、总值 155**。」
3. 「设备**自己的 DP** 重算最优是 175 —— 判它『装得下不等于最优』。」
4. 「决策 `lock_disputed` —— **锁不上**。」

**这一幕要停在一个画面上**：`#3` 那行判定。
> 「请注意：`#2` 是 ok —— **它不是「一律拒绝」，是真的在判**。」

### 第 3 幕（1:40–2:30）：异议治理 —— 为什么「锁不上」是硬的

**不给界面，讲异议的三条硬约束**（可切换到 `docs/evidence/VDR-GATE-AUDIT.md`）：

> 「异议有三条硬约束：
> 1. **主张必须带可重算的证据** —— 没有证据的反对不进入门控；
> 2. **『放弃』不等于『解决』** —— 修正失败后归档，**仍然挡住锁**；
> 3. **说不清的严重异议会暂缓** —— `SUSPENDED` 不能被归档绕过、不能被预算耗尽解除。
>
> **第 2 条挡住了一个具体漏洞**：原来「修正失败 → 归档 → 自动放行」，
> 现在「只要成立过且没真解决，就一直挡着」。」

### 第 4 幕（2:30–3:00）：可复用 —— 一行依赖

**安上 `com.ohcobid.consumer`（发布审批投票 app）并点一次。**

> 「这是**另一个包名、另一个业务**的应用 —— 发布审批投票，不是背包选品。
> 它的 `oh-package.json5` 里只加了一行：
> `"@ohcobid/framework": "file:../../ohos-app/ohcobid-framework"`。
>
> **这个工程没有一行协议实现，却走出了一模一样的 `lock_disputed`。**」

**收尾**：

> 「所以这个项目的定位是：**面向 OpenHarmony 的多 Agent 自主协商系统**。
> 我们做的是**执行前的门控** —— 不是让多个 Agent 更聪明，是**让错的决策没有资格被执行**。」

---

## 三、现场操作的准确命令（防翻车）

```bash
# 设备就绪
hdc list targets                       # 期望 127.0.0.1:15557

# 主应用
hdc install deliverables/OH-CoBid-Lite-terminal-signed.hap
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal

# 点「在设备上跑一次完整协商」（坐标按实际屏幕调）
hdc shell uitest uiInput click 636 1494
hdc shell snapshot_display -f /data/local/tmp/x.jpeg
hdc file recv /data/local/tmp/x.jpeg shot.jpeg

# 复用应用
hdc install deliverables/OH-CoBid-Lite-consumer-fixture-signed.hap
hdc shell aa start -a ConsumerAbility -b com.ohcobid.consumer
hdc shell uitest uiInput click 636 838
```

** 两个已知坑**：

1. 先装 release 再装 debug 会 `install provision type not same` —— **先 `uninstall`**；
2. 点按钮的坐标会随布局变 —— **先截一张图确认**，别盲点。

---

## 四、绝不演示的东西（附原因）

| 不演示 | 原因 |
| --- | --- |
| **DSoftBus 跨节点会话** | 兼容评估环境里成立，但**要两台 QEMU 节点**，现场起不来 |
| 真实模型调用 | 需要 API key；现场网络不可控 |
| 900 次主实验 | 时间不够，**改为指 `results/` 与主表** |
| TLA+ 模型检查 | 跑起来要几十秒，**改为指 `docs/architecture/FORMAL-VERIFICATION.md`** |

---

## 五、如果设备当场起不来（降级预案）

按顺序退：

1. **退到截图**：`docs/evidence/offline-dp-strategy.jpeg`（已拍、已提交）；
2. **退到 hilog 原文**：`docs/evidence/hlog-ocvdr-fixture.txt`（决策来自框架的直接证据）；
3. **退到命令**：让评委自己跑 `python tools/presubmit.py`（50 项，约 200 秒，零 API）。

**⇒ 每一个降级都指到一个已提交的产物，不是口头描述。**
