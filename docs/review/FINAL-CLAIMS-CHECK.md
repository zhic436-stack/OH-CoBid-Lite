# 对外技术声明：证据与边界总检

> **用途**：交付前最后一道自检。**每一条对外声明，都要能指到证据；指不到的，降级成「未做」。**
>
> 评审基线 `87a858c`。本文与 [`COMPETITION-EVIDENCE-MATRIX.md`](COMPETITION-EVIDENCE-MATRIX.md)
> 互补：总表按**评审维度**组织，本文按**声明本身**组织。

---

## 一、可以声称的（有直接证据）

| # | 声明 | 证据 | 复现 |
| --- | --- | --- | --- |
| 1 | 原生 OpenHarmony App **真编译、真安装、真前台**（模拟器） | `install bundle successfully` → `start ability successfully` → `#FOREGROUND` | `hdc install` + `aa start` |
| 2 | 设备**自己算出答案并自己判错** | `docs/evidence/offline-dp-strategy.jpeg`（贪心 155 / DP 最优 175 / `lock_disputed`） | 点按钮 |
| 3 | 判定**不读标准答案**（`verifyKnapsack` 里 `rule.expected` 出现 **0** 次） | `AnswerValidator.ets` 的 `knapsack_dp` 分支 | `python tools/check_no_expected_read.py` | xpected` |
| 4 | **另一个包名的 app** 一行依赖、走出同一门控 | `docs/evidence/reuse-fixture-lock-disputed.jpeg` + `hlog-ocvdr-fixture.txt` | `hdc install` consumer fixture |
| 5 | 决策**来自框架**不是应用自己写的 | `hilog` 里 `OCVDR` + `task=release-approval` + `decision=lock_disputed` **同一行** | `hilog -x \ | grep OCVDR` |
| 6 | 端侧密码学**真的在跑** | `hilog` 三态：`verify OK` / `replayed` / `bad_signature` | `hilog -x \ | grep OCMAC` |
| 7 | **归档不解除阻断** | `vdr.py:216` `is_genuinely_resolved`；`tests/test_vdr_lock_gate.py`（17 条） | `pytest` |
| 8 | **暂缓不可绕过** | `tests/test_suspended_objection.py`（10 条） | `pytest` |
| 9 | **并发迁移原子** | 10,000 轮 0 静默损坏；**变异测试：去掉锁 → 298/10000 损坏** | `tests/test_concurrency_consistency.py` |
| 10 | **阈值 0.6 在平台区** | `[0.4, 0.8]` 取任何值判据相同；断崖在 0.9（漏检 85.9%） | `tools/threshold_sensitivity.py` |
| 11 | **三实现行为一致**（迁移表 + 行为语义两层） | 迁移表穷举 7×7；行为级 5 组 × 3 实现 = 15 条，**并抓出过 2 套实现的锁定判定缺陷** | `tests/test_vdr_behavior_conformance.py` · `tests/test_vdr_transition_conformance.py` |
| 12 | 框架本体开销**毫秒级、内存平坦** | 2/4/8 Agent：92–97% 单核当量、RSS 31.5MB、8 Agent P50 0.92ms | `tools/bench_resource.py` |
| 13 | **272 项 C 宿主测试 / 889 项 Python 测试项 / 49 项闸门** | 三者口径不同、不可相加 | 见总表第一节 |

---

## 二、必须带限定的（不能裸说）

| # | 裸说会怎样 | 准确说法 | 依据 |
| --- | --- | --- | --- |
| 1 | 「面向 OpenHarmony 分布式环境」→ 让人以为分布式已通 | **「面向」是设计目标；DSoftBus 在兼容评估环境已打通、硬件未验证；另有一条路走 TCP 桥 —— 不是同一件事** | `OPEN-ITEMS.md` |
| 2 | 「Lite = 省资源」 | **Lite 指调用次数（1 vs 6）**；框架开销另测，**两者不能混** | `RESOURCE-BENCHMARK` |
| 3 | 「30.3x 加速」 | 是**纯 framing 微基准**，不含 JSON/NAPI/socket；**端到端 p99 没测** | `NATIVE-LAYER.md` |
| 4 | 「零漏检」 | 是**结构性保证**（checker 与评分器共用函数），**不是检出能力** | `README.md` 首屏 |
| 5 | 「910 次实验证明」 | 是 **900 次运行**，且**不等于 900 个独立样本** | `README.md` 主表 |
| 6 | 「异构更好」 | `0.40 → 0.60`，**McNemar p=0.2188 不显著** —— 只能说「可行」 | `HETEROGENEITY-RESULT.md` |
| 7 | 「自证检出 100%」 | 覆盖率 **99.6%（易集）/ 39.4%（难集）**，其余诚实标 `unprovable` | `self_prove` 重放 |
| 8 | 「三实现一致」 | 一致的是**迁移表**，**不是运行时语义** | 测试文件头 |
| 9 | 「并发安全」 | 是**单进程线程级**，**不是分布式一致性** | 测试文件头 |
| 10 | 「投票聚合」 | 本框架是**提案者有效性门控**，**不是投票聚合**（多数表决请用 G1 基线） | `reuse-fixture/README.md` |

---

## 三、绝对不能声称的

| # | 不能说 | 为什么 |
| --- | --- | --- |
| 1 | **DSoftBus 在 OpenHarmony 硬件上已打通** | 只在兼容评估环境（openEuler + DSoftBus 3.1）验证过；硬件没测 |
| 2 | **原生 OpenHarmony 分布式协商已完成** | 分布式那段没打通 |
| 3 | **真机验证** | 全部实测在模拟器（OpenHarmony 7.0.0.105 / API 26 / x86_64） |
| 4 | **端侧模型推理** | 答案是端侧**策略**生成的，不是模型 |
| 5 | **QEMU 里能配对** | hichain 配对**未开始**（依赖发现） |
| 6 | **272 + 874 = 1146 项测试** | 两套不同对象，**相加是错的** |
| 7 | **人工复核已实现** | `SUSPENDED` 只有代码路径，**没有复核界面** |
| 8 | **真实模型下的门控拦截率** | 没有专门实验；门控测试用合成 validator |

---

## 四、自检命令（交付前逐条跑）

```bash
# ① 全部闸门（48 项）
python tools/presubmit.py

