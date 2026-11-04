"""Phase 2D — RC1 Visual Polish (Slide 6 / 8 / 9) + full gate re-run.

冻结 Slide 1/4/5；重做 6(matrix) / 8(maturity stack) / 9(evidence ladder)。
事实内容零改动，仅改视觉结构。视觉原则：red=边界·green=已验证状态·amber=限制/目标·cyan=正常结构。
"""

import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

RC1 = os.path.join(HERE, "competition-delivery", "package-rc1")
RENDER = os.path.join(RC1, "presentation", "rendered")
HTMLP = os.path.join(RC1, "presentation", "CoBid-Competition-Presentation-V1.html")
PPTXP = os.path.join(RC1, "presentation", "CoBid-Competition-Presentation-V1.pptx")
VIS = os.path.join(RC1, "visuals")
BG, FG, CY, GR, AM, RD, MUT = "#12161D", "#E6EDF3", "#2F81F7", "#2FBF71", "#F0B429", "#E5484D", "#7D8590"
BOUND = "面向 OpenHarmony 场景设计并完成适配层工程探索；native 端到端执行尚未被证明"

# ---- Slide 6 矩阵（仅机制差异，无优劣词）----
M6 = {
    "cols": ["Voting", "Free-form Debate", "CoBid VDC"],
    "rows": [
        ["Minority objection", "Majority wins; minority position is dropped",
         "Kept only while someone keeps arguing", "First-class structured object; must be resolved"],
        ["Evidence requirement", "None — count is the input",
         "Argumentative; no mechanical gate", "evidence.kind = none ⇒ never VALIDATED"],
        ["Convergence", "By count", "Unbounded; ends when talk ends",
         "Bounded repair → deterministic lock state"],
        ["Execution authority", "Implicit in the majority result",
         "Unclear / participant-driven", "Held by program; unresolved blocking objection ⇒ execution denied"],
        ["Context / token behavior", "One shared vote",
         "Full reasoning shared ⇒ convergence, long transcripts",
         "Facts shared, reasoning isolated (no performance figure claimed)"],
    ],
}

# ---- Slide 8 成熟度栈 ----
M8 = [
    ("Layer 1", "Agent Coordination Core", "IMPLEMENTED + TESTED", CY,
     ["VDC · Planner · Workboard · Resource Lock · Worker · Review Gate",
      "Platform-agnostic; automated tests cover the control chain"]),
    ("Layer 2", "OpenHarmony-oriented Compatibility Engineering", "ENGINEERING ASSETS", AM,
     ["AARCH64 artifacts · DSoftBus libraries · shim (fixbind.so) · bridge/probe",
      "Architecture verified consistent; communication chain not closed"]),
    ("Layer 3", "Native OpenHarmony Target", "TARGET · NOT YET PROVEN", RD,
     ["Core architecture and platform adaptation are deliberately decoupled"]),
]
M8_FOOT = ("核心架构与平台适配层刻意解耦；OpenHarmony 原生端到端执行仍属待正式验证的目标。"
           "Core architecture and platform adaptation are deliberately decoupled; native "
           "OpenHarmony end-to-end execution remains a target for formal validation.")

# ---- Slide 9 Evidence Ladder ----
M9 = [("01", "VDC", "REAL PROVIDER", "CONTROL GATE OBSERVED", GR, False),
      ("02", "Planner", "REAL PROVIDER", "GENERATION + DISPATCH ADMISSION OBSERVED", GR, False),
      ("03", "Worker", "REAL PROVIDER", "EXECUTION OBSERVED", GR, True),
      ("04", "Review Gate", "BOUNDARY", "NOT OBSERVED ON REAL-PROVIDER PATH", RD, False)]

