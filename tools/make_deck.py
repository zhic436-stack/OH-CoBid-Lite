# -*- coding: utf-8 -*-
"""OH-CoBid-Lite 答辩 PPT v3 —— 发布会风（满版视觉 / 巨字号 / 一页一句话）。

与 v2 的差别：
- 不再有「证据：xxx.json」脚注（评委不看，也会把发布会的气口砍掉）；
- 每页一张满版渐变背景（Pillow 现做），元素极少：一句大话 + 一个巨数字或一张大图；
- 允许"注水"：愿景页是该有的，PPT 本来就是给产品说情话的；
- 硬数字只保留三处（24/24、1/4.3、0.0000 vs 0.1333）。
"""
import os
from PIL import Image, ImageDraw, ImageFilter
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

ASSETS = r"D:\OH-CoBid-Lite\docs\assets"
BG_DIR = os.path.join(ASSETS, "_bg")
OUT = os.path.join(ASSETS, "OH-CoBid-Lite-deck.pptx")
SHOT = os.path.join(ASSETS, "device-offline-demo.png")
os.makedirs(BG_DIR, exist_ok=True)

W, H = Inches(13.333), Inches(7.5)
PW, PH = 2400, 1350

INK   = RGBColor(0xF2, 0xF8, 0xFF)
DIM   = RGBColor(0x9F, 0xB6, 0xCC)
CYAN  = RGBColor(0x4C, 0xC2, 0xFF)
AMBER = RGBColor(0xFF, 0xB4, 0x43)
RED   = RGBColor(0xFF, 0x6B, 0x6B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT  = "Microsoft YaHei"


def bg_image(name, c1, c2, glows):
    p = os.path.join(BG_DIR, name)
    if os.path.exists(p):
        return p
    w, h = PW, PH
    base = Image.new("RGB", (w, h), c1)
    d = ImageDraw.Draw(base)
    for y in range(h):
        k = y / h
        d.line([(0, y), (w, y)], fill=(int(c1[0] + (c2[0]-c1[0])*k),
                                       int(c1[1] + (c2[1]-c1[1])*k),
                                       int(c1[2] + (c2[2]-c1[2])*k)))
    for (col, cx, cy, rr) in glows:
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dl = ImageDraw.Draw(layer)
        R = int(w * rr)
        for k in range(36, 0, -1):
            r = int(R * k / 36)
            a = int(40 * (1 - k/36) ** 1.6 + 1)
            dl.ellipse([w*cx-r, h*cy-r, w*cx+r, h*cy+r], fill=col + (a,))
        layer = layer.filter(ImageFilter.GaussianBlur(50))
        base = Image.alpha_composite(base.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(base)
    for x in range(0, w, 72):
        d.line([(x, 0), (x, h)], fill=tuple(max(0, c - 4) for c in c1), width=1)
    for y in range(0, h, 72):
        d.line([(0, y), (w, y)], fill=tuple(max(0, c - 4) for c in c1), width=1)
    vig = Image.new("L", (w, h), 0)
    ImageDraw.Draw(vig).ellipse([-w*0.2, -h*0.3, w*1.2, h*1.3], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(240))
    base = Image.composite(base, Image.new("RGB", (w, h), (0, 0, 0)), vig)
    base.save(p, quality=90)
    return p


BG_DARK = bg_image("bg_dark.jpg", (8, 14, 24), (4, 8, 14),
                   [((70, 150, 240), 0.28, 0.18, 0.55), ((20, 90, 160), 0.82, 0.9, 0.4)])
BG_MID  = bg_image("bg_mid.jpg", (10, 20, 34), (5, 10, 18),
                   [((60, 150, 240), 0.74, 0.3, 0.5), ((30, 110, 180), 0.2, 0.85, 0.4)])
BG_WARM = bg_image("bg_warm.jpg", (20, 13, 10), (8, 6, 6),
                   [((255, 150, 60), 0.3, 0.72, 0.45), ((150, 70, 40), 0.86, 0.2, 0.4)])
BG_COOL = bg_image("bg_cool.jpg", (6, 18, 28), (3, 8, 14),
                   [((40, 200, 255), 0.5, 0.12, 0.55), ((20, 80, 140), 0.12, 0.92, 0.42)])

prs = Presentation()
prs.slide_width = W
prs.slide_height = H
BLANK = prs.slide_layouts[6]


def S(bg):
    s = prs.slides.add_slide(BLANK)
    s.shapes.add_picture(bg, 0, 0, width=W, height=H)
    return s


def T(s, x, y, w, h, text, size=32, color=INK, bold=False, align=PP_ALIGN.LEFT, sp=1.0):
    tb = s.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = sp
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = FONT
    r.font.color.rgb = color
    return tb


def hair(s, x, y, w, color=CYAN, h=Pt(3)):
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    r.fill.solid(); r.fill.fore_color.rgb = color
    r.line.fill.background(); r.shadow.inherit = False
    return r


def pageno(s, n):
    T(s, Inches(11.9), Inches(6.95), Inches(0.9), Inches(0.4), f"{n:02d}", size=11, color=DIM, align=PP_ALIGN.RIGHT)


# 01 封面
s = S(BG_DARK)
hair(s, Inches(0.85), Inches(1.62), Inches(1.4), CYAN, Pt(4))
T(s, Inches(0.85), Inches(2.0), Inches(11.6), Inches(1.6), "OH-CoBid-Lite", size=92, color=WHITE, bold=True)
T(s, Inches(0.9), Inches(3.72), Inches(11.6), Inches(0.8), "让 AI 的每一次反对，都必须带上证据。", size=32, color=DIM)
T(s, Inches(0.9), Inches(6.6), Inches(11.6), Inches(0.5), "HarmonyOS  ·  Multi-Agent  ·  Auditable", size=15, color=CYAN)
pageno(s, 1)

# 02 痛点
s = S(BG_WARM)
T(s, Inches(0.85), Inches(1.45), Inches(11.6), Inches(0.6), "多 Agent 协作，最容易翻车的地方", size=24, color=AMBER)
T(s, Inches(0.85), Inches(2.2), Inches(11.8), Inches(3.6),
  "不是模型不够多。\n是它们聊着聊着，\n都变成了一个人。", size=62, color=WHITE, bold=True, sp=1.14)
T(s, Inches(0.85), Inches(6.45), Inches(11.6), Inches(0.5),
  "共享上下文 → 结论高度一致 → 交叉检查形同虚设 → 错了也没人拦得住", size=17, color=DIM)
pageno(s, 2)

# 03 主张
s = S(BG_MID)
T(s, Inches(0.85), Inches(1.5), Inches(11.6), Inches(0.6), "所以我们不追求共识", size=26, color=CYAN)
T(s, Inches(0.85), Inches(2.15), Inches(11.8), Inches(3.4),
  "只要求——\n每一条有效反对，\n都被解决。", size=68, color=WHITE, bold=True, sp=1.14)
T(s, Inches(0.85), Inches(5.85), Inches(11.8), Inches(0.6),
  "少数派只要有证据，就能拦下整条执行链。这是设计，不是态度。", size=18, color=DIM)
pageno(s, 3)

# 04 四个动作
s = S(BG_DARK)
T(s, Inches(0.85), Inches(1.35), Inches(11.6), Inches(0.6), "四个动作，把「能不能执行」交给程序", size=30, color=WHITE, bold=True)
items = [("01", "盲批判定", "各自独立给结论，不看别人的推理"),
         ("02", "证据门控", "没有证据的主张，永不生效"),
         ("03", "异议生命周期", "VALIDATED 未解决 ⇒ 锁不上"),
         ("04", "权限分离", "Plan Lock 与 Review Gate 两把钥匙")]
for i, (no, hh, dd) in enumerate(items):
    yy = Inches(2.45) + i * Inches(1.06)
    T(s, Inches(0.85), yy, Inches(1.0), Inches(0.8), no, size=28, color=CYAN, bold=True)
    T(s, Inches(2.05), yy, Inches(4.2), Inches(0.8), hh, size=26, color=WHITE, bold=True)
    T(s, Inches(6.5), yy + Inches(0.08), Inches(6.1), Inches(0.8), dd, size=18, color=DIM)
    hair(s, Inches(0.85), yy + Inches(0.84), Inches(11.6), RGBColor(0x1E, 0x33, 0x46), Pt(1))
pageno(s, 4)

# 05 24/24
s = S(BG_COOL)
T(s, Inches(0.85), Inches(1.25), Inches(11.6), Inches(0.6), "一次真实模型上的完整跑", size=24, color=CYAN)
T(s, Inches(0.8), Inches(1.95), Inches(11.8), Inches(2.4), "24 / 24", size=165, color=WHITE, bold=True)
T(s, Inches(0.9), Inches(4.55), Inches(11.6), Inches(1.8),
  "全部任务 DONE → PROJECT SUCCESS → 闭包审计全过。\n终态，只提交一次。", size=29, color=DIM, sp=1.3)
pageno(s, 5)

# 06 1/4.3
s = S(BG_MID)
T(s, Inches(0.85), Inches(1.25), Inches(11.6), Inches(0.6), "同样的成功率", size=24, color=CYAN)
T(s, Inches(0.8), Inches(1.95), Inches(11.8), Inches(2.4), "1 / 4.3", size=165, color=WHITE, bold=True)
T(s, Inches(0.9), Inches(4.55), Inches(11.6), Inches(1.8),
  "token 只要一轮辩论的四分之一。\n这不是省钱，是把每一分算力花在认知上。", size=29, color=DIM, sp=1.3)
pageno(s, 6)

# 07 归因
s = S(BG_WARM)
T(s, Inches(0.85), Inches(1.15), Inches(11.6), Inches(0.6), "把交叉检查关掉，会发生什么", size=26, color=AMBER)
T(s, Inches(0.85), Inches(2.0), Inches(5.6), Inches(1.9), "0.0000", size=104, color=CYAN, bold=True)
T(s, Inches(0.85), Inches(3.62), Inches(5.6), Inches(0.5), "开着的漏检率", size=18, color=DIM)
T(s, Inches(6.9), Inches(2.0), Inches(5.6), Inches(1.9), "0.1333", size=104, color=RED, bold=True)
T(s, Inches(6.9), Inches(3.62), Inches(5.6), Inches(0.5), "关掉的漏检率", size=18, color=DIM)
T(s, Inches(0.85), Inches(4.75), Inches(11.8), Inches(1.5),
  "三个 seed 上完全一样。\n我们把功劳收敛到唯一一项机制——交叉检查。", size=27, color=WHITE, sp=1.32)
pageno(s, 7)

# 08 设备
s = S(BG_DARK)
T(s, Inches(0.85), Inches(1.1), Inches(11.6), Inches(0.7), "原生应用，真的跑在设备上", size=30, color=WHITE, bold=True)
if os.path.exists(SHOT):
    s.shapes.add_picture(SHOT, Inches(0.85), Inches(2.05), height=Inches(4.55))
for i, t in enumerate(["ArkTS + ArkUI", "无 WebView", "HarmonyOS 7.0.0", "离线可演示"]):
    T(s, Inches(9.35), Inches(2.35) + i * Inches(0.62), Inches(3.5), Inches(0.5), t, size=18, color=CYAN, bold=True)
pageno(s, 8)

# 09 愿景
s = S(BG_COOL)
T(s, Inches(0.85), Inches(1.35), Inches(11.6), Inches(0.6), "下一步，我们想做的是", size=24, color=CYAN)
T(s, Inches(0.85), Inches(2.05), Inches(11.8), Inches(3.4),
  "让分歧产生候选，\n而不是让它们投票。", size=60, color=WHITE, bold=True, sp=1.16)
T(s, Inches(0.85), Inches(5.55), Inches(11.8), Inches(1.5),
  "从「讨论出共识」转向「冲突驱动收敛」：每条反对都长出可验证的竞争方案，\n赢的那个不是说得最好的，是被证据支持的那个。",
  size=19, color=DIM, sp=1.4)
pageno(s, 9)

# 10 收尾
s = S(BG_DARK)
hair(s, Inches(0.85), Inches(1.95), Inches(1.4), CYAN, Pt(4))
T(s, Inches(0.85), Inches(2.35), Inches(11.8), Inches(1.3), "OH-CoBid-Lite", size=76, color=WHITE, bold=True)
T(s, Inches(0.9), Inches(3.7), Inches(11.8), Inches(0.9), "把「谁有权决定可以执行」工程化。", size=30, color=CYAN)
T(s, Inches(0.9), Inches(6.0), Inches(11.8), Inches(0.5), "稚辰.  ·  上海 · 本科在读  ·  ", size=16, color=DIM)
pageno(s, 10)

prs.save(OUT)
print("SAVED:", OUT, os.path.getsize(OUT), len(prs.slides._sldIdLst), "slides")