# ② 三个数字的真值
python tools/test_native_host.py            # 272
pytest tests/ --collect-only -q             # 874（逐文件求和）
python tools/check_gate_count.py            # 47

# ③ 声明一致性
python tools/check_claim_consistency.py     # 不许有「已打通」这类说法
python tools/check_cross_device_claims.py --strict   # 不许把 TCP 桥与 DSoftBus 拼成一句
python tools/check_docx_content.py --strict          # DOCX 正文口径

# ④ 路径真实性
pytest tests/test_evidence_matrix.py -q     # 总表里每个路径必须存在
```

---

## 五、证据入口

| 你想核什么 | 命令 | 期望 |
| --- | --- | --- |
| 签名包有效吗 | `java -jar hap-sign-tool.jar verify-app -inFile ...` | `verify-app success` |
| 装得上吗 | `hdc install deliverables/OH-CoBid-Lite-terminal-signed.hap` | `install bundle successfully` |
| 离线演示是真的吗 | 点「在设备上跑一次完整协商」 | `lock_disputed`，`#3` 行是 155 vs 175 |
| 自证不读 expected 吗 | `sed -n '/^function verifyKnapsack/,/^}/p' ohos-app/ohcobid-framework/src/main/ets/AnswerValidator.ets | grep -c 'rule\.expected'` | **输出 0** |
| 决策来自框架吗 | `hdc shell "hilog -x \ | grep OCVDR"` | 有 `task=` + `decision=` |
| 阈值是不是拍的 | `python tools/threshold_sensitivity.py` | 平台区 `[0.4, 0.8]` |
| 并发是真的吗 | `pytest tests/test_concurrency_consistency.py -q -s` | 静默损坏 0 |

**⇒ 七条命令，零 API，全部可离线跑。**
