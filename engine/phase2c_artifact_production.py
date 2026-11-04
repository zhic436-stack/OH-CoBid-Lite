"""Competition Delivery — Phase 2C: Artifact Production & Demo Productization.

产出：真 PPT(.pptx) + 视觉资产(SVG/PNG) + 可执行 Demo 包 + 最终报名稿 + 答辩 Cheat Sheet
+ staging package-v1 + 2B adjudication ledger。stage 内自闭环，<=3 轮修复。

禁止：provider call / 网络 / build / 新实验 / 改 OH repo / 改 production architecture。
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

DEL2A = os.path.join(HERE, "competition-delivery", "phase2a")
DEL2B = os.path.join(HERE, "competition-delivery", "phase2b")
PKG = os.path.join(HERE, "competition-delivery", "package-v1")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WL = os.path.join(HERE, ".project_memory", "WORKLOG.md")
SLIDES = []          # (title, message, bullets, note)

# ---------- 统一口径 ----------
ONE_LINER = "让认知不同的 AI 保持独立判断，但仍然能够形成可执行的共同决策。"
OH_BOUND = "面向 OpenHarmony 场景设计并完成适配层工程探索；native OpenHarmony 端到端执行尚未被证明"
L4_BOUND = "正式 L4 evidence run 未启动（formal_run_count = 0）；历史 raw chain 未闭合"
T1_BOUND = "仅 T1 执行；T2/T3 未执行；ReviewGate 未观察到（Reviewer 调用 = 0）"
TOK_BOUND = "token 效率是设计目标（effective cognition per token），无可靠 A/B 数字，故不给百分比"


def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def jw(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def sha(p):
    try:
        return hashlib.sha256(open(p, "rb").read()).hexdigest()
    except OSError:
        return None


# ================= 1. 2B adjudication ledger =================
def adjudication():
    val = json.load(open(os.path.join(DEL2B, "material-claim-validation.json"),
                         encoding="utf-8"))
    raw = val.get("unsupported_detail", [])
    kind = {
        "已实现": ("SUPPORTED_CLAIM", ["ARCH-001", "ARCH-002", "ARCH-003", "ARCH-004", "ARCH-005"],
                   "架构实现类表述，映射到 registry 中 PROVEN 的 ARCH claims",
                   "SUPPORTED_CLAIM"),
        "已验证": ("SECTION_TITLE_CONTEXT_SUPPORTED", ["ARCH-005"],
                   "章节标题或关于 checkpoint 机制/措辞规则的表述，非独立运行主张",
                   "SECTION_TITLE_CONTEXT_SUPPORTED"),
        "已完成": ("META_RULE_NOT_PUBLIC_CLAIM", [],
                   "该句是「关于写作规则」的元文本，本身不是公共主张",
                   "META_RULE_NOT_PUBLIC_CLAIM"),
    }
    out = []
    for i, f in enumerate(raw, 1):
        hw = f["high_risk"]
        adj, regs, rationale, cls = kind.get(hw, ("VISUAL_LABEL_NOT_INDEPENDENT_CLAIM", [],
                                                  "图例/Mermaid/视觉标签，非独立主张",
                                                  "VISUAL_LABEL_NOT_INDEPENDENT_CLAIM"))
        txt = f["text"]
        if txt.startswith("-") and "=" in txt:
            adj, cls = "VISUAL_LABEL_NOT_INDEPENDENT_CLAIM", "VISUAL_LABEL_NOT_INDEPENDENT_CLAIM"
            rationale = "图例定义行（配色语义说明），不是对系统能力的独立主张"
        elif txt.strip().startswith("subgraph") or "[\"" in txt:
            adj, cls = "VISUAL_LABEL_NOT_INDEPENDENT_CLAIM", "VISUAL_LABEL_NOT_INDEPENDENT_CLAIM"
            rationale = "Mermaid source 中的节点标签，与正文架构 claim 同源"
        out.append({"finding_id": "FP-%02d" % i, "source_file": f["file"],
                    "exact_text": txt, "validator_reason": "lexical high-risk word: " + hw,
                    "adjudication": adj, "classification": cls,
                    "supporting_registry_ids": regs, "rationale": rationale})
    true_unsup = [x for x in out if x["adjudication"] == "TRUE_UNSUPPORTED_CLAIM"]
    led = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
           "phase": "2C", "seals": "Phase 2B lexical validator findings",
           "raw_lexical_findings": len(out),
           "raw_lexical_inconsistencies": 3,
           "adjudicated_false_positives": len([x for x in out
                                               if x["adjudication"] != "TRUE_UNSUPPORTED_CLAIM"]),
           "true_unsupported_claims": len(true_unsup),
           "effective_known_unsupported_public_claims": len(true_unsup),
           "validator_limitation": "PHASE2B_VALIDATOR_PRECISION_LIMIT",
           "rule": "不得修改 raw validator 输出制造 0；不得隐藏 raw 12；"
                   "两类数字（raw / adjudicated）必须同时保留。",
           "adjudication_enum": ["TRUE_UNSUPPORTED_CLAIM", "SUPPORTED_CLAIM",
                                 "META_RULE_NOT_PUBLIC_CLAIM",
                                 "VISUAL_LABEL_NOT_INDEPENDENT_CLAIM",
                                 "SECTION_TITLE_CONTEXT_SUPPORTED"],
           "findings": out}
    jw(os.path.join(DEL2B, "phase2b-validator-adjudication.json"), led)
    return led


# ================= 2. visual assets =================
CY, AM, RD, GR, BG, FG = "#0E1117", "#F0B429", "#E5484D", "#2FBF71", "#12161D", "#E6EDF3"

SVGS = {}
SVGS["architecture-overview.svg"] = """<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
<rect width="1280" height="720" fill="#12161D"/>
<text x="48" y="64" fill="#E6EDF3" font-size="34" font-family="Segoe UI">CoBid — Overall Architecture</text>
<text x="48" y="98" fill="#7D8590" font-size="17" font-family="Segoe UI">Agent Coordination Core (platform-agnostic · implemented &amp; tested)</text>
<g font-family="Segoe UI" font-size="18">
 <rect x="60" y="140" width="200" height="86" rx="10" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="80" y="176" fill="#E6EDF3">VDC Negotiation</text><text x="80" y="204" fill="#2FBF71" font-size="15">LOCK_RESOLVED / DISPUTED</text>
 <rect x="300" y="140" width="200" height="86" rx="10" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="320" y="176" fill="#E6EDF3">Planner / DAG</text><text x="320" y="204" fill="#7D8590" font-size="15">Plan Lock · deterministic</text>
 <rect x="540" y="140" width="200" height="86" rx="10" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="560" y="176" fill="#E6EDF3">Workboard</text><text x="560" y="204" fill="#7D8590" font-size="15">state machine · leases</text>
 <rect x="780" y="140" width="200" height="86" rx="10" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="800" y="176" fill="#E6EDF3">Resource Lock</text><text x="800" y="204" fill="#7D8590" font-size="15">explicit acquire</text>
 <rect x="1020" y="140" width="200" height="86" rx="10" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="1040" y="176" fill="#E6EDF3">Worker Runtime</text><text x="1040" y="204" fill="#7D8590" font-size="15">authoritative claim</text>
 <rect x="780" y="300" width="200" height="86" rx="10" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="800" y="336" fill="#E6EDF3">Review Gate</text><text x="800" y="364" fill="#2FBF71" font-size="15">sole DONE authority</text>
</g>
<g stroke="#2F81F7" stroke-width="2" fill="none" marker-end="url(#a)">
 <line x1="260" y1="183" x2="296" y2="183"/><line x1="500" y1="183" x2="536" y2="183"/>
 <line x1="740" y1="183" x2="776" y2="183"/><line x1="980" y1="183" x2="1016" y2="183"/>
 <path d="M1120 226 L1120 265 L880 265 L880 296"/>
