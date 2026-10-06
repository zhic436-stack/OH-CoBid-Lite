# Allowed / Forbidden Wording（Phase 1 产出）

> 依据：本阶段机械只读审计（`2026-09-29 01:05:34`）。
> 原则：MISSING EVIDENCE MUST NOT BE REPAIRED BY WORDING INFLATION。

## 允许（有机械依据）

- 允许：**「已完成 CoBid-Desk 侧的确定性编排控制链与真实 provider 观测」**，
  并限定为：*在一次冻结的 canary 中观察到真实 provider 参与的 VDC、
  Planner 生成 3 个 task 且 required_capabilities 全部落在 worker capability domain、
  dispatch admission 成功，以及 **首层 Worker execution path**（只执行 T1）。*
- 允许：**「MatePad 11 作为系统交互入口参与演示」**（若 raw 证据仅支持交互层）。
- 允许：**「项目已建立可复核的证据审计方法（本 Phase 1）」**。

## 禁止（当前无机械证据支持）

- 禁止：**「已完成 OpenHarmony 6.0.0.1 原生适配」** —— native OH raw evidence 缺口未闭。
- 禁止：**「已完成 OpenHarmony 原生执行」** / 「Agent 已在 OpenHarmony 上运行」。
- 禁止：**「MatePad 11 是 OpenHarmony native node / 分布式协商节点」**。
- 禁止：**「L4 / 六项标准 PASS 已由 raw evidence 证明」** —— 见 `l4-chain-verification.json`
  （闭合链 = 0）。
- 禁止：**「全自主执行链已真实跑通」** / 「Reviewer path 已证明」（ReviewGate 从未运行，
  Reviewer calls = 0）。
- 禁止：**「competition system end-to-end 完成」**。
- 禁止：把 compatibility stack 证据表述为 native OpenHarmony 证据。

## 需要先补齐可机械核验的 linkage（而非改措辞就能解决）

- L4：双端 raw log + task_id/message_id 一致 + manifest 引用 + payload digest 关联。
- 版本绑定：raw evidence 内含 commit SHA / freeze digest。
- native OH：source tree / build / image / boot / runtime / service / app / DSoftBus / L4。
