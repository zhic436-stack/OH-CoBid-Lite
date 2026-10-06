# CoBid-Desk

多模型 Agent 团队工作台。**独立目录，与已冻结已提交的 `D:/OH-CoBid-Lite` 无关。**

一句话定位：**模型是人才，Agent 是岗位，Team Builder 是项目经理。**
不造 AI 群聊，造 AI 公司：人才库可以很大，但一次任务只临时组一个小项目组。

## 三层底座

| 模块 | 职责 | 关键不变量 |
|---|---|---|
| `gateway.py` | 统一调用契约。上层永远看不到某家返回体长什么样 | `call()` 永远返回 envelope，不抛；失败带 `error.kind` |
| `registry.py` | AI 人才库（能力 / family / 成本 / 健康 四维） | **必须真的通过一次最小 completion 才能进 AVAILABLE** |
| `team_builder.py` | 任务入口 + 三级调度 + 动态组队 | Critic 必须来自**与 Planner 不同的 family**，且 Critic 之间两两不同族 |

## 还有

| 文件 | 说明 |
|---|---|
| `vdc_lite.py` | VDC-Lite v1 主逻辑：Planner → 异构 Critic 盲审 → 异议账本 → Evidence Gate → Verifier → 定向修订 → Lock |
| `models.json` | 人才库数据（含每个模型的实测状态与失败原因） |
| `verify_models.py` | 带预算的验证入口：`python verify_models.py 2`（默认只验 2 个，不搞测试黑洞） |
| `smoke.py` | 连通性 smoke，失败时打印原始响应体 |
| `test_platform.py` / `test_vdc_lite.py` / `test_desk_offline.py` | 离线测试 **19 + 15 + 6 = 40 全绿**，全 mock，零真实调用 |
| `VDC-Lite-设计.md` | 设计稿 |

## 硬约束（写死在代码里，不是注释）

1. 异构按 `family` 算，不按模型名算。`GPT-A + GPT-B` 不算，`GLM-4.6 + GLM-5.3` 也不算。
2. 模型只能**提议**证据；程序决定证据是否合法并负责执行。
   `evidence.kind = none` 的异议**永远不能**让结果变成 `VERIFIED`，最高 `REVIEWED`。
3. `blocking` 级未解决异议存在时，`execution_allowed = false`。
4. 同一轮 Critic **互相看不见对方的意见**（防信息级联），有单测钉住。

## 用法

```
cd D:\CoBid-Desk
python verify_models.py 2        # 验证 2 个 UNVERIFIED 模型并写回 models.json
python smoke.py                  # 连通性 + 结构化输出
python test_platform.py          # 离线回归，不需要网络
```

凭据只存在于 `.env`（已 gitignore）；`models.json` 里只写引用名，不写值。

## 当前人才库快照（2026-09-19）

- 注册 8 个：**AVAILABLE 2 / UNAVAILABLE 6**，可用 family = `openai-gpt`、`zhipu-glm`
- 因此 **Level 1 可跑**（1 planner + 1 critic）；Level 2/3 需要更多可用 family

## 下一刀（未做）

把 `vdc_lite.py` 接到 `registry` + `team_builder` 上（现在它还用自己的 `vdc_config.json`）。
再加：异议去重合并、历史可靠度、任务分派与认领。