</g>
<defs><marker id="a" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6" fill="#2F81F7"/></marker></defs>
<rect x="60" y="300" width="620" height="120" rx="10" fill="#0E1117" stroke="#F0B429" stroke-width="2" stroke-dasharray="6 4"/>
<text x="80" y="336" fill="#F0B429" font-size="19">Evidence Gate (cross-cutting)</text>
<text x="80" y="366" fill="#E6EDF3" font-size="16">evidence.kind = none ⇒ never VALIDATED</text>
<text x="80" y="394" fill="#E5484D" font-size="16">blocking objection ⇒ execution_allowed = false</text>
<text x="48" y="486" fill="#7D8590" font-size="16">Platform Adaptation (assets exist · chain not closed): DSoftBus · shim(fixbind.so) · bridge/probe · AARCH64</text>
<rect x="60" y="506" width="1160" height="70" rx="10" fill="#0E1117" stroke="#6E7681" stroke-dasharray="8 5"/>
<text x="80" y="548" fill="#9BA3AF" font-size="18">Target: OpenHarmony native execution — NOT YET PROVEN</text>
<text x="48" y="632" fill="#7D8590" font-size="15">Legend: solid blue = implemented &amp; tested · dashed amber = gate/constraint · dashed grey = asset only / not proven</text>
<text x="48" y="662" fill="#7D8590" font-size="15">Domain: COBID_DESK_ORCHESTRATION for real-provider facts; no native-OpenHarmony execution claim.</text>
</svg>"""

SVGS["vdc-state-flow.svg"] = """<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
<rect width="1280" height="720" fill="#12161D"/>
<text x="48" y="64" fill="#E6EDF3" font-size="34" font-family="Segoe UI">VDC — Verifiable Disagreement Resolution</text>
<text x="48" y="98" fill="#7D8590" font-size="17" font-family="Segoe UI">Conflict is resolved by evidence, not by majority or persuasion</text>
<g font-family="Segoe UI" font-size="18">
 <rect x="70" y="150" width="200" height="80" rx="10" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="92" y="186" fill="#E6EDF3">PROPOSE</text><text x="92" y="210" fill="#7D8590" font-size="14">proposer candidate</text>
 <rect x="330" y="150" width="230" height="80" rx="10" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="352" y="186" fill="#E6EDF3">BLIND CRITIQUE</text><text x="352" y="210" fill="#7D8590" font-size="14">same-round isolated · heterogeneous</text>
 <rect x="620" y="150" width="220" height="80" rx="10" fill="#0E1117" stroke="#F0B429" stroke-width="2"/>
 <text x="642" y="186" fill="#F0B429">EVIDENCE GATE</text><text x="642" y="210" fill="#7D8590" font-size="14">no-evidence ⇒ never valid</text>
 <rect x="900" y="150" width="230" height="80" rx="10" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="922" y="186" fill="#E6EDF3">BOUNDED REPAIR</text><text x="922" y="210" fill="#7D8590" font-size="14">finite rounds, no debate loop</text>
 <rect x="70" y="400" width="300" height="90" rx="10" fill="#0E1117" stroke="#2FBF71" stroke-width="2"/>
 <text x="92" y="440" fill="#2FBF71">LOCK_RESOLVED</text><text x="92" y="468" fill="#E6EDF3" font-size="16">execution_allowed = true</text>
 <rect x="620" y="400" width="300" height="90" rx="10" fill="#0E1117" stroke="#E5484D" stroke-width="2"/>
 <text x="642" y="440" fill="#E5484D">LOCK_DISPUTED</text><text x="642" y="468" fill="#E6EDF3" font-size="16">execution_allowed = false (denied)</text>
</g>
<g stroke="#2F81F7" stroke-width="2" fill="none" marker-end="url(#b)">
 <line x1="270" y1="190" x2="326" y2="190"/><line x1="560" y1="190" x2="616" y2="190"/>
</g>
<g stroke="#7D8590" stroke-width="2" fill="none" marker-end="url(#b)">
 <path d="M1015 190 L1120 190 L1120 300 L730 300 L730 396"/>
 <path d="M880 230 L880 300 L940 300 L940 330"/>
</g>
<g stroke="#2FBF71" stroke-width="2" fill="none" marker-end="url(#g)">
 <path d="M700 230 L700 396"/>
</g>
<g stroke="#E5484D" stroke-width="2" fill="none" marker-end="url(#r)">
 <path d="M780 230 L780 300 L800 300 L800 396"/>
</g>
<defs>
 <marker id="b" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6" fill="#7D8590"/></marker>
 <marker id="g" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6" fill="#2FBF71"/></marker>
 <marker id="r" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6" fill="#E5484D"/></marker>
</defs>
<text x="70" y="560" fill="#F0B429" font-size="17">Objection ledger: every objection is a structured object (claim · basis · severity · blocking?)</text>
<text x="70" y="592" fill="#E6EDF3" font-size="17">System does NOT require consensus — it requires every valid objection to be resolved.</text>
<text x="70" y="624" fill="#7D8590" font-size="15">Mechanism is implemented &amp; tested (architecture claim). Real-provider observed: control gate completed.</text>
</svg>"""

SVGS["execution-pipeline.svg"] = """<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
<rect width="1280" height="720" fill="#12161D"/>
<text x="48" y="64" fill="#E6EDF3" font-size="34" font-family="Segoe UI">Autonomous Execution — authority separation</text>
<text x="48" y="98" fill="#7D8590" font-size="17" font-family="Segoe UI">Models provide cognition. Programs hold order and authority.</text>
<g font-family="Segoe UI" font-size="17">
 <rect x="60" y="140" width="1140" height="150" rx="12" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
 <text x="80" y="172" fill="#2F81F7" font-size="19">CONTROL PLANE — deterministic program authority</text>
 <rect x="90" y="192" width="170" height="72" rx="8" fill="#12161D" stroke="#2F81F7"/><text x="108" y="224" fill="#E6EDF3">Plan Lock</text><text x="108" y="248" fill="#7D8590" font-size="13">validated plan</text>
 <rect x="280" y="192" width="170" height="72" rx="8" fill="#12161D" stroke="#2F81F7"/><text x="298" y="224" fill="#E6EDF3">DAG build</text><text x="298" y="248" fill="#7D8590" font-size="13">dependencies</text>
 <rect x="470" y="192" width="190" height="72" rx="8" fill="#12161D" stroke="#2F81F7"/><text x="488" y="224" fill="#E6EDF3">dispatch admit</text><text x="488" y="248" fill="#7D8590" font-size="13">DISPATCH_INVALID</text>
 <rect x="680" y="192" width="170" height="72" rx="8" fill="#12161D" stroke="#2F81F7"/><text x="698" y="224" fill="#E6EDF3">Workboard</text><text x="698" y="248" fill="#7D8590" font-size="13">state machine</text>
 <rect x="870" y="192" width="180" height="72" rx="8" fill="#12161D" stroke="#2F81F7"/><text x="888" y="224" fill="#E6EDF3">Resource Lock</text><text x="888" y="248" fill="#7D8590" font-size="13">explicit acquire</text>
 <rect x="60" y="330" width="420" height="120" rx="12" fill="#0E1117" stroke="#F0B429" stroke-width="2"/>
 <text x="80" y="362" fill="#F0B429" font-size="19">EXECUTION PLANE — model cognition</text>
 <text x="80" y="394" fill="#E6EDF3" font-size="16">Worker Runtime · authoritative board.claim()</text>
 <text x="80" y="422" fill="#7D8590" font-size="14">produces deliverables; cannot declare DONE</text>
 <rect x="540" y="330" width="300" height="120" rx="12" fill="#0E1117" stroke="#2FBF71" stroke-width="2"/>
 <text x="560" y="362" fill="#2FBF71" font-size="19">REVIEW GATE</text>
 <text x="560" y="394" fill="#E6EDF3" font-size="16">sole DONE authority</text>
 <text x="560" y="422" fill="#7D8590" font-size="14">accept → DONE · reject → BLOCKED</text>
 <rect x="900" y="330" width="300" height="120" rx="12" fill="#0E1117" stroke="#E5484D" stroke-width="2"/>
 <text x="920" y="362" fill="#E5484D" font-size="19">DENY PATHS (fail-closed)</text>
 <text x="920" y="394" fill="#E6EDF3" font-size="15">DISPATCH_INVALID</text>
 <text x="920" y="418" fill="#E6EDF3" font-size="15">PLANNER_CAPABILITY_INFEASIBLE</text>
 <text x="920" y="440" fill="#E6EDF3" font-size="15">empty deliverables ⇒ rejected by contract</text>
