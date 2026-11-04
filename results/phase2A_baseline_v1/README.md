# Phase 2-A baseline artifact

本目录是 Phase 2-A（180 runs，真实 deepseek-chat，loopback，单 seed）**运行器的原始产出**。
报告见 `docs/results/PHASE2A-REPORT.md`，预登记见 `docs/results/PHASE2A-REGISTRATION.md`。

## 目录内容

| 文件 / 目录 | 性质 | 说明 |
|---|---|---|
| `phase2A_baseline_v1.json` | **原始产出** | 运行器主结果：顶层 `experiment_meta`（版本绑定）、`network`、`summary`（逐方法聚合）、`metrics[]`（180 条逐运行指标） |
| `phase2A_baseline_v1_tasks/` | **原始产出** | 180 个逐运行记录（`<task_id>_<method>_seed0.json`），含 input / expected / result / messages / metrics / build_id / experiment_meta |
| `summary.json` | 派生视图 | 从主结果抽出的 `summary` 段，便于直接消费 |
| `metadata.json` | 派生视图 | 版本绑定、运行参数、运行命令、本目录结构说明 |

## 为什么原始文件没有改名

会诊建议的目录名是 `summary.json / task_records/ / metadata.json`。这里**只新增派生视图，不改名原始产物**：
原始文件名与结构是运行器当场写下的，改名会破坏它作为「as-produced artifact」的属性，而这正是本轮补
三个管线字段要保护的东西。派生视图随时可以重建（见 `.codex-build/gen_phase2a_views.py`），原始产出不能。

## 版本绑定（自证）

```json
{"git_commit": "4a92b08", "bridge_tag": "bridge-channel-v1.0-verified",
 "bridge_build_id": "cb285c3", "transport": "loopback"}
```

口径边界：`transport=loopback`，**不是跨设备实验**；环境是 openEuler Embedded 兼容栈 + QEMU，
**不是 OpenHarmony 真机**；单 seed，不做统计推断。