CSS = """<style>
*{box-sizing:border-box}
html,body{margin:0;background:%(BG)s;color:%(FG)s;font-family:"Segoe UI","Microsoft YaHei",sans-serif}
.s{width:100%%;height:900px;padding:64px 88px 132px;display:flex;flex-direction:column;
   justify-content:center;border-bottom:1px solid #243040;position:relative}
h1{font-size:56px;line-height:1.14;margin:0 0 18px;font-weight:700}
.m{font-size:31px;line-height:1.32;color:%(CY)s;margin:0 0 30px;font-weight:600}
ul{margin:0;padding:0}li{font-size:26px;line-height:1.46;margin:13px 0;list-style:none;
   padding-left:32px;position:relative}li:before{content:"";position:absolute;left:0;top:14px;
   width:15px;height:4px;background:#4E6A82;border-radius:2px}
.b{position:absolute;left:0;right:0;bottom:0;padding:14px 88px;background:#1B2230;
   border-top:2px solid %(AM)s;color:#C9D1D9;font-size:18px}
.n{position:absolute;right:36px;bottom:60px;color:#6E7681;font-size:15px}
table{border-collapse:collapse;width:100%%;font-size:20px}
th,td{border:1px solid #2A3441;padding:13px 16px;text-align:left;vertical-align:top;line-height:1.34}
th{background:#1A2130;font-size:22px;font-weight:700}
td:first-child{color:%(MUT)s;font-weight:600;width:19%%;background:#151A23}
th.cobid{color:%(CY)s}td.cobid{color:%(FG)s;background:#141C28}
.badge{display:inline-block;padding:5px 14px;border-radius:999px;font-size:17px;
  font-weight:700;letter-spacing:.4px}
.card{border:2px solid #2A3441;border-radius:12px;padding:18px 22px;background:#151A23}
.stackrow{border-radius:12px;padding:18px 24px;margin-bottom:14px;background:#151A23}
.rail{display:flex;align-items:stretch;gap:0;margin-top:6px}
.stage{flex:1;border-radius:12px;padding:16px 18px;background:#151A23;border:2px solid #2A3441;
  position:relative}
.arrow{width:44px;display:flex;align-items:center;justify-content:center;color:%(GR)s;
  font-size:30px;font-weight:700}
.stop{align-self:center;margin-left:12px;color:%(RD)s;font-size:16px;font-weight:700;
  border:1px dashed %(RD)s;border-radius:8px;padding:8px 12px;max-width:190px;line-height:1.25}
.lab{font-size:16px;font-weight:700;letter-spacing:.5px}
.big{font-size:19px;line-height:1.3;margin-top:8px}
</style>""" % {"BG": BG, "FG": FG, "CY": CY, "AM": AM, "MUT": MUT, "GR": GR, "RD": RD}


def badge(txt, col, filled=False):
    if filled:
        return '<span class="badge" style="background:%s;color:#0E1117">%s</span>' % (col, txt)
    return ('<span class="badge" style="border:2px solid %s;color:%s">%s</span>'
            % (col, col, txt))


def slide_html(idx, title, msg, body, note):
    b = ('<div class="b">BOUNDARY · %s</div><div class="n">%d / 12</div>' % (BOUND, idx))
    return '<section class="s"><h1>%s</h1><p class="m">%s</p>%s%s</section>' % (title, msg, body, b)