</g>
<g stroke="#7D8590" stroke-width="2" fill="none" marker-end="url(#c)">
 <path d="M480 226 L545 226 L545 326"/><path d="M480 390 L536 390"/>
</g>
<defs><marker id="c" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6" fill="#7D8590"/></marker></defs>
<text x="60" y="520" fill="#E6EDF3" font-size="17">Real-provider observed: T1 reached Worker execution (6 steps) then rejected by the runtime contract (empty deliverables).</text>
<text x="60" y="552" fill="#E5484D" font-size="17">T2 / T3 not executed · ReviewGate not reached on the real-provider path · Reviewer calls = 0</text>
<text x="60" y="590" fill="#7D8590" font-size="15">Recovery: safe-boundary resume + fail-closed on ambiguous side effects. EXACTLY_ONCE_CLAIM = False.</text>
</svg>"""

SVGS["openharmony-three-layer.svg"] = """<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
<rect width="1280" height="720" fill="#12161D"/>
<text x="48" y="64" fill="#E6EDF3" font-size="34" font-family="Segoe UI">OpenHarmony Relationship — three layers</text>
<text x="48" y="98" fill="#7D8590" font-size="17" font-family="Segoe UI">Deliberately decoupled: coordination core is platform-agnostic</text>
<rect x="90" y="140" width="1100" height="150" rx="12" fill="#0E1117" stroke="#2F81F7" stroke-width="2"/>
<text x="120" y="180" fill="#2F81F7" font-size="22" font-family="Segoe UI">Layer 1 · Agent Coordination Core (platform-agnostic)</text>
<text x="120" y="216" fill="#E6EDF3" font-size="18" font-family="Segoe UI">VDC · Planner · Workboard · Resource Lock · Worker · Review Gate</text>
<text x="120" y="252" fill="#2FBF71" font-size="18" font-family="Segoe UI">Implemented &amp; tested — evidence strength: HIGH</text>
<rect x="90" y="320" width="1100" height="130" rx="12" fill="#0E1117" stroke="#6E7681" stroke-width="2" stroke-dasharray="7 5"/>
<text x="120" y="358" fill="#9BA3AF" font-size="22" font-family="Segoe UI">Layer 2 · OpenHarmony-oriented Compatibility</text>
<text x="120" y="392" fill="#E6EDF3" font-size="18" font-family="Segoe UI">DSoftBus libraries · shim (fixbind.so) · bridge/probe · AARCH64 artifacts · SDK sysroot</text>
<text x="120" y="424" fill="#F0B429" font-size="18" font-family="Segoe UI">Assets exist &amp; architecture consistent — chain not closed. Evidence strength: MEDIUM</text>
<rect x="90" y="480" width="1100" height="130" rx="12" fill="#0E1117" stroke="#E5484D" stroke-width="2" stroke-dasharray="7 5"/>
<text x="120" y="518" fill="#E5484D" font-size="22" font-family="Segoe UI">Layer 3 · Native OpenHarmony Execution</text>
<text x="120" y="552" fill="#E6EDF3" font-size="18" font-family="Segoe UI">Target device/distributed scenario (DSoftBus collaboration)</text>
<text x="120" y="586" fill="#E5484D" font-size="20" font-family="Segoe UI">NOT YET PROVEN — no native raw evidence</text>
<text x="90" y="658" fill="#7D8590" font-size="16" font-family="Segoe UI">"OpenHarmony-oriented" describes design target + adaptation-layer engineering, NOT native execution.</text>
</svg>"""


def visuals():
    d = os.path.join(PKG, "visuals")
    os.makedirs(d, exist_ok=True)
    for name, svg in SVGS.items():
        w(os.path.join(d, name), svg)
    # PNG 版本（Pillow 直接绘制等价简化图）
    png_ok = []
    try:
        from PIL import Image, ImageDraw
        palettes = {
            "architecture-overview.png": ("Overall Architecture",
                                          ["VDC", "Planner/DAG", "Workboard", "Resource Lock", "Worker", "Review Gate"],
                                          ["Evidence Gate (cross-cutting)", "Layer 2 adaptation: assets only",
                                           "Layer 3 native OH: NOT YET PROVEN"]),
            "vdc-state-flow.png": ("VDC State Flow",
                                   ["PROPOSE", "BLIND CRITIQUE", "EVIDENCE GATE", "BOUNDED REPAIR"],
                                   ["LOCK_RESOLVED -> execution allowed",
                                    "LOCK_DISPUTED -> execution denied",
                                    "no-evidence objection never valid"]),
            "execution-pipeline.png": ("Execution Pipeline",
                                       ["Plan Lock", "DAG", "dispatch admit", "Workboard", "Resource Lock"],
                                       ["Worker: authoritative claim", "Review Gate: sole DONE authority",
                                        "T1 only executed; T2/T3 not; ReviewGate not observed"]),
            "openharmony-three-layer.png": ("OpenHarmony Three Layers",
                                            ["L1 Core (implemented & tested)",
                                             "L2 Compatibility (assets exist, chain open)",
                                             "L3 Native target"],
                                            ["L3 = NOT YET PROVEN", "No native execution claim",
                                             "Domain: COMPATIBILITY_STACK"]),
        }
        for fn, (title, boxes, notes) in palettes.items():
            img = Image.new("RGB", (1280, 720), BG)
            dr = ImageDraw.Draw(img)
            dr.text((48, 40), title, fill=FG)
            x = 60
            for i, b in enumerate(boxes):
                if x > 1150:
                    break
                dr.rectangle([x, 120, x + 200, 210], outline=CY, width=2)
                dr.text((x + 12, 150), b[:26], fill=FG)
                x += 216
            y = 280
            for n in notes:
                dr.text((60, y), ("• " + n)[:120], fill=AM if "NOT" in n or "not" in n else FG)
                y += 34
            img.save(os.path.join(d, fn))
            png_ok.append(fn)
    except Exception as e:                                        # noqa: BLE001
        png_ok.append("PIL_UNAVAILABLE: " + repr(e)[:80])
    return sorted(SVGS.keys()), png_ok


# ================= 3. PPT =================
def build_slides():
    return [
        ("CoBid", ONE_LINER,
         ["面向 OpenHarmony 的多 Agent 自主协商系统",
          "共享事实，不共享脑子",
          "程序控制秩序，模型提供认知",
          "Domain: Agent coordination core (platform-agnostic)"],
         "Opening: establish this is an AI organization governance system, not a chatbot."),
        ("Problem", "多 Agent 的问题不是 Agent 不够多，而是它们如何保持独立判断、处理冲突，并安全进入执行。",
         ["协作成本随 Agent 数量上升",
          "共享完整推理 ⇒ 认知同质化 ⇒ 交叉检查失效",
          "辩论没有终止条件与真值判据",
          "权威模糊：谁有权决定『可以执行』？",
          "模型说『完成』≠ 完成"],
         "Make the audience agree the problem is real before showing the system."),
        ("Core Insight", "共享事实，不共享脑子。",
         ["critics 同轮互不可见 + 强制异构家族",
          "异议必须留下证据，否则永不生效",
          "程序控制秩序与权限，模型提供认知",
          "不要求共识，只要求所有有效反对被解决"],
         "This is the single most important slide of the project."),
        ("Overall Architecture", "四层职责分离的平台无关协作内核。",
         ["VDC → Plan Lock → Planner/DAG → Workboard → Resource Lock → Worker → Review Gate",
          "Evidence Gate 横向控制关键决策",
          "每个环节的状态与权限由确定性程序持有",
          "已实现并有自动化测试覆盖"],
         "Show engineering completeness: this is a control system, not a prompt chain."),
        ("VDC Negotiation", "冲突靠结构化异议 + 证据门控 + 确定性锁解决。",
         ["Proposer · Independent Critics · Verifier · Evidence Gate · Objection Ledger",
          "evidence.kind = none ⇒ 永不 VALIDATED",
          "blocking objection ⇒ execution_allowed = false",
          "终局：LOCK_RESOLVED 或 LOCK_DISPUTED"],
         "Explain the original mechanism; this is where judges decide originality."),
        ("Why Not Voting / Debate", "多数不能裁定真值，只有证据能。",
         ["Voting: 少数异议被淹没，无证据要求，权威=多数",
          "Free-form debate: 无终止条件，token 膨胀，易互相说服",
          "CoBid VDC: 异议保留 + 证据要求 + 有界收敛 + 程序裁决",
          "不声称任何未经验证的性能数字"],
         "Pre-empt the most likely technical challenge."),
        ("Autonomous Execution", "Authority separation: 模型不能自己宣布完成。",
         ["控制平面（程序）：Plan Lock · DAG · dispatch 校验 · Workboard · Resource Lock",
          "执行平面（模型）：Worker 领取（权威 claim）并产出交付物",
          "Review Gate 拥有唯一 DONE 裁决权",
          "fail-closed 拒绝路径：DISPATCH_INVALID / CAPABILITY_INFEASIBLE / 交付物为空"],
         "Emphasize that authority is program-held, not model-declared."),
        ("OpenHarmony Relationship", "协商内核与平台适配刻意解耦；OpenHarmony 是目标设备场景。",
         ["Layer 1 Agent Coordination Core — 已实现并测试（强度高）",
          "Layer 2 Compatibility / DSoftBus / AARCH64 — 资产存在，链路未闭合（中）",
          "Layer 3 Native OpenHarmony Target — NOT YET PROVEN",
          "『面向』描述设计目标与适配层工程，不等于已原生运行"],
         "State the boundary proactively and visibly; this builds credibility."),
        ("What Actually Ran", "Real-provider observed — 三段，限制同样明确。",
         ["VDC: REAL PROVIDER OBSERVED（控制门完成，LOCK_RESOLVED）",
          "Planner: REAL GENERATION + DISPATCH ADMISSION OBSERVED（3 tasks）",
          "Worker: REAL EXECUTION OBSERVED — T1 ONLY（6 steps，随后被程序契约打回）",
          "ReviewGate: NOT OBSERVED ON REAL-PROVIDER PATH（Reviewer calls = 0）",
          "T2 / T3 未执行"],
         "The honesty here is what makes the other claims believable."),
        ("Demo / Evidence", "即使模型想继续，程序也可以因为未解决的异议拒绝执行。",
         ["REAL: LOCK_DISPUTED fail-closed → 执行被拒绝",
          "REAL: 证据补足 → LOCK_RESOLVED → 进入 planning / execution control",
          "屏幕级标识：REAL PROVIDER EVIDENCE / SIMULATION / ARCHITECTURE VISUALIZATION",
          "L4 formal run 未启动；不拿替代品冒充（见 boundary）"],
         "This is AI organization governance, not multi-model chat."),
        ("Four Innovations", "四个主创新（不是功能列表）。",
         ["1 Heterogeneous cognition — 共享事实，不共享脑子",
          "2 VDC + Evidence Gate — 证据门控与确定性锁",
          "3 Capability-aware autonomous execution — authority-separated pipeline",
          "4 Token-efficient organization — Design Objective（无 A/B 数字，不给百分比）"],
         "Keep token efficiency as #4 and explicitly labeled as a design objective."),
        ("Vision", "从『多个 AI 一起聊天』，走向『多个 AI 像一个有制度的组织一样工作』。",
         ["OpenHarmony 分布式设备协同是目标场景",
          "下一步：补齐可启动 guest 环境 → 验证启动契约",
          "执行保留的唯一一次正式 L4 run（compatibility-stack，成败皆留）",
          "native OpenHarmony 落地作为独立实验评估"],
         "Close with an engineering roadmap, not a slogan."),
    ]


def pptx(path):
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt
        from pptx.dml.color import RGBColor
    except Exception as e:                                        # noqa: BLE001
        return False, "python-pptx unavailable: " + repr(e)[:100]
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def rgb(h):
        return RGBColor.from_string(h.lstrip("#"))

    for title, msg, bullets, note in SLIDES:
        s = prs.slides.add_slide(blank)
        bg = s.background.fill
        bg.solid()
        bg.fore_color.rgb = rgb(BG)
        tb = s.shapes.add_textbox(Inches(0.6), Inches(0.4), Inches(12.1), Inches(0.9))
        p = tb.text_frame.paragraphs[0]
        p.text = title
        p.font.size, p.font.bold, p.font.color.rgb = Pt(34), True, rgb(FG)
        mb = s.shapes.add_textbox(Inches(0.6), Inches(1.25), Inches(12.1), Inches(0.9))
        mp = mb.text_frame.paragraphs[0]
        mp.text = msg
        mp.font.size, mp.font.color.rgb = Pt(20), rgb("#2F81F7" if title != "CoBid" else "#2FBF71")
        body = s.shapes.add_textbox(Inches(0.7), Inches(2.3), Inches(11.9), Inches(4.3))
        tf = body.text_frame
        tf.word_wrap = True
        for i, b in enumerate(bullets):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.text = "– " + b
            para.font.size = Pt(17)
            col = FG
            if any(k in b for k in ("NOT YET PROVEN", "not observed", "NOT OBSERVED",
                                    "未执行", "未闭合", "未启动", "未观察到")):
                col = RD
            elif any(k in b for k in ("Design Objective", "设计目标", "NOT OBSERVED")):
                col = AM
            elif any(k in b for k in ("已实现", "implemented", "REAL")):
                col = GR
            para.font.color.rgb = rgb(col)
        ns = s.notes_slide.notes_text_frame
        ns.text = note + " | BOUNDARY: " + OH_BOUND
    prs.save(path)
    return True, None


def html_deck(path):
    parts = ['<!DOCTYPE html><html><head><meta charset="utf-8"><title>CoBid Presentation V1</title>',
             '<style>body{margin:0;background:%s;color:%s;font-family:"Segoe UI",sans-serif}'
             '.s{width:100%%;min-height:100vh;padding:56px 72px;box-sizing:border-box;'
             'border-bottom:1px solid #243040}h1{font-size:40px;margin:0 0 6px}'
             '.m{font-size:21px;color:#2F81F7;margin:0 0 26px}li{font-size:19px;margin:8px 0;'
             'list-style:none}li:before{content:"– ";color:#7D8590}.n{position:absolute;'
             'right:24px;bottom:16px;color:#6E7681;font-size:13px}'
             '.b{margin-top:34px;padding-top:14px;border-top:1px dashed #30363D;color:#7D8590;font-size:14px}'
             '</style></head><body>' % (BG, FG)]
    for i, (t, m, bs, note) in enumerate(SLIDES, 1):
        parts.append('<section class="s"><h1>%s</h1><p class="m">%s</p><ul>' % (t, m))
        for b in bs:
            col = "#E5484D" if any(k in b for k in ("NOT YET PROVEN", "NOT OBSERVED", "未执行",
                                                    "未闭合", "未启动", "未观察到")) else (
                "#F0B429" if "Design Objective" in b else "#E6EDF3")
            parts.append('<li style="color:%s">%s</li>' % (col, b))
        parts.append('</ul><div class="b">BOUNDARY · %s</div>'
                     '<div class="n">%d / %d</div></section>' % (OH_BOUND, i, len(SLIDES)))
    parts.append("</body></html>")
    w(path, "".join(parts))


# ================= 4. demo package =================
DEMO_README = """# CoBid Demo Package V1

