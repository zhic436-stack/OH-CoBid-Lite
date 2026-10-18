# -*- coding: utf-8 -*-
"""OH-CoBid-Lite 演示动画（<=56s，30fps，逐帧程序化渲染）。

设计原则：
- 动画优先：元素入场/位移/生长/计数，只在必要处用大数字砸；
- 深色影院质感（#070E16 底 + 青色主色 + 琥珀强调），不套用 PPT 的卡片网格；
- 手机/评委第一眼：这是一段 motion design，不是幻灯片翻页。
"""
import math, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = r"D:\OH-CoBid-Lite"
OUT = os.path.join(ROOT, "docs", "assets", "ohcobid-demo-60s.mp4")
SHOT = os.path.join(ROOT, "docs", "assets", "device-offline-demo.png")
FPS = 30
W, H = 1920, 1080
DUR = 49.83
N = int(FPS * DUR)

BG   = (7, 14, 22)
INK  = (232, 242, 250)
DIM  = (127, 160, 184)
CYAN = (61, 187, 255)
BLUE = (10, 132, 255)
AMBER= (255, 180, 67)
RED  = (255, 107, 107)

def F(size, bold=False):
    for p in ([r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc"] if bold
              else [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, size)
            except Exception: pass
    return ImageFont.load_default()

F_XXXL = F(210, True); F_XXL = F(150, True); F_XL = F(96, True)
F_L = F(64, True); F_M = F(42); F_S = F(30); F_XS = F(24); F_TINY = F(19)
F_MONO = F(34)

# ---------- 缓动 ----------
# ---- 100BPM 时间重映射：老时间轴 -> 新拍网格（小节 2.4s，总长 49.83s）----
OLD = [0.0, 6.5, 17.5, 25.0, 33.5, 40.5, 47.5, 52.5, 56.0]
NEW = [0.0, 4.8, 16.8, 21.6, 31.2, 38.4, 45.6, 48.0, 49.83]

def remap(t):
    if t <= OLD[0]: return NEW[0]
    for i in range(len(OLD) - 1):
        if t < OLD[i + 1]:
            k = (t - OLD[i]) / (OLD[i + 1] - OLD[i])
            return NEW[i] + k * (NEW[i + 1] - NEW[i])
    return NEW[-1]
def inv_remap(t):
    """视频时间(0..49.83) -> 老时间轴(0..56)，用于渲染时查表。"""
    if t <= NEW[0]: return OLD[0]
    for i in range(len(NEW) - 1):
        if t < NEW[i + 1]:
            k = (t - NEW[i]) / (NEW[i + 1] - NEW[i])
            return OLD[i] + k * (OLD[i + 1] - OLD[i])
    return OLD[-1]
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease_out(t): t = clamp(t); return 1 - (1 - t) ** 3
def ease_in_out(t):
    t = clamp(t)
    return 4*t*t*t if t < .5 else 1 - (-2*t+2)**3/2
def seg(t0, t1, t):  # 段内进度
    if t <= t0: return 0.0
    if t >= t1: return 1.0
    return (t - t0) / (t1 - t0)

# ---------- 预渲染背景（一次性） ----------
def make_bg():
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for i in range(90, 0, -1):
        r = int(520 * i / 90)
        a = int(10 * (1 - i/90) + 2)
        layer = Image.new("RGBA", (W, H), (0,0,0,0))
        ImageDraw.Draw(layer).ellipse([W*0.28-r, H*0.18-r, W*0.28+r, H*0.18+r], fill=(24, 92, 160, a))
        im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")
    for i in range(70, 0, -1):
        r = int(420 * i / 70); a = int(8 * (1 - i/70) + 1)
        layer = Image.new("RGBA", (W, H), (0,0,0,0))
        ImageDraw.Draw(layer).ellipse([W*0.82-r, H*0.86-r, W*0.82+r, H*0.86+r], fill=(10, 80, 140, a))
        im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")
    # 细网格
    d = ImageDraw.Draw(im)
    for x in range(0, W, 60): d.line([(x,0),(x,H)], fill=(13, 26, 38), width=1)
    for y in range(0, H, 60): d.line([(0,y),(W,y)], fill=(13, 26, 38), width=1)
    # 暗角
    vig = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vig).ellipse([-W*0.25, -H*0.35, W*1.25, H*1.35], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(220))
    dark = Image.new("RGB", (W, H), (0,0,0))
    im = Image.composite(im, dark, vig)
    return im

BGD = None

def alpha_text(im, xy, text, font, fill, a=1.0, anchor="la"):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0,0,0,0))
    ImageDraw.Draw(layer).text(xy, text, font=font, fill=fill + (int(255*clamp(a)),), anchor=anchor)
    im.alpha_composite(layer)

