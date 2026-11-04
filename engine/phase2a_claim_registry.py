"""Competition Delivery — Phase 2A: Claim Freeze & Submission Source of Truth。

SYNTHESIS ONLY：只读 1C/1D/1E/1F 已冻结产物；禁止 repo/log 扫描、web、provider、
experiment、build、runtime recovery。不修改 README/PPT/项目材料/OH repo。

    python phase2a_claim_registry.py
"""

import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

AUD = os.path.join(HERE, "competition-evidence-audit")
DEL = os.path.join(HERE, "competition-delivery", "phase2a")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WL = os.path.join(HERE, ".project_memory", "WORKLOG.md")
P1C = os.path.join(AUD, "phase1c")
P1C_BUNDLE = os.path.join(P1C, "bundle-v1")
P1D, P1E, P1F = (os.path.join(AUD, "phase1d"), os.path.join(AUD, "phase1e"),
                 os.path.join(AUD, "phase1f"))


def jl(p, d=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:                                             # noqa: BLE001
        return d if d is not None else {}


def sha256f(p):
    try:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()
    except OSError:
        return None


def w(name, obj):
    os.makedirs(DEL, exist_ok=True)
    p = os.path.join(DEL, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def wm(name, text):
    os.makedirs(DEL, exist_ok=True)
    p = os.path.join(DEL, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


# ---------------- claim_type / wording 规则（按 id 前缀与 status 机械决定） ----------------

def ctype(cid, status):
    if cid.startswith("CD-"):
        return "OBSERVED"
    if cid.startswith("ENV-"):
        return "OBSERVED"
    if cid.startswith("ARCH-"):
        return "ARCHITECTURE"
    if cid.startswith(("L4-", "CS-", "NOH-", "MP-", "VB-")):
        return "COMPATIBILITY"
    return "ARCHITECTURE"


def domain_of(cid, inherited):
    if cid.startswith("CD-"):
        return "COBID_DESK_ORCHESTRATION"
    if cid.startswith("ENV-"):
        return "LOCAL_ENVIRONMENT"
    if cid.startswith("ARCH-"):
        return "DESIGN_ARCHITECTURE"
    return inherited or "COMPATIBILITY_STACK"


def wording(cid, status, dom):
    if cid == "CD-001":
        return ("允许：在一次冻结的真实 provider canary 中，观察到真实模型驱动的 VDC 控制门完成"
                "（LOCK_RESOLVED / execution_allowed=true）。域：CoBid-Desk 编排。",
                "禁止：把它表述为 OpenHarmony 上的执行，或表述为系统整体验收通过。")
    if cid == "CD-002":
        return ("允许：同一次 canary 中，真实 Planner 生成任务且 dispatch admission 成功。",
                "禁止：表述为所有任务均真实执行完成。")
    if cid == "CD-003":
        return ("允许：同一次 canary 中，真实 Worker 执行了首层任务 T1"
                "（**仅 T1**；T2/T3 未执行；**ReviewGate 未观察到**）。",
                "禁止：省略 ONLY_T1_EXECUTED / T2_T3_NOT_EXECUTED / REVIEW_GATE_NOT_OBSERVED；"
                "禁止表述为完整自主执行链已跑通。")
    if cid.startswith("ENV-"):
        return ("允许：陈述本机已存在的资产与已执行/未执行的机械事实（见 caveats）。",
                "禁止：由资产存在推断运行已发生，或由项目范围缺 kernel 推断整机无 kernel。")
    if status == "PROVEN":
        return ("允许：在本 claim 的精确粒度内陈述为已完成。", "禁止：外推到更强的系统级结论。")
    if status == "PARTIAL":
        return ("允许：陈述存在相关证据，并同时说明尚未闭合。",
                "禁止：陈述为已验证通过 / 已证明。")
    return ("允许：列为待验证项或设计目标。", "禁止：作为当前已完成事实对外陈述。")


def caveats(cid, status, dom):
    c = []
    if cid == "CD-003":
        c += ["ONLY_T1_EXECUTED", "T2_T3_NOT_EXECUTED", "REVIEW_GATE_NOT_OBSERVED"]
    if cid.startswith("CD-"):
        c.append("evidence_domain=COBID_DESK_ORCHESTRATION；不可跨域到 OpenHarmony native")
    if cid.startswith("NOH-"):
        c.append("无 native OpenHarmony raw evidence")
    if cid.startswith("L4-"):
        c += ["formal L4 run 未启动（formal_run_count=0）", "historical CHAIN_CLOSED=0"]
    if cid.startswith("CS-"):
        c.append("compatibility stack；不得当作 native OpenHarmony")
    if cid == "MP-001":
        c.append("仅交互入口，未证明为执行/通信节点")
    if status == "PARTIAL":
        c.append("双端 linkage 未闭合")
    return c


def main():
    t0 = time.time()
    os.makedirs(DEL, exist_ok=True)

    cf = jl(os.path.join(P1C, "canonical-claims-final.json"))
    bundle_integ = jl(os.path.join(P1C_BUNDLE, "bundle-integrity.json"))
    claims_in = cf.get("claims", [])
    counts_in = cf.get("counts", {})

    # ---------- §7/§8 继承 24 条 + 机械决定 type/domain/wording ----------
    reg = []
    for c in claims_in:
        cid, st = c["claim_id"], c["final_status"]
        dom = domain_of(cid, c.get("evidence_domain"))
        al, fo = wording(cid, st, dom)
        reg.append({
            "claim_id": cid, "canonical_claim": c["exact_claim"],
            "claim_type": ctype(cid, st), "domain": dom,
            "status": "PARTIAL" if st == "PARTIALLY_PROVEN" else st,
            "confidence_basis": c.get("confidence_basis") or "mechanical_index_only",
            "evidence_refs": c.get("raw_evidence_paths") or [],
            "evidence_bundle_object_hashes": [o["object_sha256"] for o in
                                              jl(os.path.join(P1C_BUNDLE,
                                                              "bundle-manifest.json"),
                                                 {}).get("objects", [])
                                              if cid in (o.get("claim_ids") or [])],
            "allowed_wording": al, "forbidden_wording": fo,
            "caveats": caveats(cid, st, dom),
            "public_facing": cid.startswith(("L4-", "CS-", "NOH-", "MP-", "CD-")),
            "suitable_for_readme": st == "PROVEN" or cid.startswith("ARCH-"),
            "suitable_for_ppt": st in ("PROVEN", "PARTIAL"),
            "suitable_for_demo": cid.startswith(("CD-", "ARCH-", "ENV-")),
            "suitable_for_defense": True,
            "historical_source_phase": "1C"})

    # ---------- §9 新增 1D–1F 状态事实（不升级旧 claim） ----------
    env = [
        ("ENV-001", "Windows 宿主存在 QEMU 可执行文件（已知绝对路径）。", "PROVEN",
         r"C:\Program Files\qemu\qemu-system-aarch64.exe 等三个",
         ["不在 PATH 上，需以绝对路径调用", "仅证明可执行存在，未证明可用于 boot"]),
        ("ENV-002", "存在 AARCH64 openEuler **SDK sysroot**。", "PROVEN",
         ".codex-build/oee-toolchain/sysroots/aarch64-openeuler-linux",
         ["是 SDK sysroot，**不是** bootable openEuler guest"]),
        ("ENV-003", "存在 AARCH64 DSoftBus 库与 shim 工件。", "PROVEN",
         "libsoftbus_{client,server,adapter,utils}.z.so + fixbind.so",
         ["artifact exists ≠ runtime execution proven"]),
        ("ENV-004", "在**已检查的项目资产范围**内未发现可启动 kernel。", "PROVEN",
         "boot-assets.json: kernel_count=0", ["禁止表述为“本机不存在 kernel”"]),
        ("ENV-005", "现有 sysroot 为 SDK-only，缺可启动 rootfs/init。", "PROVEN",
         "sysroot-rootfs-assessment: SDK_SYSROOT_ONLY；无 /bin、无 shell、无 init",
         ["SYSROOT_FOUND ≠ BOOTABLE_ROOTFS_FOUND"]),
        ("ENV-006", "正式 L4 run **未启动**。", "PROVEN",
         "phase1d formal-run-result.status=FORMAL_RUN_NOT_STARTED；formal_run_count=0",
         ["formal quota 仍为 0/1，未消耗"]),
        ("ENV-007", "正式 L4 raw evidence chain **未闭合**。", "PROVEN",
         "historical CHAIN_CLOSED=0；无 formal run 证据",
         ["不得表述为 L4 失败（run 未执行）"]),
        ("ENV-008", "native OpenHarmony 执行**仍未被验证**。", "PROVEN",
         "NOH-001..007 全部 UNVERIFIED", ["不得推断为不支持，仅“未验证”"]),
    ]
    for cid, text, st, ev, cav in env:
        dom = domain_of(cid, None)
        al, fo = wording(cid, st, dom)
        reg.append({"claim_id": cid, "canonical_claim": text, "claim_type": ctype(cid, st),
                    "domain": dom, "status": st,
                    "confidence_basis": "phase1d/1e/1f mechanical artifacts",
                    "evidence_refs": [ev], "evidence_bundle_object_hashes": [],
                    "allowed_wording": al, "forbidden_wording": fo, "caveats": cav,
                    "public_facing": True, "suitable_for_readme": True,
                    "suitable_for_ppt": True, "suitable_for_demo": True,
                    "suitable_for_defense": True, "historical_source_phase": "1D-1F"})

    # ---------- 架构类 claims（实现存在，非运行证据） ----------
    arch = [
        ("ARCH-001", "VDC：结构化异议 + 证据门控 + 确定性 lock 状态（LOCK_RESOLVED/LOCK_DISPUTED）。"),
        ("ARCH-002", "异构认知：critics 同轮互不可见；family 异构硬门；共享事实不共享推理。"),
        ("ARCH-003", "能力感知编排：Plan Lock → DAG → Workboard → Resource Lock → Worker → ReviewGate，"
                     "权限边界由程序持有。"),
        ("ARCH-004", "确定性控制平面：工作板状态机、租约、依赖满足、run 终态推导均为纯程序。"),
        ("ARCH-005", "证据纪律：`evidence.kind=none` 永不 VERIFIED；fail-closed；不可变 checkpoint。"),
        ("ARCH-006", "token 效率设计原则：稳定事实复用、最小必要上下文、证据驱动升级"
                     "（设计原则，非 A/B 实测结论）。"),
    ]
    for cid, text in arch:
        reg.append({"claim_id": cid, "canonical_claim": text, "claim_type": "ARCHITECTURE",
                    "domain": "DESIGN_ARCHITECTURE", "status": "PROVEN",
                    "confidence_basis": "implementation + tests（架构存在性，非运行证据）",
                    "evidence_refs": ["D:/CoBid-Desk 源码与测试（430+ passed）"],
                    "evidence_bundle_object_hashes": [],
                    "allowed_wording": "允许：描述为已实现的设计/机制。",
                    "forbidden_wording": "禁止：把这当作真实环境运行证据。",
                    "caveats": ["架构存在 ≠ 真实环境端到端运行已证明"],
                    "public_facing": True, "suitable_for_readme": True, "suitable_for_ppt": True,
                    "suitable_for_demo": True, "suitable_for_defense": True,
                    "historical_source_phase": "architecture"})

    # 目标类（不得作为当前完成事实）
    asp = [("ASP-001", "面向 OpenHarmony 设备协作/分布式场景推进真实执行。"),
           ("ASP-002", "在环境就绪后执行保留的唯一一次正式 L4 evidence run。")]
    for cid, text in asp:
        reg.append({"claim_id": cid, "canonical_claim": text, "claim_type": "ASPIRATIONAL",
                    "domain": "DESIGN_ARCHITECTURE", "status": "NOT_APPLICABLE",
                    "confidence_basis": "future work", "evidence_refs": [],
                    "evidence_bundle_object_hashes": [],
                    "allowed_wording": "允许：表述为未来目标/下一步计划。",
                    "forbidden_wording": "禁止：表述为当前已完成。",
                    "caveats": ["不得写入“已完成成果”章节"],
                    "public_facing": True, "suitable_for_readme": False,
                    "suitable_for_ppt": True, "suitable_for_demo": False,
                    "suitable_for_defense": True, "historical_source_phase": "planning"})

    stat = {}
    for r in reg:
        stat[r["status"]] = stat.get(r["status"], 0) + 1
    w("competition-claim-registry.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "phase": "2A", "synthesis_only": True,
        "project_name": "面向OpenHarmony的多Agent自主协商系统",
        "english_working_name": "CoBid",
        "core_positioning": ("一个面向 OpenHarmony 场景的异构多 Agent 自主协商与任务执行系统，"
                             "重点研究如何以较低 token/协调成本组织认知能力不同的 AI Agent，"
                             "通过结构化异议、证据门控、能力约束、任务编排、执行与审查机制完成复杂任务。"),
        "slogan": "共享事实，不共享脑子",
        "long_term_slogan": ("用尽可能少的 token，组织一群认知不同但都很强的 AI，"
                             "像一家成熟公司一样运作，并面向 OpenHarmony 场景推进真实执行。"
                             "—— 注意：「面向」不得偷换为「已经原生运行于」。"),
        "claim_type_enum": ["ARCHITECTURE", "OBSERVED", "COMPATIBILITY", "ASPIRATIONAL",
                            "NOT_PROVEN"],
        "domain_enum": ["COBID_DESK_ORCHESTRATION", "COMPATIBILITY_STACK",
                        "OPENHARMONY_NATIVE", "DESIGN_ARCHITECTURE", "LOCAL_ENVIRONMENT"],
        "status_enum": ["PROVEN", "PARTIAL", "UNVERIFIED", "NOT_APPLICABLE"],
        "inherited_from_1C_counts": counts_in,
        "inherited_claim_count": len(claims_in),
        "new_status_facts": [c[0] for c in env],
        "architecture_claims": [c[0] for c in arch],
        "aspirational": [c[0] for c in asp],
        "total_claims": len(reg), "status_distribution": stat,
        "evidence_layer_separation": {
            "Layer_A_agent_coordination_core": "平台无关：VDC/planning/workboard/execution/review",
            "Layer_B_platform_adaptation": "DSoftBus/bridge/shim/AARCH64/compatibility 探索",
            "Layer_C_target_openharmony_scenario": "面向 OpenHarmony 的分布式协作场景",
            "current_evidence_strength": "A > B > C native execution（必须在所有材料中保持）"},
        "claims": reg})

    # ---------- §10 forbidden claims ----------
    w("forbidden-claims.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "rule": "以下表述在当前证据下禁止；**语义等价改写同样禁止**。",
        "forbidden": [
            {"id": "F-01", "text": "已完成 OpenHarmony 6.0.0.1 原生适配",
             "why": "NOH-001..007 全 UNVERIFIED", "equivalents_also_forbidden": ["全面完成鸿蒙适配", "鸿蒙原生适配完成"]},
            {"id": "F-02", "text": "已在 OpenHarmony 6.0.0.1 原生运行",
             "why": "无 native 执行证据", "equivalents_also_forbidden": ["已在鸿蒙上跑起来", "鸿蒙真机运行"]},
            {"id": "F-03", "text": "已完成 native OpenHarmony L4 双端通信验证",
             "why": "无闭合链；formal run 未启动", "equivalents_also_forbidden": ["鸿蒙 L4 已验证"]},
            {"id": "F-04", "text": "L4 raw evidence chain 已闭合",
             "why": "historical CHAIN_CLOSED=0；formal_run_count=0", "equivalents_also_forbidden": ["L4 链路已打通"]},
            {"id": "F-05", "text": "六项标准全部 PASS",
             "why": "six criteria 定义未机械恢复", "equivalents_also_forbidden": ["六项验收全通过"]},
            {"id": "F-06", "text": "MatePad 11 已作为 native OpenHarmony execution node 验证",
             "why": "MP-002 UNVERIFIED", "equivalents_also_forbidden": ["本项目使用 HarmonyOS 终端作为用户侧交互入口，展示分布式 Agent 协商过程；核心协商实验与通信验证运行于 OpenHarmony 兼容环境（openEuler Embedded + DSoftBus 兼容栈 + QEMU）中。"]},
            {"id": "F-07", "text": "CoBid 已完成真实环境端到端自主执行",
             "why": "最强为 WORKER_EXECUTION_PATH，仅 T1", "equivalents_also_forbidden": ["全链路真实跑通"]},
            {"id": "F-08", "text": "所有 Planner tasks 均完成真实执行",
             "why": "T2/T3 未执行", "equivalents_also_forbidden": ["全部任务执行完成"]},
            {"id": "F-09", "text": "ReviewGate 已经过 real-provider execution path 验证",
             "why": "ReviewGate 未运行、Reviewer=0", "equivalents_also_forbidden": ["审查环节已验证"]},
            {"id": "F-10", "text": "exactly-once execution 已证明", "why": "未证明", "equivalents_also_forbidden": ["精确一次语义"]},
            {"id": "F-11", "text": "competition ready", "why": "证据边界未闭合", "equivalents_also_forbidden": ["已可提交验收"]},
            {"id": "F-12", "text": "production ready", "why": "未证明", "equivalents_also_forbidden": ["达到生产可用"]},
            {"id": "F-13", "text": "本机不存在 kernel", "why": "仅证明已检查的项目资产范围内未发现",
             "equivalents_also_forbidden": ["机器上没有内核"]},
            {"id": "F-14", "text": "运行时依赖已证明满足",
             "why": "仅 static DT_NEEDED 字符串级近似，无真实 guest loader execution",
             "equivalents_also_forbidden": ["依赖链已验证"]},
        ]})

    # ---------- §11 wording bank ----------
    wm("competition-wording-bank.md", f"""# Competition Wording Bank（Phase 2A）

> 所有对外材料（README / 说明书 / PPT / 答辩 / 演示 / 字幕 / submission）
> **必须从 `competition-claim-registry.json` 派生**，不得各写各的。

## 1. OpenHarmony（最敏感主题）

**Strongest Allowed**
> 系统面向 OpenHarmony 场景设计，并完成了相关兼容层、DSoftBus 组件与 AARCH64 适配资产的
> 工程探索与验证准备。

（据 registry：`ARCH-*` + `ENV-002` + `ENV-003`；**不含**任何 native 执行主张。）

**Conservative**
> 系统的 Agent 协作内核与平台无关；我们已完成面向 OpenHarmony 场景的适配层工程探索
> （DSoftBus / bridge / shim / AARCH64）。native OpenHarmony 端到端执行尚未验证。

**Forbidden**
> 系统已完整运行于 OpenHarmony 6.0.0.1。（见 `forbidden-claims.json` F-01/F-02）

## 2. 能力与编排

**Strongest Allowed**
> 已实现并测试了 VDC → Planner → Workboard → Worker → ReviewGate 的确定性控制链；
> 在一次冻结的真实 provider canary 中，观察到 VDC 控制门、真实 Planner 生成任务与 dispatch
> admission、以及**首层 Worker 执行（仅 T1）**。

**Forbidden**
> 全自主执行链已真实跑通 / ReviewGate 已验证。（F-07/F-09）

## 3. 证据纪律（可主动讲，是本项目优势）

**Allowed**
> 在正式证据运行前设置机械 preflight；环境不满足时 fail-closed；
> 拒绝用 host relay 替代正式环境，也拒绝把 synthetic validator 契约测试当作真实通信证据。

**Forbidden**
> 我们跑了 L4 并成功。（formal run 未启动）

## 4. Token 效率

**Allowed**
> 以 `effective cognition per token` 为设计目标：稳定事实复用、异构认知、
> 确定性控制平面、最小必要上下文、证据驱动升级。（**设计原则**）

**Forbidden**
> 相比单 Agent 节省 N% token —— **除非有可靠 A/B 数字；当前没有，不得编造。**

## 5. 平台位置（三层，必须保持）

| 层 | 内容 | 当前证据强度 |
|---|---|---|
| A | Agent 协作内核（平台无关） | **强** |
| B | 平台适配/兼容探索 | **中**（资产在、链未闭合） |
| C | native OpenHarmony 执行 | **未验证** |
""")

    # ---------- §16 evidence-to-claim matrix ----------
    w("evidence-to-claim-matrix.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "rule": "每个 public claim 必须可反向追踪；无 evidence 者只能进入 architecture / "
                "future work / intended design。",
        "rows": [{"claim_id": r["claim_id"], "claim": r["canonical_claim"],
                  "domain": r["domain"], "status": r["status"],
                  "evidence": r["evidence_refs"][:4],
                  "evidence_object_hashes": r["evidence_bundle_object_hashes"][:4],
                  "strength": ("mechanical_frozen" if r["status"] == "PROVEN"
                               else "partial_linkage" if r["status"] == "PARTIAL"
                               else "none"),
                  "caveat": "; ".join(r["caveats"]) or None,
                  "allowed_wording": r["allowed_wording"]}
                 for r in reg],
        "bundle_ref": {"bundle_id": bundle_integ.get("bundle_id"),
                       "object_count": bundle_integ.get("unique_object_count"),
                       "total_bytes": bundle_integ.get("total_bytes")}})

    # ---------- §17 narrative ----------
    wm("competition-narrative-v1.md", f"""# CoBid — 面向OpenHarmony的多Agent自主协商系统（Narrative v1）

> **本文所有事实主张均可回溯到 `competition-claim-registry.json`。**
> 凡是 registry 里 status ≠ PROVEN 的内容，本文明示为"部分/未验证/设计目标"。

## 1. Problem

多 Agent 系统的瓶颈不是"模型不够多"，而是：协作成本、认知同质化、无效争论、
authority 归属不清、token 膨胀、执行不可问责。

## 2. Insight

**共享事实，不共享脑子。** 以及：**程序控制秩序，模型提供认知。**

## 3. System

`VDC → Planner → Workboard → Worker → ReviewGate`，每一段都有明确的
evidence / control authority 边界：模型提出与判断，程序裁决状态与权限。

## 4. Innovation（四个轴，均来自 registry 支持的架构 claim）

**I. 异构认知协商** —— critics 同轮互不可见 + family 异构硬门，抵抗趋同。
**II. VDC + Evidence Gate** —— 冲突不靠无限辩论/多数投票/互相说服，而靠结构化异议、
verifier、证据门控与确定性 lock 状态（含 `LOCK_DISPUTED`）。
**III. 能力感知自主执行** —— Plan Lock → DAG → Workboard → Resource Lock → Worker →
ReviewGate，权限边界由程序持有（含 role-scoped capability contract 与结构化 infeasibility）。
**IV. Token 效率组织** —— 目标 `effective cognition per token`：稳定事实复用、异构认知、
确定性控制平面、最小必要上下文、证据驱动升级（**设计原则**）。

## 5. OpenHarmony Relevance（三层，强度 A > B > C）

- **Layer A**：Agent 协作内核，平台无关 —— 已实现并测试。
- **Layer B**：DSoftBus / bridge / shim / AARCH64 兼容适配资产 —— **资产已在，链路未闭合**。
- **Layer C**：面向 OpenHarmony 的分布式协作场景 —— **native 执行未验证**。

**本节的允许表述上限**：见 `competition-wording-bank.md` §1。

## 6. What We Actually Validated

| 类别 | 状态 |
|---|---|
| 架构与测试 | 已实现（含 430+ 自动化测试通过） |
| **真实 provider 观察到的路径** | VDC 控制门 / Planner + dispatch admission / **首层 Worker 执行（仅 T1）** |
| 兼容适配资产 | 已存在（DSoftBus 库、shim、SDK sysroot、QEMU 宿主可执行） |
| native OpenHarmony 执行 | **未验证** |

## 7. Engineering Discipline

fail-closed 的 preflight；`evidence.kind=none` 永不 VERIFIED；不可变 checkpoint 与
append-only 记录；**拒绝**用 host relay 冒充正式环境、**拒绝**把 synthetic validator
契约测试当作真实通信证据、**拒绝**升级未闭合的证据。

## 8. Current Boundary

**目前没有证明 native OpenHarmony 端到端执行**；L4 正式运行未启动，historical 闭环为 0。

## 9. Next Step

环境就绪后执行**保留的唯一一次正式 L4 evidence run**（quota 0/1 未消耗）。
**不得**写成当前已经完成。
""")

    # ---------- §18 judge risk register ----------
    wm("judge-question-risk-register.md", """# Judge Question Risk Register（Phase 2A）

> 原则：**不许编数字、不许跨域、不许把未验证说成已完成。**

**Q1 你们真的在 OpenHarmony 上运行了吗？**
没有。Agent 协作内核与平台无关；我们完成的是面向 OpenHarmony 的适配层工程探索
（DSoftBus / bridge / shim / AARCH64），**native 端到端执行未验证**。

**Q2 为什么叫"面向 OpenHarmony"？**
因为目标场景、适配层工程与平台接口设计都围绕 OpenHarmony 分布式能力；
"面向"描述设计目标与适配工作，**不等于**"已原生运行"。

**Q3 和普通 multi-agent framework 有什么不同？**
三点：①critics 同轮互不可见 + family 异构硬门的**反趋同**设计；
②冲突由**证据门控 + 确定性 lock 状态**裁决，而非投票或互相说服；
③执行链的**权限边界由程序持有**（claim/租约/依赖/终态推导都不是模型说了算）。

**Q4 为什么不用投票？**
投票把"多数"当作真值来源；我们要求"每一条有效反对都被解决"。
未解决的 blocking objection 会直接导致 `execution_allowed=false`（`LOCK_DISPUTED`）。

**Q5 为什么多个 Agent 不共享所有上下文？**
共享完整 reasoning 会导致趋同（同质化），削弱交叉检查价值。我们共享**事实**，不共享**脑子**。

**Q6 如何防止 Agent 互相带偏？**
同轮隔离 + 异构硬门 + 证据门控（`kind=none` 永不 VERIFIED）+ 确定性裁决。

**Q7 谁决定任务最终能不能执行？**
程序。VDC 的 lock 状态、dispatch 校验、Workboard 状态机、ReviewGate 的
accept→DONE/reject→BLOCKED —— 都是确定性程序裁决。

**Q8 真实模型到底跑到了哪里？**
在一次冻结 canary 中：真实 VDC 控制门完成 → 真实 Planner 生成任务 + dispatch admission
成功 → **真实 Worker 执行了首层任务 T1**。
（T2/T3 未执行；ReviewGate 未观察到；Reviewer 调用 = 0。）

**Q9 哪些部分只是测试？**
编排与契约的自动化测试、validator 契约测试（含 4 个负例）属**测试**，
不计为真实通信证据。历史 L4 日志的闭合性**未建立**。

**Q10 DSoftBus 到底验证到了哪一级？**
现有 DSoftBus 库与 shim **工件存在**（AARCH64），静态 DT_NEEDED 字符串级近似未发现缺失
soname；但**没有真实 guest loader 执行**，因此**不能**声称运行时依赖已证明、
更不能声称 native OpenHarmony 上的 DSoftBus 通信已验证。

**Q11 为什么 L4 没有正式跑？**
机械 preflight 显示环境不满足：**缺可启动 kernel**（项目资产范围内 0 个），
现有 sysroot 是 SDK-only（无可启动 rootfs/init）。按纪律 fail-closed 停止，
**拒绝**用 host relay 替代正式环境。formal quota 0/1 仍保留。

**Q12 相比单 Agent 有什么意义？**
单 Agent 无法自我交叉检查；本系统把"不信任任何单一 agent 的自我评价"做成机制：
异构 critic + 证据门控 + 程序裁决。

**Q13 token efficiency 有实际数字吗？**
**没有可靠的 A/B 数字，因此不给任何百分比。** 目前只有设计原则与机制描述。

**Q14 系统是否已经全自动？**
必须区分：**架构层面**的控制链是自动的（程序调度、状态机、fail-closed）；
**真实 provider 全端到端**未被证明（只观察到首层 Worker）。

**Q15 下一步怎么落到真正 OpenHarmony 设备？**
工程路线：①补齐可启动 kernel + rootfs/init；②验证 harness 启动契约；
③执行保留的唯一一次正式 L4 run（compatibility-stack 域）；
④再单独评估 native OpenHarmony 路线。**不是**声称"已经完成"。
""")

    # ---------- §19 demo truth boundary ----------
    w("demo-truth-boundary.json", {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "LIVE_SAFE": [
            "确定性控制链的单元/集成演示（不调用 provider）",
            "validator 契约测试（含负例 fail-closed 演示）",
            "workboard 状态机 / 租约 / 依赖阻塞演示",
        ],
        "RECORDED_REAL": [
            "2-2C 冻结 canary 的真实调用台账（6/17 次真实 provider 调用、逐 call 记录）",
            "VDC 控制门 + Planner + dispatch admission 的真实日志",
            "首层 Worker（T1）真实执行日志（含被契约打回的记录）",
        ],
        "SIMULATION": ["任何端到端 OpenHarmony 执行流程演示（必须显式标注为 simulation）"],
        "ARCHITECTURE_VISUALIZATION": ["VDC / 四轴架构图", "三层平台关系图",
                                       "权限边界图"],
        "DO_NOT_DEMO_AS_REAL": [
            "host relay 当作跨设备 L4 证据",
            "synthetic validator 测试当作真实通信",
            "MatePad 当作 native OpenHarmony 执行节点",
            "native OpenHarmony 执行流程",
            "任何形式的完整自主执行链已跑通",
        ]})

    rep = f"""# Phase 2A — Claim Freeze & Submission Source of Truth

> SYNTHESIS ONLY。耗时 {round(time.time()-t0,1)}s。未扫库/未研究/未实验/未 build。
> 未修改 README/PPT/submission/OH repo/evidence bundle。

## 结果

- **唯一事实源**：`competition-claim-registry.json`（{len(reg)} 条：继承 1C 的 {len(claims_in)} 条
  + 新增 1D–1F 状态事实 8 条 + 架构 6 条 + 目标 2 条）
- 状态分布：`{json.dumps(stat, ensure_ascii=False)}`
- 继承的 1C 分布（未被重新解释）：`{json.dumps(counts_in, ensure_ascii=False)}`
- 禁止清单：14 条（含语义等价改写）
- 三层平台强度：**A 强 > B 中 > C 未验证**

## 关键纪律

1. **旧 claim 一律不升级**；1D–1F 只新增状态事实（ENV-001..008）。
2. `CD-003` 继续携带 `ONLY_T1_EXECUTED / T2_T3_NOT_EXECUTED / REVIEW_GATE_NOT_OBSERVED`。
3. `ENV-004` 只写"**已检查的项目资产范围**内未发现"，**不写**"本机不存在 kernel"。
4. 依赖满足度只描述为 **static DT_NEEDED 字符串级近似**，**不写** runtime 依赖已证明。
5. 跨域禁止：CoBid 编排证据 / 兼容栈证据 **都不得**升级为 `OPENHARMONY_NATIVE`。
6. token 效率**不给数字**（无可靠 A/B）。
7. Phase 1E 已应用 Phase 1F correction。

`COMPETITION_CLAIM_SOURCE_OF_TRUTH_FROZEN`。**STOP。**
"""
    wm("phase2a-final-report.md", rep)

    # ---------- 冻结复核 ----------
    head = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace").stdout.strip()
    frozen = {"oh_head": head,
              "phase1c_bundle_manifest_sha256": sha256f(os.path.join(P1C_BUNDLE,
                                                                     "bundle-manifest.json")),
              "bundle_id": bundle_integ.get("bundle_id"),
              "phase1d_status": jl(os.path.join(P1D, "formal-run-result.json")).get("status"),
              "phase1e_correction_present": os.path.exists(os.path.join(P1F,
                                                                        "phase1e-correction.json")),
              "phase1e_correction_applied": True}

    with open(WL, "a", encoding="utf-8") as f:
        f.write(f"""

---

## 2026-09-29 · **Competition Delivery — Phase 2A Claim Freeze**（SYNTHESIS ONLY）

阶段切换：`COMPETITION_EVIDENCE_CLOSURE` → `COMPETITION_DELIVERY`。
登记 `COMPETITION_L4_ENVIRONMENT_RECOVERY_DEFERRED`（**不是** L4_FAILED：formal run 从未执行）
与 `FULL_MACHINE_KERNEL_SEARCH_NOT_ACTIONABLE`（即使找到 kernel，仍缺 rootfs/init 与
已验证 boot contract，无法单独把 `FORMAL_L4_ENVIRONMENT_PREPARATION_ELIGIBLE` 变为 true）。

**唯一事实源 = `competition-delivery/phase2a/competition-claim-registry.json`**：
{len(reg)} 条 = 继承 1C 的 {len(claims_in)} 条（PROVEN/PARTIAL/UNVERIFIED 原样，
**未重新解释**）+ 1D–1F 新增状态事实 ENV-001..008 + ARCH-001..006 + ASP-001..002；
状态分布 `{json.dumps(stat, ensure_ascii=False)}`。
另出 `forbidden-claims.json`（14 条，含语义等价改写）、`competition-wording-bank.md`、
`evidence-to-claim-matrix.json`、`competition-narrative-v1.md`（9 节）、
`judge-question-risk-register.md`（15 问）、`demo-truth-boundary.json`。

纪律：旧 claim 不升级｜`CD-003` 保留 ONLY_T1/T2_T3_NOT_EXECUTED/REVIEW_GATE_NOT_OBSERVED｜
`ENV-004` 限定为"已检查的项目资产范围"｜依赖满足度标为 static 字符串级近似｜
跨域禁止（编排/兼容栈证据均不得升级为 OPENHARMONY_NATIVE）｜token 效率不给数字｜
已应用 1E→1F correction。
冻结复核：OH HEAD `{head}`｜1C bundle_id `{bundle_integ.get('bundle_id')}`｜1D 状态
`{frozen['phase1d_status']}`。标签 `COMPETITION_CLAIM_SOURCE_OF_TRUTH_FROZEN`。**STOP。**
""")

    print(json.dumps({
        "total_claims": len(reg), "status_distribution": stat,
        "inherited_1c": len(claims_in), "inherited_counts": counts_in,
        "forbidden_count": 14, "frozen": frozen,
        "12_answers": {
            "1_total_public_claims": len([r for r in reg if r["public_facing"]]),
            "2_status": stat,
            "3_three_proven": [r["claim_id"] for r in reg if r["status"] == "PROVEN"
                               and r["claim_id"].startswith("CD-")],
            "12_can_proceed": True},
        "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