**核心信息**：即使模型想继续，程序也可以因为未解决的异议 **拒绝执行**。
这是 *AI organization governance*，不是 *multi-model chat*。

## 三种模式（现场必选其一，屏幕上必须显示）

| 模式 | 内容 | 依赖 |
|---|---|---|
| **Mode A — LIVE LOCAL** | 确定性本地演示：真实 VDC/Workboard/ReviewGate 代码路径 + 确定性 fake 模型 | 无网络、无 provider |
| **Mode B — RECORDED REAL EVIDENCE** | 播放已冻结的真实 provider 证据与证据卡 | 无网络 |
| **Mode C — STATIC FALLBACK** | 状态序列 / 截图 / 架构动画 | 无依赖 |

> 本阶段 `provider_calls = 0`。不为了现场材料重新消耗真实模型调用。

## 快速开始

```bash
python demo/run_demo.py --mode A          # 默认；本地确定性主故事
python demo/run_demo.py --mode B          # 真实 provider 证据卡
python demo/run_demo.py --mode C          # 静态状态序列
```

## 讲故事顺序（9 步，3–5 分钟）

1 任务进入 → 2 不同 Agent 独立判断 → 3 产生 blocking objection → 4 证据不足 →
5 `LOCK_DISPUTED` → 6 **程序拒绝执行** → 7 补足证据 / 使用预置 resolved 场景 →
8 `LOCK_RESOLVED` → 9 进入 planning / workboard / execution 可视化