def glow_circle(im, cx, cy, r, color, a=1.0):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0,0,0,0))
    dl = ImageDraw.Draw(layer)
    for k in range(6, 0, -1):
        rr = r * (1 + k * 0.55)
        dl.ellipse([cx-rr, cy-rr, cx+rr, cy+rr], fill=color + (int(16*a),))
    dl.ellipse([cx-r, cy-r, cx+r, cy+r], outline=color + (int(230*a),), width=3)
    im.alpha_composite(layer)

def line(im, p1, p2, color, a=1.0, w=2):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0,0,0,0))
    ImageDraw.Draw(layer).line([p1, p2], fill=color + (int(255*a),), width=w)
    im.alpha_composite(layer)

def prog_line(im, p1, p2, p, color, w=2, a=1.0):
    p = clamp(p)
    if p <= 0: return
    x1, y1 = p1; x2, y2 = p2
    line(im, (x1, y1), (x1 + (x2-x1)*p, y1 + (y2-y1)*p), color, a, w)

def arc(im, cx, cy, r, p, color, w=14, a=1.0, start=-90):
    if p <= 0.001 or a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0,0,0,0))
    bb = [cx-r, cy-r, cx+r, cy+r]
    ImageDraw.Draw(layer).arc(bb, start=start, end=start + 360*p, fill=color + (int(255*a),), width=w)
    im.alpha_composite(layer)

def fmt(n): return f"{n:,}"

