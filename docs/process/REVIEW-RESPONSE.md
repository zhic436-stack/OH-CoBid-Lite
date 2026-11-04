# 逐条回应评审意见（四点）

> ### 关于「未被发现的错误率」的一条口径（必读）
>
> 本项目的 checker 与评分器调用**同一个** `run_validator`、同一份 `task.expected`。
> 所以「评分器判错 ⇒ checker 必然反对」是**结构保证** —— **「0 漏检」是恒等式，不构成检测能力证据**。
> 它说明的是「**错误不会静默通过**」，不是「检出了多少」。
> 真正的检测能力只有 A3 实验能给出（人为削弱校验器，`gap = 0.667`）。
>
> 另外这一列的分母是**全部运行**；换成「错误中未检出」这个与字段名相符的定义，
> 单 Agent 是 **1.0000**（错误一个都没检出）、全机制是 **0.0000**。
> 两个口径见 `docs/results/ATTRIBUTION.md` 与 `docs/results/UNDETECTED-ERROR-TWO-DENOMINATORS.md`。

评审意见来自一次外部严格评审，按致命度排序。本页逐条给出：**我们做了什么 / 证据在哪 / 还剩什么**。

---

## 第 1 点 · 「首页叙事和实测数据脱节」

**评审原意**：README 开篇的强主张与仓库里能查到的东西对不上，答辩现场会被当场戳穿。

**我们的动作**
1. **开篇重写**为事实版：只讲"单次模型调用 + 程序侧质量门"，并给出 `mean_llm_calls = 1` 的出处；
2. **数字出处表** [`NUMBER-PROVENANCE.md`](../evidence/NUMBER-PROVENANCE.md)：每个对外数字声明来源文件；
   并说明仓库内**两套数据角色不同**（180 次＝Phase 2A 单 seed 管线复现轮，其预登记原文写着"不是重新发表统计结论"；900 次＝主实验）；
3. **断言–证据矩阵** [`CLAIM-EVIDENCE-MATRIX.md`](../evidence/CLAIM-EVIDENCE-MATRIX.md)：每条公开主张 → 证据 → **不证明什么**；
4. **成本归因实测**：`G3_full` 与 `G0` 的**输入 tokens 完全相同（102.3）**，+8.2 tokens 全在输出侧 ⇒ 成本优势**不靠改写输入提示**。
   （`results/ablation-2x2-seed0-analysis/objections-and-token-attribution.md`）

**证据位置**：上面三个文件 + `results/ablation-2x2-seed0-analysis/`

**剩余**：900 次主实验的 per-task 产物不在本仓库（已在出处表注明，引用时须同时说明）。

---

## 第 2 点 · 「2×2 消融缺一格；机制贡献未量化」

**评审原意**：`exploration × cross_check` 的四格没跑全，且"机制有效"没有量化。

**我们的动作**
1. **四格全跑完**（真实模型，15 题 × seed 0，150 个 per-task 文件入库）：
   `results/ablation-2x2-seed0-expon/`、`results/ablation-2x2-seed0-expoff/`；
2. **机制归因**（`results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md`）：

   | 臂 | 成功率 | 未被发现的错误率 | 平均调用 | 平均 tokens |
   |---|---|---|---|---|
   | `G0_single` | 0.8667 | **0.1333** | 1 | 109.0 |
   | `G3_full` | 0.8667 | **0.0000** | 1 | 117.2 |
   | `G3_no_cross_check` | 0.8667 | **0.1333** | 1 | 109.1 |
   | `G1_independent` | 0.8667 | 0.1333 | 3 | 531.7 |

3. **异议条数（不是比例）**：`G3_full` **4 条异议 / 检出 2 个错误**；`G0`、`G1`、关交叉检查的 `G3` 均 **0 条 0 检出**；
4. **代价与对比**：相对 `G0` 为 +8.2 tokens（全在输出侧）；相对 `G1` 为 1 次对 3 次调用、117.2 对 531.7 tokens（约 1/4.5），而未发现错误 0 对 0.1333。

**剩余（如实）**：单 seed、15 题、`--no-debate` ⇒ **方向性证据，非显著性检验**；`exploration` 与历史校准在本子集**无差异**。

---

## 第 3 点 · 「任务集在单模型下已到天花板，看不出方法差异」