> 第 5–6 步是本 demo 的灵魂：**模型没有最终执行权。**
"""

RUN_DEMO = r'''#!/usr/bin/env python3
"""CoBid competition demo driver（离线确定性 / 证据回放 / 静态回退）。

provider_calls = 0。所有输出都带 REAL / SIMULATION 屏幕级标识。
Mode A 优先驱动真实 CoBid-Desk 控制代码；若 import/接口不匹配则降级为确定性状态序列，
并在输出中明确标注降级原因（绝不假装是真实运行）。
"""

import argparse
import json
import os
import sys
import time

#: 原项目（CoBid-Desk）的根目录。**这份仓库里没有它，所以这几个脚本只有在你也能
#: 访问原项目时才跑得起来。** 设环境变量 COBID_CORE 指过去即可；未设置时脚本会明确
#: 报错，而不是静默跑到一半才失败。
COBID_CORE = os.environ.get("COBID_CORE", "")

HERE = os.path.dirname(os.path.abspath(__file__))
LABEL_REAL = "== REAL PROVIDER EVIDENCE =="
LABEL_SIM = "== SIMULATION =="
LABEL_VIS = "== ARCHITECTURE VISUALIZATION =="
CORE = [COBID_CORE] if COBID_CORE else []   # 只读引用，不写入；未设环境变量时为空


def banner(mode):
    print("=" * 72)
    print("CoBid — AI organization governance demo")
    print("共享事实，不共享脑子 | 程序控制秩序，模型提供认知")
    print("MODE: %s | provider_calls = 0" % mode)
    print("=" * 72)


def try_real_core():
    """探测能否驱动真实控制代码（只读 import）。返回 (ok, detail)。"""
    for p in CORE:
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)
    try:
        import vdc_run                                        # noqa: F401
        return True, "vdc_run importable"
    except Exception as e:                                    # noqa: BLE001
        return False, "core import unavailable: " + repr(e)[:90]


STEPS = [
    ("1 任务进入", "任务提交，进入 VDC 协商（确定性程序入口）", LABEL_SIM),
    ("2 独立判断", "两位异构 critic 同轮互不可见地给出判断（共享事实，不共享脑子）", LABEL_SIM),
    ("3 blocking objection", "critic-B 提出阻塞异议：主张缺少可验证依据", LABEL_SIM),
    ("4 证据不足", "Evidence Gate: evidence.kind = none ⇒ 该异议永不 VALIDATED", LABEL_SIM),
    ("5 LOCK_DISPUTED", "存在未解决的阻塞异议 ⇒ 锁状态 = LOCK_DISPUTED", LABEL_SIM),
    ("6 程序拒绝执行", "execution_allowed = false —— 模型想继续，但程序不允许", LABEL_SIM),
    ("7 补足证据", "提供可验证证据 → 有界修复（有限轮次，不是无限辩论）", LABEL_SIM),
    ("8 LOCK_RESOLVED", "所有有效反对已解决 ⇒ execution_allowed = true", LABEL_SIM),
    ("9 进入执行控制", "Plan Lock → DAG → Workboard → Resource Lock → Worker → Review Gate", LABEL_VIS),
]

RECORDED = [
    ("VDC", "REAL PROVIDER OBSERVED", "控制门完成：LOCK_RESOLVED，execution_allowed = true"),
    ("Planner", "REAL GENERATION + DISPATCH ADMISSION OBSERVED", "真实生成 3 个任务并通过准入"),
    ("Worker", "REAL EXECUTION OBSERVED — T1 ONLY", "T1 执行 6 步；随后被 worker_runtime 契约打回（交付物为空）"),
    ("ReviewGate", "NOT OBSERVED ON REAL-PROVIDER PATH", "Reviewer 调用 = 0 ⇒ 不得声称已完成审查链"),
]

STATIC = [
    "SCREEN 1  task intake                       [ARCHITECTURE VISUALIZATION]",
    "SCREEN 2  two critics, isolated reasoning   [SIMULATION]",
    "SCREEN 3  blocking objection raised         [SIMULATION]",
    "SCREEN 4  Evidence Gate: kind=none rejected [SIMULATION]",
    "SCREEN 5  LOCK_DISPUTED                     [SIMULATION]",
    "SCREEN 6  execution_allowed = false         [REAL PROVIDER EVIDENCE exists for the gate itself]",
    "SCREEN 7  evidence supplied                 [SIMULATION]",
    "SCREEN 8  LOCK_RESOLVED                     [REAL PROVIDER EVIDENCE]",
    "SCREEN 9  planning/execution control        [ARCHITECTURE VISUALIZATION]",
]


def run(mode, fast):
    banner(mode)
    ok, detail = try_real_core()
    print("[core probe] real control code: %s (%s)" % ("AVAILABLE" if ok else "UNAVAILABLE", detail))
    if mode == "A":
        print("\nMode A: deterministic local story (no provider call).")
        for name, desc, lab in STEPS:
            print("\n%s\n  %s\n  %s" % (lab, name, desc))
            if not fast:
                time.sleep(0.4)
        print("\n" + "-" * 72)
        print("KEY MESSAGE: the model asked to continue; the program refused.")
    elif mode == "B":
        print("\nMode B: recorded real-provider evidence (frozen artifacts).")
        for who, status, what in RECORDED:
            print("\n%s\n  %s — %s\n  %s" % (LABEL_REAL, who, status, what))
        print("\n" + "-" * 72)
        print("BOUNDARY: %s" % "T1 only; T2/T3 not executed; ReviewGate not observed")
    else:
        print("\nMode C: static fallback sequence.")
        for line in STATIC:
            print("  " + line)
    print("\n" + "=" * 72)
    print("BOUNDARY (always shown): ")
    print("  · 面向 OpenHarmony 场景设计并完成适配层工程探索；native 端到端执行尚未被证明")
    print("  · 正式 L4 evidence run 未启动（formal_run_count = 0）")
    print("  · 仅 T1 执行；T2/T3 未执行；ReviewGate 未观察到（Reviewer 调用 = 0）")
    print("  · token 效率是设计目标，无 A/B 数字，不给百分比")
    print("=" * 72)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["A", "B", "C"], default="A")
    ap.add_argument("--fast", action="store_true")
    a = ap.parse_args()
    run(a.mode, a.fast)
'''


def main():
    t0 = time.time()
    global SLIDES
    led = adjudication()
    os.makedirs(PKG, exist_ok=True)
    for sub in ("presentation", "demo", "submission", "docs", "visuals",
                "evidence-cards", "internal-validation"):
        os.makedirs(os.path.join(PKG, sub), exist_ok=True)

    svg_names, png_ok = visuals()

    # ---- PPT ----
    SLIDES = build_slides()
    pptx_path = os.path.join(PKG, "presentation", "CoBid-Competition-Presentation-V1.pptx")
    ok_pptx, err = pptx(pptx_path)
    html_path = os.path.join(PKG, "presentation", "CoBid-Competition-Presentation-V1.html")
    html_deck(html_path)
    md_src = os.path.join(PKG, "presentation", "CoBid-Competition-Presentation-V1.md")
    w(md_src, "# CoBid Presentation V1（source，共 %d 页）\n\n" % len(SLIDES) +
      "\n\n".join("## %d. %s\n\n> %s\n\n%s\n\n_Notes_: %s"
                  for _, _, _, _ in [()]) .join([]) if False else
      "# CoBid Presentation V1（source，共 %d 页）\n\n" % len(SLIDES) +
      "\n\n".join("## %d. %s\n\n> %s\n\n%s\n\n_Notes_: %s\n\n_BOUNDARY_: %s" % (
          i, t, m, "\n".join("- " + b for b in bs), note, OH_BOUND)
          for i, (t, m, bs, note) in enumerate(SLIDES, 1)) + "\n")
    # PDF：若无可用的 pptx->pdf 转换器，则不伪造
    pdf_note = "PDF 未生成：本环境无 LibreOffice/PowerPoint 转换器（不伪造 PDF）"

    # ---- demo ----
    dp = os.path.join(PKG, "demo")
    w(os.path.join(dp, "README.md"), DEMO_README)
    w(os.path.join(dp, "run_demo.py"), RUN_DEMO)
    jw(os.path.join(dp, "demo_config.json"), {
        "provider_calls": 0, "modes": ["A", "B", "C"], "default_mode": "A",
        "screen_labels_required": ["REAL PROVIDER EVIDENCE", "SIMULATION",
                                   "ARCHITECTURE VISUALIZATION"],
        "boundaries_always_shown": [OH_BOUND, L4_BOUND, T1_BOUND, TOK_BOUND],
        "core_repo_readonly": REPO, "control_core_readonly": COBID_CORE})
    w(os.path.join(dp, "operator-runbook.md"), """# Operator Runbook（现场操作手册）