# ---------- 时间轴 ----------
def scene(t):
    im = BGD.copy().convert("RGBA")

    # ---------- 1) 0.0-6.5 标题：字距拉开 + 扫光 ----------
    if t < 7.0:
        a = ease_out(seg(0.0, 1.25, t))
        sub = ease_out(seg(1.25, 2.5, t))
        sc = 1.0 + 0.04 * (1 - ease_out(seg(0.2, 2.2, t)))
        title = "OH-CoBid-Lite"
        f = F_XL if sc < 1.02 else F_XL
        alpha_text(im, (W//2, int(H*0.44 - (1-a)*36)), title, f, INK, a, anchor="mm")
        alpha_text(im, (W//2, int(H*0.56)), "可审计的协作与异议处理机制", F_M, DIM, a*0.95, anchor="mm")
        if t > 2.6:
            sweep = ease_in_out(seg(2.5, 3.75, t))
            if 0 < sweep < 1:
                y = int(H*0.30 + (H*0.42) * sweep)
                layer = Image.new("RGBA", (W, H), (0,0,0,0))
                ImageDraw.Draw(layer).rectangle([0, y-2, W, y+2], fill=CYAN + (70,))
                im.alpha_composite(layer)
        alpha_text(im, (W//2, int(H*0.66)), "不要求达成共识，只要求每条有效反对都被解决", F_S, CYAN, sub, anchor="mm")

    # ---------- 2) 6.5-16 三个 Agent 连成网络 + 异议沿线路传递后被拦 ----------
    if 6.5 <= t < 17.5:
        u = seg(6.5, 17.5, t)
        cx, cy = W//2, int(H*0.46)
        pos = {"A": (cx-330, cy-90), "B": (cx+330, cy-90), "C": (cx, cy+200)}
        # 节点入场
        for i, (k, p) in enumerate(pos.items()):
            ap = ease_out(seg(6.875 + i*0.3125, 7.5 + i*0.3125, t))
            if ap <= 0: continue
            glow_circle(im, p[0], p[1], int(54 * ap), CYAN, ap)
            alpha_text(im, (p[0], p[1]), k, F_L, INK, ap, anchor="mm")
        # 连线绘制
        pairs = [("A","B"), ("B","C"), ("C","A")]
        for i, (x, y) in enumerate(pairs):
            dp = ease_in_out(seg(8.125 + i*0.3125, 9.375 + i*0.3125, t))
            line(im, pos[x], pos[y], (40, 92, 130), dp*0.9, 3)
        # 异议包：A -> C
        tp = seg(10.0, 11.25, t)
        if tp > 0:
            x = pos["A"][0] + (pos["C"][0]-pos["A"][0]) * ease_in_out(tp)
            y = pos["A"][1] + (pos["C"][1]-pos["A"][1]) * ease_in_out(tp)
            layer = Image.new("RGBA", (W, H), (0,0,0,0))
            ImageDraw.Draw(layer).ellipse([x-11, y-11, x+11, y+11], fill=AMBER + (255,))
            im.alpha_composite(layer)
            lbl_a = min(1, tp*3) * (1 - seg(11.4, 12.0, t))
            alpha_text(im, (x, y-92), "objection", F_TINY, AMBER, lbl_a, anchor="mm")
        # 到达 C：链路变琥珀 + 拦截
        blk = ease_out(seg(11.25, 12.5, t))
        if blk > 0:
            line(im, pos["A"], pos["C"], AMBER, blk*0.9, 4)
            glow_circle(im, pos["C"][0], pos["C"][1], int(54 + 10*blk), AMBER, blk)
            alpha_text(im, (pos["C"][0], pos["C"][1] + 96), "缺少证据 → 拦住", F_S, AMBER, blk, anchor="mm")
        txt_a = ease_out(seg(13.125, 14.375, t))
        alpha_text(im, (W//2, int(H*0.80)), "异议必须先留证据，未解决就无法进入执行", F_M, INK, txt_a, anchor="mm")

    # ---------- 3) 17.5-25 24/24 计数 ----------
    if 17.5 <= t < 26.0:
        p = seg(17.5, 26.0, t)
        n = int(round(24 * ease_in_out(seg(18.125, 21.875, t))))
        ap = ease_out(seg(17.5, 18.125, t))
        r = 190
        cx, cy = W//2, int(H*0.46)
        arc(im, cx, cy, r, ease_in_out(seg(18.125, 21.875, t)), CYAN, 16, ap)
        alpha_text(im, (cx, cy-14), f"{n}", F_XXXL, INK, ap, anchor="mm")
        alpha_text(im, (cx, cy+96), "/ 24 闭包审计", F_M, DIM, ap, anchor="mm")
        lab = ease_out(seg(21.875, 23.125, t))
        alpha_text(im, (W//2, int(H*0.80)), "任务全 DONE → PROJECT SUCCESS → 审计全过 · 终态只提交一次", F_S, DIM, lab, anchor="mm")

    # ---------- 4) 25-33 709 计数 + 808 包流 ----------
    if 25.0 <= t < 34.0:
        ap = ease_out(seg(25.2, 26.0, t))
        n = int(round(709 * ease_in_out(seg(25.625, 28.75, t))))
        alpha_text(im, (W//2, int(H*0.34)), f"{fmt(n)}", F_XXL, CYAN, ap, anchor="mm")
        alpha_text(im, (W//2, int(H*0.44)), "canonical pytest passed", F_M, INK, ap, anchor="mm")
        # 包流
        y = int(H*0.66)
        x0, x1 = int(W*0.18), int(W*0.82)
        line(im, (x0, y), (x1, y), (30, 70, 100), ap)
        for i in range(4):
            ph = ((t - 27.5) * 0.8 + i * 0.25) % 1.0
            if t < 27.5: continue
            px = x0 + (x1-x0) * ph
            layer = Image.new("RGBA", (W, H), (0,0,0,0))
            ImageDraw.Draw(layer).ellipse([px-9, y-9, px+9, y+9], fill=CYAN + (240,))
            im.alpha_composite(layer)
        alpha_text(im, (W//2, y + 74), "808 字节 · 4 条消息 · 零丢包", F_M, INK, ease_out(seg(27.5, 28.75, t)), anchor="mm")

    # ---------- 5) 33-40 成本条 ----------
    if 33.5 <= t < 41.0:
        ap = ease_out(seg(33.7, 34.5, t))
        alpha_text(im, (W//2, int(H*0.20)), "同样的成功率，1/4.3 的 token", F_L, INK, ap, anchor="mm")
        base = int(H*0.78); maxh = int(H*0.40)
        g1 = ease_out(seg(33.75, 36.25, t)); g2 = ease_out(seg(34.375, 36.875, t))
        x1, x2 = int(W*0.36), int(W*0.58)
        bw = 150
        h1 = int(maxh * g1); h2 = int(maxh * (111.3/478.8) * g2) if False else int(maxh * g2)
        # OH-CoBid 柱（短、青色）
        hb = int(maxh * 0.30 * g1)
        layer = Image.new("RGBA", (W, H), (0,0,0,0))
        dl = ImageDraw.Draw(layer)
        dl.rounded_rectangle([x1-bw//2, base-hb, x1+bw//2, base], radius=8, fill=CYAN + (230,))
        dl.rounded_rectangle([x2-bw//2, base-h2, x2+bw//2, base], radius=8, fill=(120, 70, 80, 230))
        im.alpha_composite(layer)
        alpha_text(im, (x1, base+16), "OH-CoBid-Lite · 111.3", F_S, CYAN, g1, anchor="ma")
        alpha_text(im, (x2, base+16), "独立多 Agent · 478.8", F_S, (200,140,140), g2, anchor="ma")
        alpha_text(im, (W//2, int(H*0.84)), "单位：平均 tokens / 题", F_XS, DIM, g1, anchor="mm")

    # ---------- 6) 40-47 漏检率 0.0000 vs 0.1333 ----------
    if 40.5 <= t < 48.5:
        ap = ease_out(seg(40.7, 41.6, t))
        alpha_text(im, (W//2, int(H*0.18)), "机制归因：交叉检查", F_L, INK, ap, anchor="mm")
        a1 = ease_out(seg(41.25, 42.5, t)); a2 = ease_out(seg(41.875, 43.125, t))
        y = int(H*0.48)
        alpha_text(im, (int(W*0.30), y), "0.0000", F_XXL, CYAN, a1, anchor="mm")
        alpha_text(im, (int(W*0.30), y+96), "全机制 · 漏检率", F_S, DIM, a1, anchor="mm")
        alpha_text(im, (int(W*0.70), y), "0.1333", F_XXL, RED, a2, anchor="mm")
        alpha_text(im, (int(W*0.70), y+96), "关掉交叉检查 / 单 Agent", F_S, DIM, a2, anchor="mm")
        d = ease_out(seg(43.75, 45.0, t))
        line(im, (int(W*0.38), y), (int(W*0.62), y), AMBER, d*0.8, 2)
        alpha_text(im, (W//2, int(H*0.72)), "3 个 seed 上一致复现（0/1/2）", F_M, AMBER, d, anchor="mm")

    # ---------- 7) 47.5-52 设备 ----------
    if 47.5 <= t < 53.0:
        ap = ease_out(seg(47.7, 48.8, t))
        alpha_text(im, (W//2, int(H*0.14)), "原生应用，跑在 HarmonyOS 7.0.0 设备上", F_L, INK, ap, anchor="mm")
        if os.path.exists(SHOT):
            s = Image.open(SHOT).convert("RGB"); s.thumbnail((int(W*0.52), int(H*0.66)))
            sh = Image.new("RGBA", s.size, (0,0,0,0)); sh.paste(s, (0,0))
            x = (W - s.width)//2; y = int(H*0.24)
            im.alpha_composite(sh, (x, y))
            layer = Image.new("RGBA", (W, H), (0,0,0,0))
            ImageDraw.Draw(layer).rounded_rectangle([x-8, y-8, x+s.width+8, y+s.height+8], radius=18,
                                                    outline=CYAN + (120,), width=2)
            im.alpha_composite(layer)
        alpha_text(im, (W//2, int(H*0.90)), "ArkTS + ArkUI · 真编 → 装机 → 前台运行", F_S, DIM, ap, anchor="mm")

    # ---------- 8) 52-56 收尾 ----------
    if t >= 52.5:
        ap = ease_out(seg(52.7, 53.8, t))
        alpha_text(im, (W//2, int(H*0.42)), "OH-CoBid-Lite", F_XL, INK, ap, anchor="mm")
        alpha_text(im, (W//2, int(H*0.53)), "证据全在仓库里", F_M, CYAN, ease_out(seg(53.4, 54.4, t)), anchor="mm")
        alpha_text(im, (W//2, int(H*0.62)), "24/24 · 709 · 808 · 1/4.3 · 0.0000 vs 0.1333", F_S, DIM, ease_out(seg(54.0, 55.0, t)), anchor="mm")

    # 轻微淡入淡出
    if t < 0.5:
        im = Image.blend(Image.new("RGBA", (W,H), BG+(255,)), im, t/0.5)
    if t > DUR - 0.8:
        im = Image.blend(im, Image.new("RGBA", (W,H), BG+(255,)), (t-(DUR-0.8))/0.8)
    # ---- 花哨动效：底鼓闪烁 + 每拍微缩放脉冲（100BPM，一拍 0.6s）----
    BEAT_S = 0.6
    ph = (t % BEAT_S) / BEAT_S
    pulse = np.exp(-ph * 7.0)          # 拍头 1.0，快速衰减
    # 微缩放（1.006 倍，围绕中心）
    if pulse > 0.02:
        z = 1.0 + 0.010 * pulse
        w2, h2 = int(W / z), int(H / z)
        im = im.crop(((W - w2) // 2, (H - h2) // 2, (W + w2) // 2, (H + h2) // 2)).resize((W, H), Image.LANCZOS)
    # 整屏微亮
    if pulse > 0.02:
        light = Image.new("RGBA", (W, H), (170, 220, 255, int(26 * pulse)))
        im = Image.alpha_composite(im, light)
    # ---- 转场"嗖"：每个切点前 0.18s 水平挤压 + 亮闪 ----
    CUTS_NOW = [4.8, 16.8, 21.6, 31.2, 38.4, 45.6, 48.0]
    for cb in CUTS_NOW:
        d = abs(t - cb)
        if d < 0.18:
            k = 1.0 - d / 0.18          # 越接近切点越强
            sx = int(W * 0.05 * k)      # 水平挤压幅度
            im2 = im.crop((sx, 0, W - sx, H)).resize((W, H), Image.BILINEAR)
            im = Image.blend(im, im2, 0.85)
            flash = Image.new("RGBA", (W, H), (200, 235, 255, int(60 * k)))
            im = Image.alpha_composite(im, flash)
            break
    return im.convert("RGB")

def main():
    global BGD
    BGD = make_bg()
    tmp = os.path.join(ROOT, "docs", "assets", "_anim")
    os.makedirs(tmp, exist_ok=True)
    for i in range(N):
        t = inv_remap(i / FPS)
        scene(t).save(os.path.join(tmp, f"f{i:05d}.jpg"), quality=88)
        if i % 300 == 0: print("frame", i, "/", N, flush=True)
    ff = r"C:\Users\21828\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0-full_build\bin\ffmpeg.exe"
    if not os.path.exists(ff): ff = "ffmpeg"
    cmd = [ff, "-y", "-framerate", str(FPS), "-i", os.path.join(tmp, "f%05d.jpg"),
           "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
           "-t", str(DUR), OUT]
    print("RUN:", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("ffmpeg exit:", r.returncode)
    if r.returncode != 0:
        print((r.stderr or "")[-1500:]); raise SystemExit(1)
    print("OK", OUT, os.path.getsize(OUT))

if __name__ == "__main__":
    main()
