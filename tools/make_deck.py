# -*- coding: utf-8 -*-
"""OH-CoBid-Lite 答辩 PPT v2 —— 与演示动画同一套视觉语言（深色影院 / 大数字+细线母题 / 全矢量图形）。

设计约束（pptx 技能）：
- 16:9 先定画布；色值不带 #；无 bullet 墙；母题是「巨数字 + 细横线」（不用色条当母题）；
- 深色开场与收尾、内容页亦深色（与视频一致）；每页一句话 + 一个图形 + 一条证据路径。
"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

OUT = r"D:\OH-CoBid-Lite\docs\assets\OH-CoBid-Lite-deck.pptx"
SHOT = r"D:\OH-CoBid-Lite\docs\assets\device-offline-demo.png"

BG    = RGBColor(0x0A, 0x11, 0x19)
INK   = RGBColor(0xE8, 0xF2, 0xFA)
DIM   = RGBColor(0x8F, 0xA9, 0xBE)
CYAN  = RGBColor(0x3D, 0xBB, 0xFF)
BLUE  = RGBColor(0x0A, 0x84, 0xFF)
AMBER = RGBColor(0xFF, 0xB4, 0x43)
RED   = RGBColor(0xFF, 0x6B, 0x6B)
HAIR  = RGBColor(0x24, 0x3A, 0x4E)
FONT  = "Microsoft YaHei"
W, H = Inches(13.333), Inches(7.5)

prs = Presentation()
prs.slide_width = W
prs.slide_height = H
BLANK = prs.slide_layouts[6]


def S():
    s = prs.slides.add_slide(BLANK)
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    r.fill.solid(); r.fill.fore_color.rgb = BG; r.line.fill.background(); r.shadow.inherit = False
    return s


def T(s, x, y, w, h, text, size=20, color=INK, bold=False, align=PP_ALIGN.LEFT, sp=None):
    tb = s.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]; p.alignment = align
    if sp: p.line_spacing = sp
    r = p.add_run(); r.text = text
    r.font.size = Pt(size); r.font.bold = bold; r.font.name = FONT; r.font.color.rgb = color
    return tb


def hair(s, x, y, w, color=HAIR, h=Pt(1)):
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    r.fill.solid(); r.fill.fore_color.rgb = color; r.line.fill.background(); r.shadow.inherit = False
    return r


def right_arrow(s, x, y, w, h=Pt(2), color=CYAN):
    a = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    a.fill.solid(); a.fill.fore_color.rgb = color; a.line.fill.background(); a.shadow.inherit = False
    t = s.shapes.add_shape(MSO_SHAPE.ISOSCELES_TRIANGLE, x + w - Emu(int(h * 2.2)), y - Emu(int(h * 1.6)),
                           Emu(int(h * 2.2)), Emu(int(h * 4.4)))
    t.rotation = 90
    t.fill.solid(); t.fill.fore_color.rgb = color; t.line.fill.background(); t.shadow.inherit = False
    return a


def node(s, cx, cy, r, label, color=CYAN, sub=None):
    ring = s.shapes.add_shape(MSO_SHAPE.OVAL, cx - r, cy - r, r * 2, r * 2)
    ring.fill.background(); ring.line.color.rgb = color; ring.line.width = Pt(2.25); ring.shadow.inherit = False
    T(s, cx - r, cy - Emu(int(r * 0.52)), r * 2, Emu(int(r * 1.1)), label, size=22, color=INK,
      bold=True, align=PP_ALIGN.CENTER)
    if sub:
        T(s, cx - r * 2, cy + r + Emu(60000), r * 4, Inches(0.4), sub, size=12, color=DIM,
          align=PP_ALIGN.CENTER)


def big(s, x, y, num, label, color=CYAN, numsize=84, line_w=Inches(1.1)):
    T(s, x, y, Inches(4.6), Inches(1.2), num, size=numsize, color=color, bold=True)
    hair(s, x, y + Inches(1.16), line_w, color)
    T(s, x, y + Inches(1.30), Inches(4.6), Inches(0.5), label, size=14, color=DIM)
    return


def kvpath(s, text):
    T(s, Inches(0.85), Inches(6.78), Inches(11.6), Inches(0.35), text, size=10, color=RGBColor(0x5E, 0x74, 0x89))


def kicker(s, text, n):
    hair(s, Inches(0.85), Inches(0.92), Inches(0.5), CYAN, Pt(2))
    T(s, Inches(1.5), Inches(0.80), Inches(9), Inches(0.35), text, size=12, color=CYAN, bold=True)
    T(s, Inches(11.6), Inches(6.78), Inches(0.9), Inches(0.35), f"{n:02d}", size=11, color=RGBColor(0x5E, 0x74, 0x89),
      align=PP_ALIGN.RIGHT)


def head(s, text, size=30, y=Inches(1.35)):
    T(s, Inches(0.85), y, Inches(11.6), Inches(1.0), text, size=size, color=INK, bold=True)


# ---------------- 01 封面 ----------------
s = S()
hair(s, Inches(0.85), Inches(1.05), Inches(1.6), CYAN, Pt(3))
T(s, Inches(0.85), Inches(1.25), Inches(11), Inches(0.4),
  "HARMONYOS  ·  MULTI-AGENT  ·  AUDITABLE", size=12, color=CYAN, bold=True)
T(s, Inches(0.85), Inches(2.05), Inches(11.6), Inches(1.3), "OH-CoBid-Lite", size=72, color=INK, bold=True)
T(s, Inches(0.85), Inches(3.45), Inches(11.6), Inches(0.7), "可审计的协作与异议处理机制", size=30, color=DIM)
hair(s, Inches(0.85), Inches(4.45), Inches(11.6), HAIR, Pt(1))
for i, (n, l) in enumerate([("24/24", "闭包审计"), ("709", "测试通过"), ("808", "跨节点字节"), ("1/4.3", "token")]):
    x = Inches(0.85 + i * 3.0)
    T(s, x, Inches(5.0), Inches(2.7), Inches(0.9), n, size=44, color=CYAN, bold=True)
    T(s, x, Inches(5.95), Inches(2.7), Inches(0.4), l, size=13, color=DIM)
T(s, Inches(0.85), Inches(6.78), Inches(11.6), Inches(0.4),
  "不要求达成共识，只要求每一条有效反对都被解决", size=13, color=RGBColor(0x5E, 0x74, 0x89))

# ---------------- 02 问题：三节点，先画线再画点 ----------------
s = S(); kicker(s, "问题", 2)
head(s, "多 Agent 讨论最常见的失败：聊成了一个人")
cx, cy = Inches(6.66), Inches(3.35)
R = Inches(0.80)
A = (cx - Inches(3.55), cy)
B = (cx + Inches(3.55), cy)
C = (cx, cy + Inches(2.35))
for p1, p2 in ((A, B), (B, C), (C, A)):
    ln = s.shapes.add_connector(1, p1[0], p1[1], p2[0], p2[1])
    ln.line.color.rgb = RGBColor(0x33, 0x50, 0x68)
    ln.line.width = Pt(1.75)
for p, lab in ((A, "A"), (B, "B"), (C, "C")):
    ring = s.shapes.add_shape(MSO_SHAPE.OVAL, p[0] - R, p[1] - R, R * 2, R * 2)
    ring.fill.solid(); ring.fill.fore_color.rgb = BG
    ring.line.color.rgb = CYAN; ring.line.width = Pt(2.5); ring.shadow.inherit = False
    T(s, p[0] - R, p[1] - Emu(int(R * 0.55)), R * 2, Emu(int(R * 1.1)), lab, size=28, color=INK,
      bold=True, align=PP_ALIGN.CENTER)
T(s, Inches(0.85), Inches(5.55), Inches(6.2), Inches(0.9),
  "三个 Agent 共享完整推理 → 答案高度一致\n交叉检查失效：没有人会说出不一样的话", size=15, color=DIM)
right_arrow(s, Inches(7.4), Inches(5.95), Inches(4.0), Pt(2), AMBER)
T(s, Inches(7.4), Inches(6.12), Inches(4.6), Inches(0.5), "所以：把「一致」和「正确」拆开", size=14, color=AMBER, bold=True)
kvpath(s, "对应实现：盲批判定 + 异构家族约束（见 README「创新点」一、二）")
# ---------------- 03 四步机制 ----------------
s = S(); kicker(s, "机制", 3)
head(s, "四个动作，把说明责任压到程序侧")
steps = [("① 盲批判定", "各 Agent 独立给结论\n不看别人的推理"),
         ("② 证据门控", "没有证据的主张\n永不生效"),
         ("③ 异议生命周期", "VALIDATED 未解决\n⇒ lock_disputed"),
         ("④ 权限分离", "Plan Lock 与\nReview Gate 两把钥匙")]
bw, gap = Inches(2.62), Inches(0.36)
for i, (h1, h2) in enumerate(steps):
    x = Inches(0.85) + i * (bw + gap)
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(2.25), bw, Inches(2.55))
    box.adjustments[0] = 0.08
    box.fill.solid(); box.fill.fore_color.rgb = RGBColor(0x10, 0x1C, 0x28)
    box.line.color.rgb = HAIR; box.line.width = Pt(1); box.shadow.inherit = False
    T(s, x + Inches(0.22), Inches(2.5), bw - Inches(0.4), Inches(0.6), h1, size=17, color=CYAN, bold=True)
    T(s, x + Inches(0.22), Inches(3.15), bw - Inches(0.4), Inches(1.2), h2, size=12, color=DIM)
    if i < 3:
        right_arrow(s, x + bw + Inches(0.03), Inches(3.5), gap - Inches(0.06), Pt(2), RGBColor(0x2B, 0x44, 0x5A))
T(s, Inches(0.85), Inches(5.25), Inches(11.6), Inches(1.2),
  "关键不在模型数量，而在「谁有权决定可以执行」被工程化：状态机、租约、资源锁、失败即拒绝。",
  size=15, color=INK)
kvpath(s, "证据：engine/（状态机与闭包审计实现）· docs/protocol.md")

# ---------------- 04 战绩 ----------------
s = S(); kicker(s, "战绩", 4)
head(s, "一次真实模型上的完整自主生命周期")
for i, (n, l, c) in enumerate([("24/24", "闭包审计 R1–R11", CYAN), ("709", "canonical pytest", CYAN),
                              ("1", "终态提交次数", CYAN), ("0", "repair 次数（budget=3）", CYAN)]):
    big(s, Inches(0.85 + i * 3.0), Inches(2.6), n, l, c, 52, Inches(2.2))
T(s, Inches(0.85), Inches(4.55), Inches(11.6), Inches(1.4),
  "全部必需任务 DONE → canonical PROJECT SUCCESS → 只读闭包审计全过；ReviewGate 真实裁决 [1,1,1,1]。",
  size=15, color=INK)
kvpath(s, "证据：engine/EVIDENCE-RUNS/r191/closure-24of24.log")

# ---------------- 05 成本 ----------------
s = S(); kicker(s, "成本", 5)
head(s, "同样的成功率，1/4.3 的 token")
base = Inches(5.9)
for i, (label, val, hmax, col, num) in enumerate([
        ("OH-CoBid-Lite\n平均 111.3", 111.3, Inches(2.3), CYAN, "111.3"),
        ("独立多 Agent\n平均 478.8", 478.8, Inches(2.3), RGBColor(0x8A, 0x4A, 0x4A), "478.8")]):
    x = Inches(4.2) + i * Inches(4.4)
    bh = Emu(int(hmax * (val / 478.8)))
    b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, base - bh, Inches(1.5), bh)
    b.adjustments[0] = 0.05
    b.fill.solid(); b.fill.fore_color.rgb = col; b.line.fill.background(); b.shadow.inherit = False
    T(s, x, base - bh - Inches(0.55), Inches(1.5), Inches(0.45), num, size=22, color=col, bold=True,
      align=PP_ALIGN.CENTER)
    T(s, x - Inches(0.3), base + Inches(0.16), Inches(2.1), Inches(0.7), label, size=12, color=DIM,
      align=PP_ALIGN.CENTER)
hair(s, Inches(3.4), base + Inches(0.04), Inches(9.6), HAIR, Pt(1))
T(s, Inches(0.85), Inches(6.55), Inches(11.6), Inches(0.4), "单位：平均 tokens / 题（900 次运行 · 5 seed · 6 方法 · 真实模型）",
  size=12, color=RGBColor(0x5E, 0x74, 0x89))
kvpath(s, "证据：deliverables/converged-submission-rc2/docs/RC2-EXPERIMENT-CLAIMS.md")

# ---------------- 06 机制归因 ----------------
s = S(); kicker(s, "机制归因", 6)
head(s, "功劳属于交叉检查 —— 我们自己也否掉了另外两项")
big(s, Inches(0.85), Inches(2.7), "0.0000", "全机制 · 未被发现的错误率", CYAN, 88, Inches(4.4))
big(s, Inches(7.4), Inches(2.7), "0.1333", "关掉交叉检查 / 单 Agent", RED, 88, Inches(4.4))
hair(s, Inches(6.2), Inches(3.6), Inches(0.9), AMBER, Pt(2))
T(s, Inches(0.85), Inches(4.75), Inches(11.6), Inches(1.1),
  "关掉它，漏检率立刻退回 0.1333；历史校准与探索在本子集上无差异。", size=16, color=INK)
T(s, Inches(0.85), Inches(5.35), Inches(11.6), Inches(0.5),
  "3 个 seed（0/1/2）上一致复现 · 15 题 × --no-debate · 真实模型", size=13, color=AMBER)
kvpath(s, "证据：results/ablation-3seed-ANALYSIS.md")

# ---------------- 07 跨节点 ----------------
s = S(); kicker(s, "跨节点", 7)
head(s, "真的发出去了：808 字节，零丢包")
T(s, Inches(0.85), Inches(2.25), Inches(11.6), Inches(1.2), "808", size=76, color=CYAN, bold=True)
T(s, Inches(0.85), Inches(3.62), Inches(11.6), Inches(0.4), "字节 · 4 条消息 · broadcast_drops = 0 · criteria_passed = true",
  size=15, color=DIM)
y = Inches(4.75)
hair(s, Inches(0.85), y, Inches(11.6), HAIR, Pt(1))
for i, t in enumerate(["桥：bridge-channel-v1.0-verified / cb285c3", "传输：DSoftBus（兼容栈）", "产物：results/l4-dsoftbus-formal-20261006.json"]):
    T(s, Inches(0.85), y + Inches(0.28) + i * Inches(0.42), Inches(11.6), Inches(0.4), t, size=13, color=DIM)
kvpath(s, "说明：Agent 决策在主机侧，设备承担传输与交互（这一点在主张页里写明）")

# ---------------- 08 设备 ----------------
s = S(); kicker(s, "鸿蒙端", 8)
head(s, "原生应用，跑在 HarmonyOS 7.0.0 设备上")
if os.path.exists(SHOT):
    s.shapes.add_picture(SHOT, Inches(0.85), Inches(2.35), height=Inches(4.1))
for i, t in enumerate(["原生 ArkTS + ArkUI，无 WebView", "真编 → 装机 → 前台运行",
                       "离线演示：随包真实快照", "服务端访问留证"]):
    T(s, Inches(7.5), Inches(2.6) + i * Inches(0.56), Inches(5.0), Inches(0.4), "· " + t, size=14, color=INK)
kvpath(s, "证据：deliverables/converged-submission-rc2/DEVICE-RUN-EVIDENCE.md")

# ---------------- 09 增量拆解 ----------------
s = S(); kicker(s, "增量拆解", 9)
head(s, "三项机制各自加了什么")
rows = [("分布式分工（多 Agent 并行）", "成功率无增量 · 成本 3 倍调用 / 4.3 倍 token", RGBColor(0x8A, 0x4A, 0x4A)),
        ("独立证据来源（交叉检查）", "漏检率 0.1333 → 0.0000（关掉即退回）", CYAN),
        ("异议生命周期（VDR）", "在引擎路径上生效：阻塞异议 ⇒ 拒绝执行", CYAN)]
y = Inches(2.5)
for i, (a, b, c) in enumerate(rows):
    hair(s, Inches(0.85), y, Inches(11.6), HAIR, Pt(1))
    T(s, Inches(0.85), y + Inches(0.22), Inches(4.6), Inches(0.8), a, size=16, color=INK, bold=True)
    T(s, Inches(5.7), y + Inches(0.24), Inches(6.8), Inches(0.8), b, size=14, color=c)
    y = y + Inches(1.18)
hair(s, Inches(0.85), y, Inches(11.6), HAIR, Pt(1))
T(s, Inches(0.85), Inches(6.3), Inches(11.6), Inches(0.5),
  "所以主张落在「交叉检查」这一项上，而不是「多 Agent 更强」。", size=14, color=AMBER)
kvpath(s, "证据：results/ablation-3seed-ANALYSIS.md · docs/SINGLE-AGENT-VS-MULTI-AGENT.md")

# ---------------- 10 边界（整页一句话） ----------------
s = S(); kicker(s, "边界", 10)
T(s, Inches(0.85), Inches(2.6), Inches(11.6), Inches(2.0),
  "我们只主张\n已经做到的。", size=54, color=INK, bold=True, sp=1.15)
hair(s, Inches(0.85), Inches(5.0), Inches(3.0), CYAN, Pt(2))
T(s, Inches(0.85), Inches(5.3), Inches(11.6), Inches(1.2),
  "已交付：可审计的协作与异议处理机制、兼容栈通信验证、鸿蒙端原生应用运行。\n更强的原生侧执行与安全形式化结论尚未证明，会逐项补齐后再加入主张。",
  size=15, color=DIM)

# ---------------- 11 复现（终端块） ----------------
s = S(); kicker(s, "复现", 11)
head(s, "三条命令，零凭据")
term = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.85), Inches(2.3), Inches(11.6), Inches(3.3))
term.adjustments[0] = 0.03
term.fill.solid(); term.fill.fore_color.rgb = RGBColor(0x06, 0x0C, 0x13)
term.line.color.rgb = HAIR; term.line.width = Pt(1); term.shadow.inherit = False
for i, (cmd, note) in enumerate([("python -m pytest -q", "709 passed"),
                                ("python tools/demo_g3.py", "一次协商，秒级，零凭据"),
                                ("python tools/make_demo_animation.py", "重新生成演示短片")]):
    yy = Inches(2.62) + i * Inches(0.92)
    T(s, Inches(1.2), yy, Inches(0.4), Inches(0.4), "›", size=18, color=CYAN, bold=True)
    T(s, Inches(1.6), yy, Inches(7.6), Inches(0.4), cmd, size=15, color=INK)
    T(s, Inches(1.6), yy + Inches(0.36), Inches(9.6), Inches(0.4), "# " + note, size=12, color=RGBColor(0x5E, 0x74, 0x89))
T(s, Inches(0.85), Inches(5.9), Inches(11.6), Inches(0.5), "三条都在本机实测通过（pytest 138 秒全绿）。", size=13, color=DIM)
kvpath(s, "脚本：tools/make_demo_animation.py · tools/make_deck.py")

# ---------------- 12 收尾 ----------------
s = S()
hair(s, Inches(0.85), Inches(2.2), Inches(1.6), CYAN, Pt(3))
T(s, Inches(0.85), Inches(2.5), Inches(11.6), Inches(1.0), "OH-CoBid-Lite", size=56, color=INK, bold=True)
T(s, Inches(0.85), Inches(3.6), Inches(11.6), Inches(0.6), "证据全在仓库里，每个数字都能点开查", size=22, color=CYAN)
hair(s, Inches(0.85), Inches(4.45), Inches(11.6), HAIR, Pt(1))
T(s, Inches(0.85), Inches(4.75), Inches(11.6), Inches(0.5),
  "24/24  ·  709  ·  808 字节 · 零丢包  ·  1/4.3 tokens  ·  0.0000 vs 0.1333（3 seed）",
  size=15, color=DIM)
T(s, Inches(0.85), Inches(6.5), Inches(11.6), Inches(0.4),
  "稚辰.  ·  上海 · 本科在读  ·  邮箱：", size=13, color=RGBColor(0x5E, 0x74, 0x89))

prs.save(OUT)
n = len(prs.slides._sldIdLst)
print("SAVED:", OUT, os.path.getsize(OUT), "bytes", n, "slides")