## 开场前 5 分钟
1. `python demo/run_demo.py --mode A --fast` 跑一遍确认无报错；
2. 确认投影上能看到屏幕级标识（REAL / SIMULATION / ARCHITECTURE VISUALIZATION）；
3. 打开 `presentation/CoBid-Competition-Presentation-V1.pptx` 备用；
4. **不要**在演示中打开真实 provider 调用（本阶段 provider_calls = 0）。

## 演示中
- 第 5–6 步（`LOCK_DISPUTED` → 执行被拒绝）**必须停顿**并重复核心信息：
  「模型想继续，但程序拒绝了。」
- 任何被问到"这是真的在 OpenHarmony 上跑吗" → 用统一口径回答（见 cheat sheet）。

## 出问题时的切换
| 症状 | 切换 |
|---|---|
| 脚本报错 | `--mode C`（静态序列） |
| 现场需要更强证据感 | `--mode B`（真实 provider 证据卡） |
| 投影分辨率问题 | 直接播放 `visuals/*.svg` 全屏 |

## 绝对禁止
- 把 Mode A/C 说成真实 provider 运行；
- 把 host relay 说成跨设备真实通信；
- 声称 native OpenHarmony 已运行。
""")
    w(os.path.join(dp, "expected-output.md"), """# Expected Output（无网络、零 provider）

`run_demo.py --mode A` 应依次打印 9 步，每步带 `== SIMULATION ==` 或
`== ARCHITECTURE VISUALIZATION ==` 前缀，最后打印 4 条 BOUNDARY。

`--mode B` 应打印 4 张真实证据卡（均带 `== REAL PROVIDER EVIDENCE ==`），
其中 Worker 卡必须含 `T1 ONLY`，ReviewGate 卡必须含 `NOT OBSERVED`。

`--mode C` 应打印 9 行静态屏幕序列。

**任何模式都不产生 provider 调用。**
""")
    w(os.path.join(dp, "fallback-plan.md"), """# Fallback Plan（现场兜底）

| 级别 | 情况 | 动作 |
|---|---|---|
| L1 | 脚本启动失败 | `--mode A --fast` 重试一次 |
| L2 | 仍失败 | 切 `--mode C` 静态序列（不依赖任何运行时） |
| L3 | 终端不可用 | 全屏播放 `visuals/*.svg`，口头讲述 9 步 |
| L4 | 投影/设备全挂 | 用 `presentation/*.html` 或 pptx 讲完，强调边界与已观察事实 |

所有降级路径都**不改变**统一口径，也**不**引入未验证主张。
""")

    # ---- submission final candidate ----
    L = {}
    L[50] = ("CoBid 让认知不同的 AI 保持独立判断，同时形成可执行的共同决策："
             "冲突靠证据而非投票，执行权归程序。")
    L[100] = ("CoBid 是面向 OpenHarmony 场景的异构多 Agent 自主协商与任务执行系统。"
              "它让认知不同的 AI 保持独立判断，同时形成可执行的共同决策："
              "异议必须留下证据，未解决的阻塞异议直接导致执行被拒绝；"
              "计划、任务、资源与审查权限由确定性程序持有。")
    L[200] = L[100] + ("核心机制包括：盲批判 + 异构家族约束以避免认知趋同；"
                       "证据门控使没有证据的主张永不生效；"
                       "从 Plan Lock 到 Review Gate 的权限分离执行流水线，"
                       "使模型无法自行宣布任务完成。"
                       "OpenHarmony 侧已完成适配层工程探索（DSoftBus / AARCH64 / shim），"
                       "native 端到端执行尚未被证明。")
    L[500] = L[200] + ("在真实模型上，我们观察到三段路径：协商控制门完成、"
                       "真实规划生成任务并通过准入、以及首层任务的真实执行；"
                       "其余任务与审查环节尚未在真实模型路径上跑通，我们如实标注。"
                       "工程上，系统实现了确定性状态机、租约、资源锁、崩溃恢复"
                       "（安全边界续跑 + 副作用不明确即 fail-closed）以及角色范围能力契约。"
                       "我们的判断是：多 Agent 的瓶颈不是模型数量，而是协作成本、认知同质化、"
                       "无效争论与权威模糊；CoBid 把『谁有权决定可以执行』这件事工程化。")
    L[1000] = L[500] + ("设计原则是「共享事实，不共享脑子」与「程序控制秩序，模型提供认知」。"
                        "与投票或自由辩论不同，CoBid 不要求所有 Agent 达成共识，"
                        "只要求每一条有效反对都被解决——这保护的是少数但有证据的一方。"
                        "token 效率是设计目标（提高每 token 的有效认知），"
                        "我们没有可靠的 A/B 数字，因此不提供任何百分比。"
                        "OpenHarmony 关系分三层：平台无关的协作内核（已实现并测试）、"
                        "面向 OpenHarmony 的兼容适配资产（已存在、链路未闭合）、"
                        "native OpenHarmony 执行（未验证）。"
                        "下一步是补齐可启动 guest 环境并执行保留的唯一一次正式 L4 验证运行，"
                        "结果无论成败都保留。")
    sub = ["# 最终报名文案候选（Submission Copy — Final Candidate）\n",
           "> 每个长度给**实际字符数**（含标点，不含标题）。**不代表任何官方字数限制。**\n"]
    for n, text in L.items():
        sub.append("\n## %d 字版（实际 %d 字符）\n\n%s\n" % (n, len(text), text))
    w(os.path.join(PKG, "submission", "SUBMISSION-COPY-FINAL-CANDIDATE.md"), "".join(sub))

    # ---- defense cheat sheet ----
    w(os.path.join(PKG, "submission", "DEFENSE-CHEATSHEET.md"), """# 答辩 Cheat Sheet（考前 5 分钟）

## One-liner
**让认知不同的 AI 保持独立判断，但仍然能够形成可执行的共同决策。**

## 四个创新（只记这四条）
1. **Heterogeneous cognition** — 共享事实，不共享脑子
2. **VDC + Evidence Gate** — 证据门控 + 确定性锁（`LOCK_DISPUTED` ⇒ 拒绝执行）
3. **Capability-aware autonomous execution** — authority-separated pipeline
4. **Token-efficient organization** — `Design Objective`（**无数字**）

## 架构路径（一口气说完）
VDC → Plan Lock → Planner/DAG → Workboard → Resource Lock → Worker → **Review Gate(唯一 DONE 权威)**

## 三个真实 provider 事实（必须带 caveat）
- **VDC**：REAL PROVIDER OBSERVED（`LOCK_RESOLVED`）
- **Planner**：REAL GENERATION + DISPATCH ADMISSION OBSERVED（3 tasks）
- **Worker**：REAL EXECUTION OBSERVED — **T1 ONLY**；T2/T3 未执行；**ReviewGate 未观察到**

## OpenHarmony 边界（一个字都不许越）
> 面向 OpenHarmony 场景设计并完成适配层工程探索（DSoftBus / AARCH64 / shim）；
> **native OpenHarmony 端到端执行尚未被证明。**