**评审原意**：900 次里成功率大多 1.000，说明任务太容易，方法差异被淹没。

**我们的动作**
1. **如实改写** README 与 FAQ：不再用成功率差异暗示方法优劣；
2. **把主张移到"未被发现的错误率"**上，这是本项目的核心卖点：同样的成功率下，`G0` 有 2/15 的错误**没被发现**，`G3_full` 为 **0/15**；
3. 在 `DEVICE-DEMO-SCRIPT.md` 的追问应答表里准备了标准答法；
4. 消融判据**预登记**在主判据＝未被发现的错误率（`docs/results/DATA-COVERAGE-AUDIT.md` 第 3 节）。

**剩余（如实）**：要证明"更难题集上仍有优势"，需要更大/更难的任务子集 + 多模型家族 ， 属**未完成**，不声称。

---

**评审原意**：鸿蒙方向只有口号，没有工程。

**我们的动作**（全部可复跑）
1. **完整原生工程** `ohos-app/`（Stage 模型：工程级/应用级/模块级配置 + `AppScope` + Ability + 页面 + 资源 + `ohosTest`）；
2. **三项可复跑检查**：结构 **87/87**（`verify-structure.py`，含 ArkTS 静态检查）· 契约 **15/15**（`contract-test.py`）· 逻辑真执行 **10/10**（`node logic-test.mjs`，对随包真实快照）；
3. **原生能力**（ArkUI + `@ohos.net.http`，校验器断言不含 `Web(`）：连接主机 · 刷新 · **访问留证** · **离线演示**（首屏大数字 + 真实对比条 127.0/536.3/1410.1 + 任务清单）· **发起协商**（受控端点：默认 403、需 `confirm=yes`、零注入面、写服务端审计 `logs/run-once-audit.jsonl`）；
4. **一键脚本**：`demo-tablet.ps1`（取 IP + 放行防火墙 + 起控制台）· `build-install-all.ps1`（构建 → 找 HAP → sha256 → `hdc install` → `aa start`，支持 `-Wireless`）· `install-hap.ps1` · `preflight-hos.ps1`（一页环境自检）；
5. **手工编译链推进到 2/4**（不依赖 DevEco）：`restool` 产出 **`resources.index`**；`es2abc` 产出 **`contract.abc` / `EntryAbility.abc`**（见 `ohos-app/MANUAL-BUILD-CHAIN.md`、`MANUAL-BUILD-PATH-ROLLUP.md`）；
6. **边界写死**（`HARMONYOS-EVIDENCE.md`）：HarmonyOS 终端是**用户侧交互入口**；核心协商与通信验证跑在 QEMU + openEuler Embedded 的 DSoftBus 兼容栈上；**未在 OpenHarmony 真机部署**；L4 决策为 mock；访问记录不作为 Agent 在设备上运行的证据。

鸿蒙端已真编、真装、前台运行（OpenHarmony 7.0.0.105 / API 26 模拟器，`hdc install` 与 `aa dump` 均有记录，见 docs/evidence/ADAPTATION-EVIDENCE.md）；**未在 OpenHarmony 真机上验证**。
阻塞条件有两路独立证据：
- **HDB 驱动**只随 DevEco 分发（本机驱动库只有扩展驱动 `hdbusext.inf`，实测被绑到 Intel PCI 设备 `PCI\VEN_8086&DEV_7F50`；OpenHarmony 官方 `developtools_hdc` 仓库无 Windows 驱动目录，gitee API 实测 `[]`）；
- **`hvigor`/`ohpm`/签名材料**同样只随 DevEco（npmjs/npmmirror/华为云 npm 镜像全 **404**，`repo.harmonyos.com`/`ohpm` **401**，`developer.huawei.com` **403**）。

⇒ 解锁只需**一次 DevEco Studio 安装**；装好后 `build-install-all.ps1` 一条命令即可出包、装机、拉起。

---

## 一句话总结

| 评审点 | 状态 |
| --- | --- |
| 1 叙事 vs 实测 | 已跑通 |
| 2 缺格 / 机制量化 | 已跑通（真实模型四格 + 异议条数 + token 归因） |
| 3 任务集天花板 | 已如实改写并转移主张（未发现的错误率） |
| 4 鸿蒙侧 |  工程与证据齐备，**差一次 DevEco 安装**才能真机运行 |
