# 变更日志

只记**对外可见**的变化：口径、数字、实质内容。

## 2026-11-03 修订

| 日期 | 内容 |
| --- | --- |
| 2026-11-03 | **作品简介：删掉三处内嵌的「更正」块**。这三个更正本身是真实的，但读者只需要知道现在的数字，不需要知道初版写过什么。归档如下：① 曾把 ②（异构 vs 同构，p = 0.2188）的 p 值借给 ①（G1 vs G3）；② 曾只报合成对抗集（32 条手工样本）的「检出 100%」，而校验器在真实数据上把 43 条正确答案全判错（特异度 0），判据修好后改用两个真实数据集；③ 规模数曾写 620 / 101,634（少算 5,838 行），已改为实测值。 |
| 2026-11-03 | **HAP-INSTALL：删掉三处「本节原来写着…「那句话过期了」」**。现在包内就是签好名、修好刷新 bug 的版本，判据在文档里。 |
| 2026-11-03 | **规模口径更正**：`实现规模` 从 696 文件 / 119,930 行改为 **448 文件 / 97,277 行**。原统计把 `engine/` 下 345 个开发脚本与日志、44 个演示工作区快照算进了「手写源码」；删除这些文件后按 `tools/count_code.py` 重算。 |
| 2026-11-03 | **仓库清理**：删 631 个文件 —— `engine/_fire_r*.py`（153）、`_r*.log`（124）、`_patch_*.py`（39）、`_probe_*`（16）、`_tmp*`（2）、`demo-ws/` 与 `sandbox/`（44）、5 套历史提交包（242）。`tools/check_links.py` 随之删掉 `manifest_check()`（包已不存在，该检查会静默空转）。 |

## 2026-10-31 修订

> 这一批里有一条是**口径的更正**（DSoftBus），影响所有对外材料的边界表述。

| 日期 | 内容 |
| --- | --- |
| 2026-10-31 | **口径更正（重要）**：DSoftBus 跨节点会话**已打通** —— `adapters/ohos/evidence/qemu-runs/run-20260916-092052/l3-report.json` 全部 `ok: true`（hichain 配对、会话两端建立、双向收发 payload 完整）。此前 README / 一页纸 / `WHY-HARMONY` / 证据总表全写「未打通」，**属低报**。原因：只看了 2026-10-30 那次 `found=0`（换网络模式后对端不可达），没回看 09-16 已成功。**边界仍是**：兼容评估环境，非 OpenHarmony 硬件；原生 App 之间的端到端协商（那个交叉点）仍未做。`WHY-HARMONY` 统计由「4 1 2」改为「6 2 0」 |
| 2026-10-31 | **跨实现一致性下沉到行为语义**：新增 `tests/test_vdr_behavior_conformance.py`（5 组生命周期 × 3 套实现 = 15 条）。**首次运行红 8 条** —— ArkTS 与 C 的 `is_genuinely_resolved` / `blocks_lock` 看当前状态而非历史，导致**归档后绕过锁定**、「放弃」被当成「解决」。已修，三套统一判定顺序 |
| 2026-10-31 | 新增 `SUSPENDED` 状态（不可验证异议的第三档）：高严重度不可验证 ⇒ 暂缓锁定；**不能归档绕过、不能被预算耗尽解除**；出口只有 `VERIFYING`。Python / ArkTS / C 三套同步 |
| 2026-10-31 | 并发：`Objection.transition()` 的「读-查-写」原来不是原子的 —— 3,000 轮出现 **146 次静默损坏（4.9%）**；加锁后 10,000 轮 **0**。变异测试（去掉锁）复现 **298/10000**（该数随机器调度浮动，本机复跑 493–525；见 `tools/race_mutation_check.py`） |
| 2026-10-31 | 新增框架资源基准（2/4/8 Agent，Mock 零 API）：单核当量 92–97%、RSS 恒定 31.5 MB、8 Agent P50 0.92 ms；实测 CPU 时间 187/875/2062 ms（远超 Windows 计时器分辨率 15.6 ms） |
| 2026-10-31 | 新增 `docs/review/COMPETITION-EVIDENCE-MATRIX.md`（七维证据总表）、`INNOVATION-COMPARISON.md`（机制差异 + 「这个机制没有带来什么」）、`FINAL-JUDGE-REVIEW.md`、`DEMO-SCRIPT.md`、`DEFENSE-QA.md`、`FINAL-CLAIMS-CHECK.md`、`CROSS-LANGUAGE-BEHAVIOR.md`、`SUSPENDED-OBJECTION.md`、`RESOURCE-BENCHMARK-2026-10-30.md` |
| 2026-10-31 | **数字口径**：宿主测试 **272**（76+89+107 三个二进制）；pytest 测试项 **889**；自动化闸门 **48**（47 项检查 + 1 次全量测试）。**三者统计对象不同，不可相加**。全局审计修掉 6 处过时/错误数字（含一处把 272 写成 172） |
| 2026-10-31 | 闸门：数字一致性检查扩了宿主测试的三种句式（原只认「N 项宿主测试」，漏掉「N 项测试同批过 ASan」「消毒器 N 项」）；`docs/` 篇数进真值检查（索引曾两次过期）；新增 `check_no_expected_read.py` 取代会误导评委的 `grep expected` 自查 |
| 2026-10-31 | 材料一致性：一页纸按 README 重写（定位优先，成本数字移出首屏）；`docs/review/TEN-FILE-TOUR.md` 修 5 处过时；`docs/README.md` 索引 120 → 149 并对十几份演示文档做「读哪一份」归一 |
| 2026-10-31 | 真机结论：现有设备为**华为 MatePad 11（`DBY-W09`，HarmonyOS 4.2 / API 11）**，装不了 API 26 的包、也没有 `abilityConnectionManager`（需 API 12+）。**未做真机验证**，runbook 留存供 NEXT 设备使用 |

## 2026-10 早期修订

| 日期 | 内容 |
| --- | --- |
| 2026-10-08 | **rev9**：加入鸿蒙设备运行证据（真编/装机/前台/离线演示渲染 + 服务端访问记录），新增证据页与两张截图 |
| 2026-10-08 | **rev9.1**：修正 ``.gitignore`` 造成的证据缺口，把**真编 HAP 产物**（``evidence/entry-default-unsigned.hap``）与 **run-once 审计流水**（``evidence/run-logs/run-once-audit.jsonl``）等纳入仓库；``MANIFEST`` 刷新为 ``FROZEN_REV9_1``（66 文件 / 849.5 KB） |
| 2026-10-08 | 双向同步：AtomGit 与 GitCode 的 ``main``/``codex/l4-submission-hardening`` 均为 ``d4cc635``，标签 ``bridge-channel-v1.0-verified`` / ``v0.1.0`` 两端齐备 |
