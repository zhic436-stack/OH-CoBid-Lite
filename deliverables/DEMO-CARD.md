# 30 秒现场演示卡

> 打印成 A5 或直接手机看。**答辩现场照着做，30 秒。**

## 一句话（先说这句）

> **「多台设备一起决定一件事时，有问题的那一票不能被『多数一致』盖过去 ——
> 有未解决的有效异议，结论就锁不上。」**

---

## 现场四步（每步一句话）

| # | 你做什么 | 屏幕上会看到 | 你说什么 |
| --- | --- | --- | --- |
| **1** | 打开应用，断网（飞行模式） | 首屏有「离线现场演示」卡片，状态「未连接」 | 「**没连主机、没连网**」 |
| **2** | 点「在设备上跑一次完整协商」 | 出现「端侧策略：贪心算出 155」 | 「**这份答案是设备自己算的，不是写死的**」 |
| **3** | 指第三行判定 | `#3 F4_verifiable 所选总价值 155 … 但 DP 重算最优是 175` | 「**设备算错了，设备自己抓出来**」 |
| **4** | 指决策 | **决策：lock_disputed**（红字） | 「**所以锁不上**」 |

---

## 如果评委问「这会不会是硬编码」（**最可能被问的一句**）

**不要辩解，直接演示：**

1. 说：「你看到的三份答案里，**第三份是设备现算的**」；
2. 指界面上那行黄字：`端侧策略：agent_C 的答案是设备现算的：贪心（按单位价值降序）…总价值 155`；
3. 说：「如果我们想让它『对』，把贪心换成 DP 就行 —— **但我们故意留了一个会算错的策略**，
   因为要证明的是『设备能自己判错』，不是『设备总能答对』。」

---

## 如果评委问「怎么证明不是你们自己写的」（**第二可能**）

**给两条命令，让他自己敲：**

```bash
# ① 决策来自框架（不是应用自己写的）
hdc shell "hilog -x | grep OCVDR"
# 期望：I A0c0b1/OCVDR: negotiate task=... decision=lock_disputed ...

# ② 另一个包名的 app 也能用（一行依赖）
hdc install OH-CoBid-Lite-consumer-fixture-signed.hap
hdc shell aa start -a ConsumerAbility -b com.ohcobid.consumer
# 这是「发布审批投票」app —— 业务完全不同，同一套门控
```

---

## 如果评委问「这和鸿蒙有什么关系」（**必问**）

**三层，不要合成一句：**

1. **用了**：`distributedDeviceManager` 取 deviceId、`cryptoFramework` 端侧签名、`hilog` 统一 DFX；
2. **部分通了**：QEMU 里 softbus 服务能起，publish/subscribe 返回成功；
3. **没打通的是「两端发现」** —— 四种网络模式都试过，根因是 QEMU 二层不转发组播。
   **跨设备我们走 TCP 桥（`diff_count = 0`），这是两条不同的东西，我们分开说。**

---

## 评委想自己装（**最硬的证据**）

```bash
hdc install deliverables/OH-CoBid-Lite-terminal-signed.hap
hdc shell aa start -a EntryAbility -b com.ohcobid.lite.terminal
```

- 环境：OpenHarmony 7.0.0.105 / API 26 / x86_64；
- **已实测** `install bundle successfully` + `start ability successfully`；
- release 包被拒时：**先 `hdc uninstall` 再装 debug 版**（provision 类型不能原地切换）。

---

## 演示禁忌

| 别说 | 为什么 |
| --- | --- |
| 「我们用了 17 个 kit」 | 那是清单，不是论证 |
| 「DSoftBus 已打通」 | **没有**。说「发现未成立，根因在环境」 |
| 「900 次实验证明」 | 评委没时间核；说「错答进入执行 0/20，Debate 约 10/20」 |
| 任何没截到图的数字 | 每个数字都要能指到一份产物 |