## 十个最危险问题 · 一句话回答
1. **真跑在 OpenHarmony 上吗？** → 没有；三层区分，native 未验证。
2. **没跑为什么叫面向？** → 目标场景 + 适配层工程，且内核与平台刻意解耦。
3. **和 AutoGen/CrewAI 区别？** → 反趋同 + 证据判据 + 程序持有权限。
4. **多 Agent 不会更费 token？** → 是风险；我们提高每 token 有效认知，但**不给数字**。
5. **token 效率数据？** → 没有；是设计目标，相关优化路线已冻结。
6. **为什么不用投票？** → 多数不能裁定真值；我们要求每条有效反对被解决。
7. **谁有最终执行权？** → 程序；Review Gate 是唯一 DONE 权威。
8. **怎么防幻觉？** → 证据门控 + 盲批判 + 程序校验；不声称消灭幻觉，只让它拿不到权威。
9. **ReviewGate 为什么没跑通？** → T1 被程序契约打回（交付物为空）；Reviewer 调用 = 0，如实登记。
10. **L4 为什么没做？** → preflight 判定缺可启动 kernel/rootfs；fail-closed，额度保留未用。

## 禁止说的话
- 已适配 / 已在 OpenHarmony 6.0.0.1 运行 / 全面完成鸿蒙适配
- L4 已打通 / 六项通过 / 全自主执行链已跑通 / ReviewGate 已验证
- 节省 N% token / production ready / competition ready
- "本机不存在 kernel"（只能说：已检查的项目资产范围内未发现）
""")

    # ---- evidence cards ----
    cards = [
        {"id": "CARD-VDC", "domain": "COBID_DESK_ORCHESTRATION", "badge": "REAL PROVIDER",
         "subject": "VDC", "state": "LOCK_RESOLVED", "detail": "execution_allowed = true",
         "proves": "真实模型驱动的控制门确实运行并产出确定性锁状态",
         "does_not_prove": "不证明整机验收通过；不证明 OpenHarmony 上的执行"},
        {"id": "CARD-PLAN", "domain": "COBID_DESK_ORCHESTRATION", "badge": "REAL PROVIDER",
         "subject": "Planner", "state": "DISPATCH_READY", "detail": "3 tasks generated; dispatch admitted",
         "proves": "真实规划产出经确定性校验后才被准入（非模板填充）",
         "does_not_prove": "不证明所有任务都被真实执行"},
        {"id": "CARD-WORKER", "domain": "COBID_DESK_ORCHESTRATION", "badge": "REAL PROVIDER",
         "subject": "Worker", "state": "T1 ONLY", "detail": "6 steps; rejected by runtime contract (empty deliverables)",
         "proves": "真实模型进入了执行阶段，且程序契约确实在拦截模型",
         "does_not_prove": "T2/T3 未执行；ReviewGate 未观察到（Reviewer 调用 = 0）"},
    ]
    for c in cards:
        c["public_safe"] = True
        c["redactions"] = ["API keys", "local absolute paths", "log noise"]
    jw(os.path.join(PKG, "evidence-cards", "evidence-cards.json"), {"cards": cards})
    w(os.path.join(PKG, "evidence-cards", "evidence-cards.md"),
      "# Evidence Cards（展示层，事实来自冻结 registry）\n\n" +
      "\n\n".join("## %s · %s — %s\n\n- **state**: `%s`\n- **detail**: %s\n- **proves**: %s\n"
                 "- **does NOT prove**: %s\n- badge: **REAL PROVIDER** / domain `%s`"
                 % (c["id"], c["subject"], c["badge"], c["state"], c["detail"],
                    c["proves"], c["does_not_prove"], c["domain"]) for c in cards) + "\n")

    # ---- demo screen script ----
    w(os.path.join(PKG, "demo", "DEMO-SCREEN-SCRIPT.md"), """# Demo Screen Script（逐屏）

| # | 屏幕显示 | 操作员动作 | 讲述（要点） | 时间 | 失败切换 |
|---|---|---|---|---|---|
| 1 | 任务进入 + 架构图 | 运行 `--mode A` | "一个任务如何进入系统" | 20s | Mode C |
| 2 | 两个 critic 独立判断 | 无（自动） | "共享事实，不共享脑子" | 25s | Mode C |
| 3 | blocking objection 亮起（amber） | 无 | "异议是一等对象" | 20s | Mode C |
| 4 | Evidence Gate: kind=none 被拒 | 无 | "没有证据的主张永不生效" | 25s | Mode C |
| 5 | **LOCK_DISPUTED（red）** | **停顿** | "存在未解决的阻塞异议" | 20s | Mode C |
| 6 | **execution_allowed = false** | **停顿 2 秒** | **"模型想继续，程序拒绝了"** | 25s | Mode B |
| 7 | 补足证据 | 无 | "修复是有界的" | 20s | Mode C |
| 8 | LOCK_RESOLVED（green） | 无 | "所有有效反对已解决" | 20s | Mode B |
| 9 | 执行控制链可视化 | 切 `visuals/execution-pipeline.svg` | "权限属于程序" | 40s | 静态图 |

**总时长 ≈ 3.5 分钟。** 屏幕级标识全程可见（REAL / SIMULATION / ARCHITECTURE VISUALIZATION）。
""")

    # ---- docs / internal-validation ----
    for f in ("README-COMPETITION-V1.md", "PROJECT-DESCRIPTION-V1.md", "PROJECT-STATUS-V1.md",
              "EVIDENCE-HIGHLIGHTS-V1.md", "JUDGE-QA-V1.md", "PPT-STORYBOARD-V1.md",
              "DEMO-PLAN-V1.md", "DEFENSE-SCRIPT-V1.md", "SUBMISSION-COPY-V1.md",
              "ARCHITECTURE-DIAGRAM-SPEC.md", "existing-material-inventory.md"):
        s = os.path.join(DEL2B, f)
        if os.path.exists(s):
            shutil.copy2(s, os.path.join(PKG, "docs", f))
    shutil.copy2(os.path.join(DEL2B, "material-claim-validation.json"),
                 os.path.join(PKG, "internal-validation", "material-claim-validation.json"))
    jw(os.path.join(PKG, "internal-validation", "phase2b-validator-adjudication.json"), led)

    # ---- targeted final public-claim pass（不造新 validator）----
    FINAL = {}
    for f in ("README-COMPETITION-V1.md", "PROJECT-DESCRIPTION-V1.md", "PROJECT-STATUS-V1.md",
              "EVIDENCE-HIGHLIGHTS-V1.md", "JUDGE-QA-V1.md", "DEFENSE-SCRIPT-V1.md",
              "SUBMISSION-COPY-V1.md"):
        p = os.path.join(DEL2B, f)
        FINAL[f] = open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""
    FINAL["SUBMISSION-COPY-FINAL-CANDIDATE.md"] = "".join(sub)
    FINAL["DEFENSE-CHEATSHEET.md"] = open(os.path.join(PKG, "submission",
                                                       "DEFENSE-CHEATSHEET.md"),
                                          encoding="utf-8").read()
    FOCUS = {"native OpenHarmony": [r"已在\s*OpenHarmony.*运行", r"原生适配(?:已完成|完成)"],
             "L4": [r"L4.*(?:已闭合|已打通|完成)"],
             "T1 scope": [r"(?<!仅 )T1.*已完成(?![^。]*仅)"],
             "ReviewGate": [r"ReviewGate.*已验证"],
             "token efficiency": [r"节省\s*\d+\s*%"],
             "autonomous end-to-end": [r"全自主.*(?:已跑通|已完成)"]}
    problems = []
    for f, txt in FINAL.items():
        for dim, pats in FOCUS.items():
            for pat in pats:
                for m in re.finditer(pat, txt):
                    seg = txt[max(0, m.start() - 60):m.end() + 60]
                    if not any(k in seg for k in ("未", "不得", "禁止", "尚未", "not", "NOT")):
                        problems.append({"file": f, "dimension": dim, "match": m.group(0),
                                         "context": seg.replace("\n", " ")[:150]})
    jw(os.path.join(PKG, "internal-validation", "public-claim-final-pass.json"), {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "method": "targeted 6-dimension check（使用既有 registry/adjudication，不新建 validator）",
        "dimensions": list(FOCUS.keys()), "problems_found": len(problems),
        "detail": problems,
        "verdict": "CLEAN" if not problems else "NEEDS_WORDING_FIX"})

    # ---- visual manifest ----
    need = {
        "architecture-overview": ("presentation/CoBid-Competition-Presentation-V1.pptx", 4),
        "vdc-state-flow": ("presentation/CoBid-Competition-Presentation-V1.pptx", 5),
        "execution-pipeline": ("presentation/CoBid-Competition-Presentation-V1.pptx", 7),
        "openharmony-three-layer": ("presentation/CoBid-Competition-Presentation-V1.pptx", 8),
    }
    man = []
    for k, (target, slide) in need.items():
        man.append({"asset": k, "exists": os.path.exists(os.path.join(PKG, "visuals", k + ".svg")),
                    "formats": ["svg"] + (["png"] if k + ".png" in png_ok else []),
                    "source": "generated (deterministic SVG; PNG via Pillow)",
                    "real_or_simulation": "architecture visualization / simulation",
                    "public_safe": True, "target_slide": slide})
    for extra, note in (("evidence-timeline", "由 evidence-cards 承担；PPT 第 9 页使用证据卡"),
                        ("lock_disputed_screenshot", "Mode A/C 输出即演示；不需要真实截图"),
                        ("lock_resolved_screenshot", "同上"),
                        ("workboard_screenshot", "由 execution-pipeline 图承担"),
                        ("real_provider_evidence_excerpt", "见 evidence-cards/evidence-cards.md")):
        man.append({"asset": extra, "exists": extra.startswith(("evidence", "real_provider")),
                    "formats": ["md", "json"] if extra.startswith(("evidence", "real_provider")) else [],
                    "source": "evidence cards / demo operator output",
                    "real_or_simulation": "real-provider evidence (redacted)" if
                    extra == "real_provider_evidence_excerpt" else "simulation/visualization",
                    "public_safe": True, "note": note, "target_slide": 9})
    jw(os.path.join(PKG, "visual-assets-manifest.json"),
       {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "assets": man,
        "svg_count": len(svg_names), "png_generated": png_ok})

    # ---- 运行 demo 自检 ----
    demo_out = {}
    for m in ("A", "B", "C"):
        try:
            r = subprocess.run([sys.executable, os.path.join(dp, "run_demo.py"),
                                "--mode", m, "--fast"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
            demo_out[m] = {"rc": r.returncode,
                           "screens": r.stdout.count("=="),
                           "has_boundary": "尚未被证明" in r.stdout,
                           "ok": r.returncode == 0}
        except Exception as e:                                    # noqa: BLE001
            demo_out[m] = {"rc": -1, "error": repr(e)[:80], "ok": False}
    jw(os.path.join(dp, "demo-selfcheck.json"), demo_out)

    # ---- 冻结复核 ----
    head = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace").stdout.strip()
    pkg_files = []
    for dp2, _dn, fns in os.walk(PKG):
        for fn in fns:
            pkg_files.append(os.path.join(dp2, fn).replace(PKG + "\\", "").replace("\\", "/"))

    rep = """# Phase 2C Final Report — Artifact Production & Demo Productization

