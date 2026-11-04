# 从这里开始：**十个文件看完这个项目**

> 仓库有 4,936 个跟踪文件，其中 **3,783 个是运行证据**（`engine/` 1,845、`results/` 1,938）——
> 不是堆量，是让每一个数字都能追回到产生它的那一次运行。
>
> **读的时候不用翻它们。** 下面十项是全部要点，每项指向真正该打开的那一个文件。

---

## 一、三份核心材料

| # | 看什么 | 文件 | 一句话 |
| --- | --- | --- | --- |
| 1 | **项目是什么** | [`../README.md`](../README.md) | **面向 OpenHarmony 的多 Agent 自主协商系统** |
| 2 | **赛题每条要求满足到哪一步** | [`../docs/review/PROPOSITION-COMPLIANCE.md`](PROPOSITION-COMPLIANCE.md) | 逐条摊开，**先认没满足的** |
| 3 | **适用范围与边界** | [`../README.md`](../README.md) 首屏「系统实现边界」节 | 可验证任务上的决策门控；**DSoftBus 兼容评估环境已打通、OpenHarmony 硬件未验证** |

---

## 二、再看交付物（这四份就是要交的）

| # | 交付物 | 文件 |
| --- | --- | --- |
| 4 | 作品简介 | [`../deliverables/作品简介.md`](../../deliverables/作品简介.md) |
| 5 | 开发设计文档 | [`../deliverables/开发设计文档-赛道一.docx`](../../deliverables/开发设计文档-赛道一.docx) |
| 6 | 展示 PPT（17 页） | [`../deliverables/OH-CoBid-展示PPT.pptx`](../../deliverables/OH-CoBid-展示PPT.pptx) |
| 7 | 终端应用（未签名） | [`../deliverables/OH-CoBid-Lite-terminal-unsigned.hap`](../../deliverables/OH-CoBid-Lite-terminal-unsigned.hap) |

> **HAP 未签名** —— 签名试到哪一步、卡在哪： [`../docs/device/HAP-SIGNING.md`](../device/HAP-SIGNING.md)
> **演示视频待重录** —— 现有一版已被抽帧审计查出 3 处缺陷： [`../docs/engineering/VIDEO-FRAME-AUDIT.md`](../engineering/VIDEO-FRAME-AUDIT.md)

---

## 三、最后核证据（三个数字，每个都能当场复现）

| # | 主张 | 怎么核 |
| --- | --- | --- |
| 8 | **52 项提交前检查全过**（含 889 项单测） | `python tools/presubmit.py` |
| 9 | **32 条头条数字**从原始文件重算 | `python tools/verify_headline_numbers.py` |
| 9.5 | **三套实现的锁定判定行为一致**（5 组生命周期 × 3 实现 = 15 条） | `pytest tests/test_vdr_behavior_conformance.py -q` |
| 10 | **异议状态机没有非法迁移**（TLA+/TLC 440 个可达状态穷尽） | `cd docs/formal && java -cp tla2tools.jar tlc2.TLC -config ohcobid_vdr.cfg ohcobid_vdr.tla` |

---

## 为什么仓库这么大（以及为什么不删）

| 目录 | 文件数 | 体积 | 是什么 |
| --- | ---: | ---: | --- |
| `results/` | 1,938 | 12.9 MB | **实验原始输出** —— 主结果、消融、难题集、跨设备 |
| `engine/` | 1,845 | 26.8 MB | **引擎全量与运行证据**（`engine/README.md` 有说明：「`_fire_rNNN.py` 是证据，不是垃圾」） |
| `docs/` | 234 | 28.0 MB | 文档 + 截图 + 证据存档 |
| `deliverables/` | 120 | 7.5 MB | 交付物 |

**⇒ 删掉它们，每一个数字都变成不可核的自述。**
**我们选择「仓库大一点、每个数都能追」，而不是「仓库漂亮、数字靠信」。**

**但入口只在这一页。** 你不需要翻 `results/` 和 `engine/` ——
除非你要核对某一个具体数字，那时 `docs/evidence/NUMBER-PROVENANCE.md` 会告诉你它在哪个文件第几行。

---

## 附：这个仓库自己怎么保证没糊弄

- **52 项提交前检查**，从干净 clone 一条命令全过（`python tools/presubmit.py`）；
- **数字不手写**：32 条头条数字每条都从原始文件重算，对不上就红；
- **同一指标在所有文档里必须同值**（`check_metric_uniformity`）；
- **交付物不许比源文件旧**（docx / HAP 都有新鲜度闸门）；
- 每条闸门都做过**变异测试**：故意改坏一处，看它是否变红。

**⇒ 这些闸门不是装饰** —— 它们在这一轮修改里抓出了 6 处我自己写错的地方
（数字不一致、字段名接错、路径写错、字数值过期）。