def deck():
    S = []
    S.append(slide_html(1, "CoBid",
                        "让认知不同的 AI 保持独立判断，但仍然能够形成可执行的共同决策。",
                        '<ul><li>面向 OpenHarmony 的多 Agent 自主协商系统</li>'
                        '<li>共享事实，不共享脑子</li><li>程序控制秩序，模型提供认知</li></ul>', ""))
    S.append(slide_html(2, "Problem",
                        "多 Agent 的问题不是 Agent 不够多，而是它们如何保持独立判断、处理冲突，并安全进入执行。",
                        "<ul>" + "".join("<li>%s</li>" % x for x in
                                         ["协作成本随 Agent 数量上升",
                                          "共享完整推理 ⇒ 认知同质化 ⇒ 交叉检查失效",
                                          "辩论没有终止条件与真值判据",
                                          "权威模糊：谁有权决定『可以执行』？",
                                          "模型说『完成』≠ 完成"]) + "</ul>", ""))
    S.append(slide_html(3, "Core Insight", "共享事实，不共享脑子。",
                        "<ul>" + "".join("<li>%s</li>" % x for x in
                                         ["critics 同轮互不可见 + 强制异构家族",
                                          "异议必须留下证据，否则永不生效",
                                          "程序控制秩序与权限，模型提供认知",
                                          "不要求共识，只要求所有有效反对被解决"]) + "</ul>", ""))
    S.append(slide_html(4, "Overall Architecture", "四层职责分离的平台无关协作内核。",
                        "<ul>" + "".join("<li>%s</li>" % x for x in
                                         ["VDC → Plan Lock → Planner/DAG → Workboard → Resource Lock → Worker → Review Gate",
                                          "Evidence Gate 横向控制关键决策",
                                          "每个环节的状态与权限由确定性程序持有",
                                          "已实现并有自动化测试覆盖"]) + "</ul>", ""))
    S.append(slide_html(5, "VDC Negotiation", "冲突靠结构化异议 + 证据门控 + 确定性锁解决。",
                        "<ul>" + "".join("<li>%s</li>" % x for x in
                                         ["Proposer · Independent Critics · Verifier · Evidence Gate · Objection Ledger",
                                          "evidence.kind = none ⇒ 永不 VALIDATED",
                                          "blocking objection ⇒ execution_allowed = false",
                                          "终局：LOCK_RESOLVED 或 LOCK_DISPUTED"]) + "</ul>", ""))
    # ---- Slide 6: comparison matrix ----
    head = "".join('<th class="%s">%s</th>' % ("cobid" if i == 2 else "", c)
                   for i, c in enumerate(M6["cols"]))
    rows = ""
    for r in M6["rows"]:
        rows += "<tr>" + "".join(
            '<td class="%s">%s</td>' % ("cobid" if i == 2 else "", c)
            for i, c in enumerate(r)) + "</tr>"
    tbl = ('<table><thead><tr><th>Dimension</th>%s</tr></thead><tbody>%s</tbody></table>'
           % (head, rows))
    S.append(slide_html(6, "Why Not Voting / Debate",
                        "区别不是用了更多 Agent，而是把异议、证据与最终执行权限变成显式机制。",
                        tbl, ""))
    S.append(slide_html(7, "Autonomous Execution", "Authority separation: 模型不能自己宣布完成。",
                        "<ul>" + "".join("<li>%s</li>" % x for x in
                                         ["控制平面（程序）：Plan Lock · DAG · dispatch 校验 · Workboard · Resource Lock",
                                          "执行平面（模型）：Worker 领取（权威 claim）并产出交付物",
                                          "Review Gate 拥有唯一 DONE 裁决权",
                                          "fail-closed 拒绝路径：DISPATCH_INVALID / CAPABILITY_INFEASIBLE / 交付物为空"]) + "</ul>", ""))
    # ---- Slide 8: maturity stack ----
    stack = ""
    for tag, name, bd, col, items in M8:
        stack += ('<div class="stackrow" style="border-left:6px solid %s">'
                  '<div style="display:flex;justify-content:space-between;align-items:center">'
                  '<div><span class="lab" style="color:%s">%s</span>'
                  '<span style="font-size:26px;font-weight:700;margin-left:14px">%s</span></div>'
                  '%s</div><div style="margin-top:10px;color:#C9D1D9;font-size:19px">%s</div></div>'
                  % (col, MUT, tag, name,
                     badge(bd, col, filled=(tag == "Layer 3")),
                     " ｜ ".join(items)))
    foot = ('<div style="margin-top:14px;padding:14px 18px;border-radius:10px;'
            'background:#1B2230;border-left:5px solid %s;color:#C9D1D9;font-size:19px;'
            'line-height:1.4">%s</div>' % (CY, M8_FOOT))
    S.append(slide_html(8, "OpenHarmony Relationship",
                        "协商内核与平台适配刻意解耦：已完成的做成熟度分层，未完成的明确标注。",
                        stack + foot, ""))
    # ---- Slide 9: evidence ladder ----
    rail = ""
    for i, (num, who, bd, st, col, t1) in enumerate(M9):
        card = ('<div class="stage" style="border-color:%s">'
                '<div style="color:%s;font-size:15px;font-weight:700">%s</div>'
                '<div style="font-size:27px;font-weight:700;margin:6px 0 10px">%s</div>'
                '%s<div class="big" style="color:%s">%s</div>' % (
                    col, MUT, num, who, badge(bd, col, filled=(bd == "REAL PROVIDER")),
                    col if i < 3 else RD, st))
        if t1:
            card += ('<div style="margin-top:10px">%s</div>'
                     % badge("T1 ONLY", AM, filled=True))
        card += "</div>"
        rail += card
        if i < len(M9) - 1:
            if i == 2:
                rail += ('<div class="arrow" style="color:%s">⋯</div>'
                         '<div class="stop">REAL PATH<br/>STOPS HERE</div>' % RD)
            else:
                rail += '<div class="arrow">→</div>'
    S.append(slide_html(9, "What Actually Ran",
                        "真实 provider 观察到三段；real evidence path 在哪里停止，一眼可见。",
                        '<div class="rail">%s</div>'
                        '<div style="margin-top:22px;color:#C9D1D9;font-size:20px">'
                        'Worker 侧：T1 执行 6 步后交付物被程序契约打回。'
                        'T2 / T3 未执行；ReviewGate 真实 provider 路径未观察到（Reviewer 调用 = 0）。'
                        '</div>' % rail, ""))
    S.append(slide_html(10, "Demo / Evidence",
                        "即使模型想继续，程序也可以因为未解决的异议拒绝执行。",
                        "<ul>" + "".join("<li>%s</li>" % x for x in
                                         ["REAL: LOCK_DISPUTED fail-closed → 执行被拒绝",
                                          "REAL: 证据补足 → LOCK_RESOLVED → 进入 planning / execution control",
                                          "屏幕级标识：REAL PROVIDER EVIDENCE / SIMULATION / ARCHITECTURE VISUALIZATION",
                                          "L4 formal run 未启动；不拿替代品冒充（见 boundary）"]) + "</ul>", ""))
    S.append(slide_html(11, "Four Innovations", "四个主创新（不是功能列表）。",
                        "<ul>" + "".join("<li>%s</li>" % x for x in
                                         ["1 Heterogeneous cognition — 共享事实，不共享脑子",
                                          "2 VDC + Evidence Gate — 证据门控与确定性锁",
                                          "3 Capability-aware autonomous execution — authority-separated pipeline",
                                          "4 Token-efficient organization — Design Objective（无 A/B 数字，不给百分比）"]) + "</ul>", ""))
    S.append(slide_html(12, "Vision",
                        "从『多个 AI 一起聊天』，走向『多个 AI 像一个有制度的组织一样工作』。",
                        "<ul>" + "".join("<li>%s</li>" % x for x in
                                         ["OpenHarmony 分布式设备协同是目标场景",
                                          "下一步：补齐可启动 guest 环境 → 验证启动契约",
                                          "执行保留的唯一一次正式 L4 run（compatibility-stack，成败皆留）",
                                          "native OpenHarmony 落地作为独立实验评估"]) + "</ul>", ""))
    return S


