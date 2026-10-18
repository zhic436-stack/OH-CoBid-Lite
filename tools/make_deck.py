# -*- coding: utf-8 -*-
"""生成 OH-CoBid-Lite 答辩 PPT（16:9，12 页）。

设计约束（按 pptx 技能）：
- 先定 16:9 画布；色值不带 #；不用 bullet 墙；一个贯穿母题（圆角大数字卡）；
- 深色开场 + 深色收尾，浅色中间（sandwich）；每个数字后挂一条证据路径；
- 生成后用 validate 校验。
"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

OUT = r"D:\OH-CoBid-Lite\docs\assets\OH-CoBid-Lite-deck.pptx"
SHOT = r"D:\OH-CoBid-Lite\docs\assets\device-offline-demo.png"

NAVY = RGBColor(0x12, 0x30, 0x4A)
BLUE = RGBColor(0x00, 0x77, 0xCC)
INK = RGBColor(0x33, 0x4E, 0x68)
GREY = RGBColor(0x4E, 0x6A, 0x82)
LIGHT = RGBColor(0xF9, 0xFF, 0xFF)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BORDER = RGBColor(0xB8, 0xE3, 0xFF)
DARK = RGBColor(0x0D, 0x1F, 0x30)

FONT = "Microsoft YaHei"
W, H = Inches(13.333), Inches(7.5)

prs = Presentation()
prs.slide_width = W
prs.slide_height = H
BLANK = prs.slide_layouts[6]


def bg(slide, color):
    r = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    r.fill.solid(); r.fill.fore_color.rgb = color; r.line.fill.background()
    r.shadow.inherit = False
    return r


def tx(slide, x, y, w, h, text, size=20, color=INK, bold=False, align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size); r.font.bold = bold
    r.font.color.rgb = color; r.font.name = FONT
    return tb


def card(slide, x, y, w, h, fill=WHITE, border=BORDER):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    s.adjustments[0] = 0.06
    s.fill.solid(); s.fill.fore_color.rgb = fill
    s.line.color.rgb = border; s.line.width = Pt(1.25)
    s.shadow.inherit = False
    return s


def numcard(slide, x, y, w, h, number, label):
    card(slide, x, y, w, h)
    tx(slide, x, y + Emu(int(h * 0.16)), w, Emu(int(h * 0.44)), number,
       size=40, color=BLUE, bold=True, align=PP_ALIGN.CENTER)
    tx(slide, x, y + Emu(int(h * 0.62)), w, Emu(int(h * 0.26)), label,
       size=13, color=INK, align=PP_ALIGN.CENTER)


def kicker(slide, text):
    tx(slide, Inches(0.9), Inches(0.62), Inches(11.5), Inches(0.4), text,
       size=13, color=BLUE, bold=True)


def title(slide, text, color=NAVY):
    tx(slide, Inches(0.9), Inches(1.02), Inches(11.5), Inches(0.9), text,
       size=30, color=color, bold=True)


def footer(slide, n):
    tx(slide, Inches(0.9), Inches(6.95), Inches(6), Inches(0.3),
       "OH-CoBid-Lite", size=10, color=GREY)
    tx(slide, Inches(11.4), Inches(6.95), Inches(1), Inches(0.3),
       f"{n} / 12", size=10, color=GREY, align=PP_ALIGN.RIGHT)


def light_slide(n, kick, head):
    s = prs.slides.add_slide(BLANK)
    bg(s, LIGHT)
    bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(0.09))
    bar.fill.solid(); bar.fill.fore_color.rgb = BLUE; bar.line.fill.background(); bar.shadow.inherit = False
    kicker(s, kick); title(s, head); footer(s, n)
    return s


# 1 封面（深色）
s = prs.slides.add_slide(BLANK); bg(s, DARK)
tx(s, Inches(0.9), Inches(1.7), Inches(11.5), Inches(0.5), "HARMONYOS · MULTI-AGENT · AUDITABLE",
   size=13, color=RGBColor(0x7F, 0xC4, 0xFF), bold=True)
tx(s, Inches(0.9), Inches(2.2), Inches(11.5), Inches(1.1), "OH-CoBid-Lite", size=54, color=WHITE, bold=True)
tx(s, Inches(0.9), Inches(3.25), Inches(11.5), Inches(0.6),
   "可审计的协作与异议处理机制", size=26, color=RGBColor(0xCA, 0xDC, 0xFC))
tx(s, Inches(0.9), Inches(3.95), Inches(11), Inches(0.5),
   "不要求达成共识，只要求每一条有效反对都被解决", size=16, color=RGBColor(0x9F, 0xB6, 0xCC))
for i, (n, l) in enumerate([("24/24", "闭包审计"), ("709", "测试通过"), ("808", "跨节点字节"), ("1/8", "token")]):
    numcard(s, Inches(0.9 + i * 3.0), Inches(5.0), Inches(2.6), Inches(1.5), n, l)
footer(s, 1)

# 2 痛点
s = light_slide(2, "问题", "多 Agent 讨论最常见的失败：聊成了一个人")
for i, t in enumerate([
    "几个 Agent 共享完整推理，答案高度一致，交叉检查失效",
    "结论被锁定时，答案仍然是错的",
    "错误已被检出，最后还是没被修正"]):
    card(s, Inches(0.9), Inches(2.25 + i * 1.05), Inches(11.5), Inches(0.86))
    tx(s, Inches(1.25), Inches(2.42 + i * 1.05), Inches(10.8), Inches(0.6), t, size=17)
tx(s, Inches(0.9), Inches(5.7), Inches(11.5), Inches(0.6),
   "做法：把「一致」和「正确」拆开。只要还有未解决的 VALIDATED 异议，结论只能是 lock_disputed，锁不上。",
   size=15, color=BLUE, bold=True)

# 3 机制四步
s = light_slide(3, "机制", "四个动作，把说明责任压到程序侧")
steps = [("① 盲批判定", "各 Agent 独立给出结论，不看别人的推理"),
         ("② 证据门控", "没有证据的主张永不生效"),
         ("③ 异议生命周期", "VALIDATED 未解决 ⇒ lock_disputed"),
         ("④ 权限分离", "Plan Lock 与 Review Gate 两把不同的钥匙")]
for i, (h, d) in enumerate(steps):
    y = Inches(2.3 + i * 1.05)
    card(s, Inches(0.9), y, Inches(11.5), Inches(0.9))
    tx(s, Inches(1.25), y + Inches(0.12), Inches(3.2), Inches(0.6), h, size=17, color=NAVY, bold=True)
    tx(s, Inches(4.6), y + Inches(0.12), Inches(7.5), Inches(0.6), d, size=15)

# 4 战绩（四个数字卡）
s = light_slide(4, "战绩", "每个数字都能点开查")
for i, (n, l) in enumerate([("24/24", "闭包审计 R1–R11"), ("709", "canonical pytest"), ("808", "跨节点字节"), ("0.0000", "未被发现的错误率")]):
    numcard(s, Inches(0.9 + i * 3.0), Inches(2.5), Inches(2.6), Inches(1.8), n, l)
tx(s, Inches(0.9), Inches(4.9), Inches(11.5), Inches(0.9),
   "真实模型上走完完整自主生命周期：全部必需任务 DONE → canonical PROJECT SUCCESS → 终态只提交一次；ReviewGate 真实裁决 [1,1,1,1]。",
   size=15, color=INK)
tx(s, Inches(0.9), Inches(5.9), Inches(11.5), Inches(0.5),
   "证据：engine/EVIDENCE-RUNS/r191/closure-24of24.log", size=12, color=GREY)

# 5 成本
s = light_slide(5, "成本", "同样的成功率，1/8 的 token")
for i, (n, l) in enumerate([("170.0", "OH-CoBid-Lite · 1 次调用"), ("1413.4", "一轮 Debate · 6 次调用")]):
    numcard(s, Inches(0.9 + i * 5.9), Inches(2.4), Inches(5.2), Inches(1.9), n, l)
tx(s, Inches(0.9), Inches(4.75), Inches(11.5), Inches(0.6), "900 次运行 · 5 个 seed · 6 种方法 · 真实模型", size=16, color=NAVY, bold=True)
tx(s, Inches(0.9), Inches(5.45), Inches(11.5), Inches(0.5), "证据：deliverables/converged-submission-rc2/docs/RC2-EXPERIMENT-CLAIMS.md", size=12, color=GREY)

# 6 机制归因
s = light_slide(6, "机制归因", "功劳属于交叉检查 —— 我们自己也否掉了另外两项")
for i, (n, l) in enumerate([("0.0000", "全机制 · 漏检率"), ("0.1333", "关掉交叉检查 / 单 Agent")]):
    numcard(s, Inches(0.9 + i * 5.9), Inches(2.35), Inches(5.2), Inches(1.9), n, l)
tx(s, Inches(0.9), Inches(4.7), Inches(11.5), Inches(0.7),
   "关掉它，漏检率立刻退回 0.1333；开着即 0.0000。历史校准与探索在本子集无差异。", size=15)
tx(s, Inches(0.9), Inches(5.5), Inches(11.5), Inches(0.5),
   "策略：15 题 × seed 0 × --no-debate，方向性证据。  证据：results/ablation-2x2-seed0-analysis/2x2-COMPLETE.md",
   size=12, color=GREY)

# 7 跨节点
s = light_slide(7, "跨节点", "真的发出去了")
numcard(s, Inches(0.9), Inches(2.35), Inches(3.6), Inches(1.9), "808", "字节 / 4 条消息")
for i, t in enumerate(["桥：bridge-channel-v1.0-verified / cb285c3",
                       "传输：DSoftBus（兼容栈）",
                       "broadcast_drops = 0，criteria_passed = true"]):
    tx(s, Inches(4.9), Inches(2.5 + i * 0.6), Inches(7.5), Inches(0.5), "·  " + t, size=15)
tx(s, Inches(0.9), Inches(4.9), Inches(11.5), Inches(0.5), "证据：results/l4-dsoftbus-formal-20261006.json", size=12, color=GREY)

# 8 鸿蒙端（放截图）
s = light_slide(8, "鸿蒙端", "原生应用跑在 HarmonyOS 7.0.0 设备上")
if os.path.exists(SHOT):
    s.shapes.add_picture(SHOT, Inches(0.9), Inches(1.95), height=Inches(4.5))
for i, t in enumerate(["原生 ArkTS + ArkUI，无 WebView", "真编 → 装机 → 前台运行",
                       "离线演示：随包真实快照", "服务端访问留证"]):
    tx(s, Inches(8.2), Inches(2.15 + i * 0.62), Inches(4.4), Inches(0.5), "·  " + t, size=15)
tx(s, Inches(0.9), Inches(6.6), Inches(11.5), Inches(0.4), "证据：deliverables/converged-submission-rc2/DEVICE-RUN-EVIDENCE.md", size=11, color=GREY)

# 9 三个机制的增量（表格）
s = light_slide(9, "增量拆解", "三项机制各自加了什么")
rows = [("分布式分工（多 Agent 并行）", "成功率无增量；成本 3 倍调用 / 4.5 倍 token"),
        ("独立证据来源（交叉检查）", "漏检率 0.1333 → 0.0000（关掉即退回）"),
        ("异议生命周期（VDR）", "在 r191 引擎路径上生效：阻塞异议 ⇒ 拒绝执行")] 
y = Inches(2.3)
for i, (a, b) in enumerate(rows):
    card(s, Inches(0.9), y, Inches(11.5), Inches(1.0))
    tx(s, Inches(1.25), y + Inches(0.16), Inches(4.4), Inches(0.6), a, size=16, color=NAVY, bold=True)
    tx(s, Inches(5.9), y + Inches(0.16), Inches(6.2), Inches(0.6), b, size=15)
    y = y + Inches(1.15)

# 10 边界（一句）
s = light_slide(10, "边界", "我们只主张已经做到的")
tx(s, Inches(0.9), Inches(2.4), Inches(11.5), Inches(1.2),
   "已实现：可审计的协作与异议处理机制；已完成：兼容栈通信验证。", size=22, color=NAVY, bold=True)
tx(s, Inches(0.9), Inches(3.7), Inches(11.5), Inches(1.2),
   "更强的原生侧执行与安全形式化结论，我们尚未证明，会逐项补齐后再加入主张。", size=16, color=GREY)

# 11 复现方式
s = light_slide(11, "复现", "三条命令，零凭据")
for i, t in enumerate(["python -m pytest -q            # 709 passed",
                       "python tools/demo_g3.py         # 一次协商，秒级",
                       "python tools/make_demo_video.py # 重新生成短片"]):
    card(s, Inches(0.9), Inches(2.35 + i * 1.1), Inches(11.5), Inches(0.9))
    tx(s, Inches(1.25), Inches(2.55 + i * 1.1), Inches(10.8), Inches(0.6), t, size=16, color=INK)

# 12 收尾（深色）
s = prs.slides.add_slide(BLANK); bg(s, DARK)
tx(s, Inches(0.9), Inches(2.3), Inches(11.5), Inches(0.9), "OH-CoBid-Lite", size=44, color=WHITE, bold=True)
tx(s, Inches(0.9), Inches(3.3), Inches(11.5), Inches(0.6), "atomgit.com/zhichen1024/OH-CoBid-Lite", size=20, color=RGBColor(0x7F, 0xC4, 0xFF))
tx(s, Inches(0.9), Inches(4.1), Inches(11.5), Inches(0.6), "证据全在仓库里，每个数字都能点开查", size=16, color=RGBColor(0x9F, 0xB6, 0xCC))
footer(s, 12)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
prs.save(OUT)
print("SAVED:", OUT, os.path.getsize(OUT), "bytes", len(prs.slides.__iter__.__self__._sldIdLst), "slides")
