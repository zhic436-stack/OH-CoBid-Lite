# Submission readiness

| Competition requirement | Current artifact | Status |
|---|---|---|
| 参赛作品简介 | `作品简介.md` | Draft present |
| 项目文档 | `项目文档.md` | Draft present |
| 项目视频或 PPT | `../docs/assets/ohcobid-demo.mp4`, `视频脚本.md`, `figures/*.svg` | Video committed; `check_submission.py` verifies 1280×720 / 45.9s and full decode |
| 代码与复现说明 | repository `README.md`, `docs/`, `tests/` | Present; test count is verified in CI / local handoff rather than copied here |
| OpenHarmony evidence（**QEMU 兼容栈**）| `adapters/ohos/` | L3 trust / discovery / directed chain；L4 mock-decision G3 artifact 见 `qemu-runs/20260921-223749-l4/` |
| **OpenHarmony evidence（端侧 App，2026-10-25/26）** | `ohos-app/`、`docs/evidence/` | **OpenHarmony 7.0.0.105（API 26）x86_64 模拟器**上：HAP 装机并前台运行；网关真调系统 API（`StartDeviceDiscover`、桥监听 `127.0.0.1:9527`）；`hiAppEvent` 上机（`A0c0b1/appevent: reported OHCOBID_APP_START`）；**D-24 四条业务事件全部验证**；**hypium 单测 16 / 16 Pass**（`aa test`）；**两台模拟器之间跑通设备发起的 A→B 协商**（跨设备 VDR 闭环 `lock_disputed`、与 Python 独立验算 `diff_count = 0`）。证据：`docs/evidence/dual-device-vdr-d24-20261026.txt`、`docs/evidence/hypium-16-tests-l3-20261026.txt`。**用到 18 个 API 家族、17 处运行级验证**，逐项见 `docs/evidence/OHOS-SCOREBOARD.md` |
| Repository submission | AtomGit / GitCode remote | Configured |

The `OH-CoBid-Lite-答辩草稿-v*.pptx` files are internal sandbox drafts.
They must not be submitted or counted as a completed deliverable; the committed video is the current submission material.

---

## ⚠️ 当前哪份是主文档（2026-10-27）

`deliverables/` 里有两套东西：**当前版**与 `converged-submission-rc2/`（旧完整包，10-06~10-25）。

| 要交的东西 | 用哪个 | 状态 |
|---|---|---|
| **参赛作品简介** | `作品简介.md`（482 行）| ✅ 当前 |
| **项目文档** | `项目文档.md` | ✅ 当前 |
| **展示 PPT** | **`OH-CoBid-展示-当前版.pptx`**（17 页，本目录）| ✅ 当前（内容版）|
| **报名文案（多长度）** | `报名文案-多长度.md` | ✅ 当前 |
| 开发设计文档 | `开发设计文档-赛道一.md` | ✅ 当前 |
| 视频脚本 | `视频脚本.md` | ✅ 当前 |

### PPT 的两件事要说清

**`OH-CoBid-展示-当前版.pptx`** 由 `python tools/build_deck.py` 生成，
内容来自 `docs/review/PPT-TEMPLATE-CONTENT.md`：

- ✅ **内容可以直接抄** —— 每页都是当前数字与新定位
- ❌ **视觉没套官方模板** —— 模板在腾讯文档，版式要人工套
- ❌ **没有配图** —— 图在 `docs/assets/` 与 `docs/evidence/`，放哪张是设计决定
- ❌ **页数不一定和官方模板一致** —— 要按它的固定节重排

**`converged-submission-rc2/` 里的 PPT 是旧稿**（10-18），
第 1 页还是旧定位「让 AI 的每一次反对，都必须带上证据」，第 2 页的 token 数字与仓库消融表对不上（**不要交那份**）。

> ⚠️ 这里**故意不写具体的旧数字** —— 一致性检查分不清「引述一个错的数」与「主张一个错的数」，写成数字会被它拦下。
> 要核对就去 `docs/claims.json` 或 `results/` 重算。

### 怎么验

```bash
python tools/check_submission.py     # 提交完整性（含 PPT 内容新旧判断）
python tools/build_deck.py           # 重新生成 PPT
```

Run `python tools/check_submission.py` before submission.

The current honest claim is:

> The Python collaboration protocol and real-LLM experiment pipeline are
> complete and reproducible. The DSoftBus integration has offline bridge
> coverage plus a passing two-node openEuler Embedded QEMU run: hichain device
> trust is established and one directed message crosses the bus intact. A separate
> L4 mock-decision G3 run also verifies that host-side Python Agents A/B/C exchange
> messages through two QEMU DSoftBus bridges (76 cross-device sends and 76 receives,
> no rejected sends or invalid runtime frames).
> CoAP service discovery also passes in the same run (both nodes see each other's
> UDID), with one caveat: it needs a runtime `LD_PRELOAD` shim because this image
> sends discovery requests to `0.0.0.0`. The end-to-end G3 pipeline is still open, and
> none of this has been proven on OpenHarmony hardware.
>
> **About the device-side App (2026-10-25/26)**: it does run on an **OpenHarmony 7.0.0.105
> (API 26) x86_64 emulator** — compiled, installed, foreground, calling real system APIs,
> with hiAppEvent writes and 16/16 hypium tests passing on device. Two emulator instances
> also completed a **device-initiated A→B negotiation** (cross-device VDR closure,
> `diff_count = 0` against an independent Python check).
> **But that cross-device link is a TCP bridge, not a DSoftBus session** — both emulators
> are behind separate NATs (both get `10.0.2.15`), so `nStackX` multicast discovery does not
> work and hichain cannot bind. **DSoftBus session establishment remains unproven on the
> emulator**, and nothing here was run on physical OpenHarmony hardware.

## 三份设计文档有什么区别（别混）

本目录有三份名字相近的文档，**用途不同，不是重复**：

| 文件 | 是什么 | 该看哪份 |
|---|---|---|
| `开发设计文档.md` | **工程视角的设计说明**：为什么需要多 Agent、机制怎么设计、模块与接口 | 想理解**机制**看这份 |
| `开发设计文档-赛道一（脱敏）.docx` | **赛事官方模板填写的版本**（docx，结构 = 简介/设计描述/总体设计/模块/流程/接口/UI/分工/困难） | 想按**赛事口径**看，看这份 |
| `开发设计文档-赛道一.md` | 上一份 docx 的**可在线浏览版**（内容一致） | 不想下载 docx 时看这份 |

> 隐私说明：docx 与 md 都是**脱敏版**（学校、真实姓名按隐私要求仅在报名信息中填写）。