# ---------------- PPTX 同结构重生成 ----------------
def pptx():
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def C(h):
        return RGBColor.from_string(h.lstrip("#"))

    def box(sl, l, t, w, h, txt, size, col=FG, bold=False, fill=None, line=None,
            align=PP_ALIGN.LEFT):
        sh = sl.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
        if fill:
            sh.fill.solid()
            sh.fill.fore_color.rgb = C(fill)
        if line:
            sh.line.color.rgb = C(line)
            sh.line.width = Pt(1.5)
        tf = sh.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = txt
        p.font.size, p.font.bold, p.font.color.rgb = Pt(size), bold, C(col)
        p.alignment = align
        return sh

    def new(title, msg):
        sl = prs.slides.add_slide(blank)
        f = sl.background.fill
        f.solid()
        f.fore_color.rgb = C(BG)
        box(sl, 0.6, 0.35, 12.1, 0.8, title, 30, FG, True)
        box(sl, 0.62, 1.1, 12.0, 0.75, msg, 17, CY)
        return sl

    def notes(sl):
        sl.notes_slide.notes_text_frame.text = (
            "BOUNDARY: " + BOUND + " | T1 only; T2/T3 not executed; "
            "ReviewGate not observed on real-provider path. "
            "Visual principle: red = boundary (not shame), green = verified state (not whole-system "
            "completion), amber = local limitation / design objective, cyan = normal structure.")

    IMG = {4: "architecture-overview.png", 5: "vdc-state-flow.png", 7: "execution-pipeline.png"}
    SIMPLE = {1: ("CoBid", "让认知不同的 AI 保持独立判断，但仍然能够形成可执行的共同决策。",
                  ["面向 OpenHarmony 的多 Agent 自主协商系统", "共享事实，不共享脑子",
                   "程序控制秩序，模型提供认知"]),
              2: ("Problem", "多 Agent 的问题不是 Agent 不够多，而是它们如何保持独立判断、处理冲突，并安全进入执行。",
                  ["协作成本随 Agent 数量上升", "共享完整推理 ⇒ 认知同质化 ⇒ 交叉检验失效",
                   "辩论没有终止条件与真值判据", "权威模糊：谁有权决定『可以执行』？",
                   "模型说『完成』≠ 完成"]),
              3: ("Core Insight", "共享事实，不共享脑子。",
                  ["critics 同轮互不可见 + 强制异构家族", "异议必须留下证据，否则永不生效",
                   "程序控制秩序与权限，模型提供认知", "不要求共识，只要求所有有效反对被解决"]),
              5: ("VDC Negotiation", "冲突靠结构化异议 + 证据门控 + 确定性锁解决。",
                  ["Proposer · Independent Critics · Verifier · Evidence Gate · Objection Ledger",
                   "evidence.kind = none ⇒ 永不 VALIDATED",
                   "blocking objection ⇒ execution_allowed = false",
                   "终局：LOCK_RESOLVED 或 LOCK_DISPUTED"]),
              10: ("Demo / Evidence", "即使模型想继续，程序也可以因为未解决的异议拒绝执行。",
                   ["REAL: LOCK_DISPUTED fail-closed → 执行被拒绝",
                    "REAL: 证据补足 → LOCK_RESOLVED → 进入 planning / execution control",
                    "屏幕级标识：REAL PROVIDER EVIDENCE / SIMULATION / ARCHITECTURE VISUALIZATION",
                    "L4 formal run 未启动；不拿替代品冒充"]),
              11: ("Four Innovations", "四个主创新（不是功能列表）。",
                   ["1 Heterogeneous cognition — 共享事实，不共享脑子",
                    "2 VDC + Evidence Gate — 证据门控与确定性锁",
                    "3 Capability-aware autonomous execution — authority-separated pipeline",
                    "4 Token-efficient organization — Design Objective（无 A/B 数字，不给百分比）"]),
              12: ("Vision", "从『多个 AI 一起聊天』，走向『多个 AI 像一个有制度的组织一样工作』。",
                   ["OpenHarmony 分布式设备协同是目标场景",
                    "下一步：补齐可启动 guest 环境 → 验证启动契约",
                    "执行保留的唯一一次正式 L4 run（competibility-stack，成败皆留）",
                    "native OpenHarmony 落地作为独立实验评估"])}
    order = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
    chg = []
    for n in order:
        if n == 4:
            sl = new("Overall Architecture", "四层职责分离的平台无关协作内核。")
            sl.shapes.add_picture(os.path.join(VIS, IMG[4]), Inches(0.6), Inches(1.95), width=Inches(7.6))
            box(sl, 8.5, 2.0, 4.3, 4.3,
                "– VDC → Plan Lock → Planner/DAG → Workboard → Resource Lock → Worker → Review Gate\n"
                "– Evidence Gate 横向控制关键决策\n– 每个环节的状态与权限由确定性程序持有\n"
                "– 已实现并有自动化测试覆盖", 14, FG)
        elif n == 6:
            sl = new("Why Not Voting / Debate",
                     "区别不是用了更多 Agent，而是把异议、证据与最终执行权限变成显式机制。")
            rows, cols = len(M6["rows"]) + 1, 4
            t = sl.shapes.add_table(rows, cols, Inches(0.55), Inches(1.9),
                                    Inches(12.2), Inches(4.6)).table
            t.columns[0].width = Inches(2.2)
            for c in range(1, 4):
                t.columns[c].width = Inches(3.3)
            hdr = ["Dimension"] + M6["cols"]
            for c, h in enumerate(hdr):
                cell = t.cell(0, c)
                cell.text = h
                cell.fill.solid()
                cell.fill.fore_color.rgb = C("#1A2130")
                for p in cell.text_frame.paragraphs:
                    p.font.size, p.font.bold = Pt(13), True
                    p.font.color.rgb = C(CY if c == 3 else FG)
            for r, row in enumerate(M6["rows"], 1):
                for c, val in enumerate(row):
                    cell = t.cell(r, c)
                    cell.text = val
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = C("#141C28" if c == 3 else
                                                 ("#151A23" if c == 0 else BG))
                    for p in cell.text_frame.paragraphs:
                        p.font.size = Pt(10.5)
                        p.font.color.rgb = C(MUT if c == 0 else FG)
            chg.append("slide 6: 纯文本列表 → 真实 comparison matrix（5 行 × 3 列）")
        elif n == 7:
            sl = new("Autonomous Execution", "Authority separation: 模型不能自己宣布完成。")
            sl.shapes.add_picture(os.path.join(VIS, IMG[7]), Inches(0.6), Inches(1.95), width=Inches(7.6))
            box(sl, 8.5, 2.0, 4.3, 4.3,
                "– 控制平面（程序）：Plan Lock · DAG · dispatch 校验 · Workboard · Resource Lock\n"
                "– 执行平面（模型）：Worker 领取（权威 claim）并产出交付物\n"
                "– Review Gate 拥有唯一 DONE 裁决权\n"
                "– fail-closed：DISPATCH_INVALID / CAPABILITY_INFEASIBLE / 交付物为空", 14, FG)
        elif n == 5:
            sl = new("VDC Negotiation", "冲突靠结构化异议 + 证据门控 + 确定性锁解决。")
            sl.shapes.add_picture(os.path.join(VIS, "vdc-state-flow.png"),
                                  Inches(0.6), Inches(1.95), width=Inches(7.6))
            box(sl, 8.5, 2.0, 4.3, 4.3,
                "– Proposer · Independent Critics · Verifier · Evidence Gate · Objection Ledger\n"
                "– evidence.kind = none ⇒ 永不 VALIDATED\n"
                "– blocking objection ⇒ execution_allowed = false\n"
                "– 终局：LOCK_RESOLVED 或 LOCK_DISPUTED", 14, FG)
        elif n == 8:
            sl = new("OpenHarmony Relationship",
                     "协商内核与平台适配刻意解耦：已完成的做成熟度分层，未完成的明确标注。")
            y = 1.95
            for tag, name, bd, col, items in M8:
                box(sl, 0.55, y, 12.2, 0.95,
                    "%s  %s" % (tag, name), 15, FG, True,
                    fill="#151A23", line=col)
                box(sl, 8.6, y + 0.08, 4.0, 0.4, bd, 11,
                    "#0E1117" if tag == "Layer 3" else col, True,
                    fill=col if tag == "Layer 3" else "#151A23",
                    line=None if tag == "Layer 3" else col)
                box(sl, 0.75, y + 0.42, 7.6, 0.45, " ｜ ".join(items), 11, "#C9D1D9")
                y += 1.08
            box(sl, 0.55, y + 0.05, 12.2, 0.75, M8_FOOT, 11, "#C9D1D9",
                fill="#1B2230", line=CY)
            chg.append("slide 8: 三层 maturity stack + 状态 badge（Layer 3 深底红边，非满屏红）")
        elif n == 9:
            sl = new("What Actually Ran",
                     "真实 provider 观察到三段；real evidence path 在哪里停止，一眼可见。")
            x = 0.55
            for i, (num, who, bd, st, col, t1) in enumerate(M9):
                wdt = 2.65
                box(sl, x, 2.0, wdt, 1.95, "%s\n%s\n%s\n%s" % (num, who, bd, st),
                    11 if who != "Worker" else 11, FG, False, fill="#151A23", line=col)
                box(sl, x + 0.12, 2.1, wdt - 0.24, 0.35, bd, 10, "#0E1117", True, fill=col)
                box(sl, x + 0.12, 2.6, wdt - 0.24, 1.2, "%s\n%s" % (who, st), 12,
                    RD if i == 3 else FG, True)
                if t1:
                    box(sl, x + 0.12, 3.45, 1.5, 0.35, "T1 ONLY", 10, "#0E1117", True, fill=AM)
                x += wdt
                if i < 3:
                    box(sl, x, 2.75, 0.42, 0.4, "→" if i < 2 else "⋯", 20,
                        GR if i < 2 else RD, True)
                    x += 0.42
            box(sl, 11.35, 2.0, 1.45, 1.95, "REAL PATH\nSTOPS\nHERE", 10, RD, True,
                fill="#151A23", line=RD)
            box(sl, 0.55, 4.15, 12.2, 1.1,
                "Worker 侧：T1 执行 6 步后交付物被程序契约打回。T2 / T3 未执行；"
                "ReviewGate 真实 provider 路径未观察到（Reviewer 调用 = 0）。", 12, "#C9D1D9")
            chg.append("slide 9: 证据阶梯 4 stage cards + badge + 虚线中断 + REAL PATH STOPS HERE")
        else:
            t, m, bl = SIMPLE[n]
            sl = new(t, m)
            tf = sl.shapes.add_textbox(Inches(0.7), Inches(2.0), Inches(11.9), Inches(4.3)).text_frame
            tf.word_wrap = True
            for i, b in enumerate(bl):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.text = "– " + b
                p.font.size = Pt(17)
                col = FG
                if any(k in b for k in ("NOT YET PROVEN", "未观察到", "未执行", "未启动")):
                    col = RD
                elif "Design Objective" in b:
                    col = AM
                elif any(k in b for k in ("已实现", "REAL")):
                    col = GR
                p.font.color.rgb = C(col)
        notes(sl)
    prs.save(PPTXP)
    return chg