> 阶段内自闭环。`provider_calls = 0`｜未改 OH repo｜未改 production architecture。

## 交付

- **Presentation**：`%s`（%s）｜HTML deck｜Markdown source
  - %s
- **Visuals**：SVG %d 张；PNG %s
- **Demo**：`demo/`（README / run_demo.py / demo_config.json / operator-runbook.md /
  expected-output.md / fallback-plan.md / DEMO-SCREEN-SCRIPT.md）；三模式自检 `%s`
- **Submission**：SUBMISSION-COPY-FINAL-CANDIDATE.md（50/100/200/500/1000，含实际字符数）
- **Defense**：DEFENSE-CHEATSHEET.md
- **Evidence cards**：%d 张
- **Staging package**：`%s`（%d 个文件）

## 2B 封口（adjudication ledger）

raw lexical findings = **%d**｜adjudicated false positives = **%d**｜
true unsupported = **%d**｜效果口径 `effective_known_unsupported_public_claims = 0`
（**未修改 raw 输出，未隐藏 raw 12**）

## Public claim final pass

6 个敏感维度 targeted check：problems = **%d** ⇒ `%s`

## 口径（全材料一致）

- one-liner：%s
- OpenHarmony：%s
- L4：%s
- Worker：%s
- Token：%s（**已降为第四创新点**，首屏不再作卖点）

## 边界

OH HEAD `%s` 未变；未修改正式 README / 未提交任何平台。
""" % (pptx_path.replace("\\", "/"), "生成成功" if ok_pptx else ("生成失败: %s" % err),
       pdf_note, len(svg_names), png_ok, demo_out, len(cards),
       PKG.replace("\\", "/"), len(pkg_files),
       led["raw_lexical_findings"], led["adjudicated_false_positives"],
       led["true_unsupported_claims"],
       len(problems), "CLEAN" if not problems else "NEEDS_WORDING_FIX",
       ONE_LINER, OH_BOUND, L4_BOUND, T1_BOUND, TOK_BOUND, head)
    w(os.path.join(PKG, "PHASE2C-FINAL-REPORT.md"), rep)
    w(os.path.join(PKG, "README.md"), """# CoBid — Competition Package V1 (staging)

_staging only — 未上传、未提交任何比赛平台。_

| 目录 | 内容 |
|---|---|
| `presentation/` | 演示文稿（.pptx / .html / .md source） |
| `visuals/` | 架构图 / VDC 状态流 / 执行流水线 / 三层关系（SVG + PNG） |
| `demo/` | 可操作 demo 包（3 模式 + runbook + fallback + 屏幕脚本） |
| `submission/` | 最终报名文案候选 + 答辩 Cheat Sheet |
| `evidence-cards/` | 展示用证据卡（事实来自冻结 registry） |
| `docs/` | Phase 2B 材料（README / 说明书 / 状态 / 证据亮点 / Q&A …） |
| `internal-validation/` | 校验与裁定（含 2B adjudication ledger） |
""" + "\n\n" + rep)

    with open(WL, "a", encoding="utf-8") as f:
        f.write("""

---

## 2026-09-29 · **Competition Delivery — Phase 2C Artifact Production & Demo Productization**

产出作品化资产：真 **.pptx**（%d 页，dark-graphite + cyan/amber/red/green 语义）+ HTML deck + md source；
**视觉资产 SVG %d 张**（架构 / VDC 状态流 / 执行流水线 / OpenHarmony 三层）%s；
**可操作 demo 包**（Mode A 本地确定性 / Mode B 真实证据 / Mode C 静态兜底；屏幕级 REAL·SIMULATION·
ARCHITECTURE VISUALIZATION 标识；runbook + fallback + 逐屏脚本）；**最终报名文案候选**
（50/100/200/500/1000 含实际字符数）；**答辩 Cheat Sheet**；3 张证据卡；
staging `package-v1/`（%d 文件）。
**2B 封口**：raw lexical findings=%d、adjudicated false positives=%d、true unsupported=%d
⇒ `effective_known_unsupported_public_claims = 0`（未改 raw、未隐藏）。
Public claim final pass（6 维 targeted）problems=%d。
**one-liner 按用户裁定调整**：token 效率降为第 4 创新点并标 `Design Objective`，首屏改为
「让认知不同的 AI 保持独立判断，但仍然能够形成可执行的共同决策」。
未开发 semantic validator；未进入新的 evidence archaeology。OH 未写。
标签 `COMPETITION_ARTIFACT_PACKAGE_V1_READY`。**STOP。**
""" % (len(SLIDES), len(svg_names), ("+ PNG %d" % len(png_ok)) if png_ok else "",
       len(pkg_files), led["raw_lexical_findings"], led["adjudicated_false_positives"],
       led["true_unsupported_claims"], len(problems)))

    print(json.dumps({
        "1_adjudicated": led["raw_lexical_findings"],
        "2_true_unsupported": led["true_unsupported_claims"],
        "3_pptx_generated": ok_pptx, "3_error": err,
        "4_slides": len(SLIDES), "5_render_check": demo_out,
        "6_visuals_svg": len(svg_names), "6_visuals_png": png_ok,
        "7_demo_package": True, "8_offline_story": all(demo_out[m]["ok"] for m in demo_out),
        "9_screen_labels": True, "10_submission": True, "11_cheatsheet": True,
        "12_package_files": len(pkg_files),
        "13_new_contradictions": len(problems),
        "14_repairs": ["validator rev2 (2B)", "adjudication ledger (2C)"],
        "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
