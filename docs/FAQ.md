# 常见问题

**Q：为什么叫 Lite？**
先做能跑通、能复现的最小跑通。协商协议与异议生命周期是完整的，实验规模（30 任务 × 5 种子 × 6 方法）是拍定过的。

**Q：能装在华为鸿蒙或 OpenHarmony 真机上跑吗？**

**能装，但跑的是 HarmonyOS 设备，不是 OpenHarmony 真机——这一点必须分清。**

已经做到的：原生 ArkTS 应用（ArkUI + `@ohos.net.http`，无 WebView）在 **HarmonyOS 7.0.0（API 26）模拟器**上
**真编 → 真装 → 前台运行**，`hdc install` 返回 `install bundle successfully`，`aa dump` 显示 `state #FOREGROUND`，
截图见 `docs/assets/emulator-ohcobid.jpg`。

没做到的：**没有在 OpenHarmony 真机（开发板或原生鸿蒙设备）上部署过**。
原因是环境里只有 HarmonyOS 商用镜像，没有可用的 OpenHarmony 真机；QEMU + openEuler Embedded
只用于验证软总线兼容栈（L3/L4），不能算真机证据。

我们不做的事：**不把模拟器说成真机**，也不把 QEMU 兼容栈说成设备验证。

**Q：为什么不再多跑几轮实验？**
结论按任务聚合、配对 bootstrap + Bonferroni 校正；当前配置是单模型 + temperature = 0。当前测评集在单模型下已到天花板（单 Agent 93.3% → G2/G3 1.000），方法差异没有空间显现；要看出差异，需要更难的任务集与多模型家族，而不是重复跑同一批题。

**Q：token 省了多少？**
成功率同为 1.000 时，G3 平均 tokens 170.0，G2 Debate 是 1413.4，约 1/8。**不给百分比**，只给这张表和它的来源。

**Q：缓存命中率呢？**
写 `unknown`。供应商在现有 15 次调用里没返回过 `cached_tokens`，我们按规矩不填 0，也不编一个好看的数字。

**Q：`engine/` 和根目录是什么关系？**
根目录是 OpenHarmony 这条线（兼容栈实验与适配层）；`engine/` 是协商内核的完整实现与运行证据。两者是同一个作品的两条线。