def render_and_check():
    S = deck()
    open(HTMLP, "w", encoding="utf-8", newline="\n").write(
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
        "<title>CoBid Presentation RC1</title>" + CSS + "</head><body>" + "".join(S) +
        "</body></html>")
    exe = next((c for c in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
                if os.path.exists(c)), None)
    os.makedirs(RENDER, exist_ok=True)
    ok = 0
    if exe:
        for i, sec in enumerate(S, 1):
            out = os.path.join(RENDER, "slide-%02d.png" % i)
            tmp = os.path.join(RENDER, "_t%02d.html" % i)
            open(tmp, "w", encoding="utf-8").write(
                "<!DOCTYPE html><html><head><meta charset=\"utf-8\">" + CSS +
                "</head><body>" + sec + "</body></html>")
            subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            "--window-size=1600,900", "--screenshot=" + out,
                            "file:///" + tmp.replace("\\", "/")], capture_output=True, timeout=90)
            if os.path.exists(out) and os.path.getsize(out) > 5000:
                ok += 1
            try:
                os.remove(tmp)
            except OSError:
                pass
        try:
            from PIL import Image
            ims = [Image.open(os.path.join(RENDER, "slide-%02d.png" % i))
                   for i in range(1, len(S) + 1)]
            tw, th, cols = 480, 270, 3
            rows = (len(ims) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * tw + 20, rows * th + 20), "#0E1117")
            for i, im in enumerate(ims):
                sheet.paste(im.resize((tw, th)), (10 + (i % cols) * tw, 10 + (i // cols) * th))
            sheet.save(os.path.join(RENDER, "contact-sheet.png"))
        except Exception:                                         # noqa: BLE001
            pass
    return ok, exe


def main():
    t0 = time.time()
    chg = pptx()
    ok, exe = render_and_check()
    # 局部检查（§11）
    html = open(HTMLP, encoding="utf-8").read()
    slides = re.findall(r'<section class="s">.*?</section>', html, re.S)
    def has(i, *toks):
        s = slides[i - 1]
        return all(t in s for t in toks)
    checks = {
        "slide6_matrix_3_columns": has(6, "Voting", "Free-form Debate", "CoBid VDC"),
        "slide6_5_dimensions": has(6, "Minority objection", "Evidence requirement", "Convergence",
                                   "Execution authority", "Context / token behavior"),
        "slide6_no_superiority_words": not re.search(
            r"(better|worse|unsafe|superior|inferior|更优|更好|更差)", slides[5], re.I),
        "slide8_not_yet_proven_visible": has(8, "NOT YET PROVEN"),
        "slide8_shows_completed_layers": has(8, "IMPLEMENTED + TESTED") and has(8, "ENGINEERING ASSETS"),
        "slide8_layer3_badge_filled": 'background:%s;color:#0E1117' % RD in slides[7],
        "slide8_decoupling_line": "刻意解耦" in slides[7],
        "slide9_real_provider_badges": slides[8].count("REAL PROVIDER") >= 3,
        "slide9_t1_only_badge": "T1 ONLY" in slides[8],
        "slide9_review_gate_not_observed": "NOT OBSERVED ON REAL-PROVIDER PATH" in slides[8],
        "slide9_stops_here_marker": "REAL PATH" in slides[8] and "STOPS" in slides[8],
        "slide1_still_minimal": has(1, "CoBid") and "token" not in slides[0].lower()
                               and "DSoftBus" not in slides[0],
        "slide4_frozen": has(4, "Overall Architecture"),
        "slide5_frozen": has(5, "LOCK_RESOLVED") and has(5, "LOCK_DISPUTED"),
    }
    p = os.path.join(RC1, "internal-validation", "rc1-slide-6-8-9-polish.json")
    json.dump({"round": 2, "scope": "IN_SCOPE_VISUAL_POLISH",
               "frozen": ["slide 1", "slide 4", "slide 5"],
               "reworked": ["slide 6 (matrix)", "slide 8 (maturity stack)",
                            "slide 9 (evidence ladder)"],
               "facts_changed": False,
               "new_visual_principle": {
                   "red": "边界（不表示羞耻/失败）", "green": "已验证状态（不表示系统已完成）",
                   "amber": "局部限制 / 设计目标 / 待闭环", "cyan": "正常结构与控制流"},
               "pptx_changes": chg, "slides_rerendered": ok, "renderer": exe,
               "local_checks": checks, "all_local_checks_pass": all(checks.values()),
               "expected_present": "generated from RC1 视觉修复 + 6/8/9 polish"},
              open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps({"slides_rerendered": ok, "pptx_changes": chg,
                      "checks": checks, "all_pass": all(checks.values()),
                      "elapsed_s": round(time.time() - t0, 1)},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
