# -*- coding: utf-8 -*-
"""OH-CoBid-Lite 演示片 v2 —— 五幕叙事版（100BPM / 49.83s / 30fps）。

与 v1 的区别：不再是"数字战报 + 白屏闪"，而是逐幕运动设计：
  A 0–9.6   痛点：三个光点逐渐汇聚成一个（趋同），融合时爆散出环
  B 9.6–21.6 答案：一条异议高速撞向执行门，门震颤、锁转红、被拦下
  C 21.6–31.2 三创新：三块玻璃面板从左侧翻入，各带自己的小动效
  D 31.2–40.8 真数据：24/24 · 709 · 808 · 1/4.3 弹入 + 扫光
  E 40.8–49.83 定位：四层结构自下而上点亮，我们这层高亮呼吸
节拍：拍 0.6s，小节 2.4s，所有动作起止落在拍上。
"""
import math, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = r"D:\OH-CoBid-Lite"
OUT = os.path.join(ROOT, "docs", "assets", "ohcobid-demo-v2.mp4")
FPS, W, H = 30, 1920, 1080
DUR = 49.83
N = int(FPS * DUR)
BEAT, BAR = 0.6, 2.4

BG = (6, 11, 18)
INK = (240, 247, 255)
DIM = (140, 168, 190)
CYAN = (70, 200, 255)
BLUE = (40, 120, 255)
AMBER = (255, 176, 64)
RED = (255, 92, 92)
VIOLET = (150, 120, 255)
GLASS = (16, 26, 38)


def F(size, bold=False):
    for p in ([r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc"] if bold
              else [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, size)
            except Exception: pass
    return ImageFont.load_default()


F_XL, F_L, F_M, F_S = F(120, True), F(76, True), F(48), F(30)
F_NUM, F_BIG, F_TAG = F(150, True), F(230, True), F(24)


def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def eo(t): t = clamp(t); return 1 - (1 - t) ** 3
def eio(t):
    t = clamp(t)
    return 4*t*t*t if t < .5 else 1 - (-2*t+2)**3/2
def back(t, s=1.7):                     # overshoot
    t = clamp(t) - 1
    return 1 + (s + 1) * t**3 + s * t**2
def seg(t0, t1, t):
    if t <= t0: return 0.0
    if t >= t1: return 1.0
    return (t - t0) / (t1 - t0)


def make_bg():
    im = Image.new("RGB", (W, H), BG)
    for i in range(70, 0, -1):
        r = int(900 * i / 70); a = int(9 * (1 - i/70) + 1)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse([W*0.18-r, H*0.22-r, W*0.18+r, H*0.22+r], fill=(20, 90, 150, a))
        im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(im)
    for x in range(0, W, 96): d.line([(x, 0), (x, H)], fill=(10, 20, 30), width=1)
    for y in range(0, H, 96): d.line([(0, y), (W, y)], fill=(10, 20, 30), width=1)
    return im


BGD = None


def text(im, xy, s, f, fill, a=1.0, anchor="la", tracking=0):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = fill + (int(255 * clamp(a)),)
    if tracking == 0:
        d.text(xy, s, font=f, fill=col, anchor=anchor)
    else:
        x, y = xy
        for ch in s:
            d.text((x, y), ch, font=f, fill=col, anchor=anchor)
            x += d.textlength(ch, font=f) + tracking
    im.alpha_composite(layer)


def dot(im, cx, cy, r, col, a=1.0, glow=True):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if glow:
        for k in range(5, 0, -1):
            rr = r * (1 + k * 0.7)
            d.ellipse([cx-rr, cy-rr, cx+rr, cy+rr], fill=col + (int(10*a),))
    d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=col + (int(240*a),))
    im.alpha_composite(layer)


def ring(im, cx, cy, r, col, a=1.0, w=3):
    if a <= 0.01 or r <= 0: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse([cx-r, cy-r, cx+r, cy+r], outline=col + (int(220*a),), width=w)
    im.alpha_composite(layer)


def line(im, p1, p2, col, a=1.0, w=3):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).line([p1, p2], fill=col + (int(220*a),), width=w)
    im.alpha_composite(layer)


def glass(im, x, y, w, h, col, a=1.0, border=2):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x, y, x+w, y+h], radius=18, fill=GLASS + (int(210*a),),
                        outline=col + (int(180*a),), width=border)
    d.rounded_rectangle([x+1, y+1, x+w-1, y+14], radius=14, fill=(255, 255, 255, int(10*a)))
    im.alpha_composite(layer)


def scene(t):
    im = BGD.copy().convert("RGBA")

    # ============ A 0–9.6 痛点：三光点汇聚 ============
    if t < 10.4:
        cx, cy = W // 2, int(H * 0.46)
        R0 = 330
        pts = [(cx + math.cos(a) * R0, cy + math.sin(a) * R0) for a in (-math.pi/2, math.pi/6, 5*math.pi/6)]
        conv = eio(seg(1.2, 6.0, t))            # 汇聚进度
        spread = back(seg(5.6, 6.6, t))
        if t < 6.0:
            for i, p in enumerate(pts):
                x = p[0] + (cx - p[0]) * conv
                y = p[1] + (cy - p[1]) * conv
                if conv < 0.02:
                    line(im, (x, y), (cx, cy), (40, 80, 110), 0.5, 2)
                dot(im, x, y, 22, CYAN, eo(seg(0.2 + i*0.12, 0.9 + i*0.12, t)))
        # 融合爆环
        bo = seg(6.0, 7.4, t)
        if 0 < bo < 1:
            ring(im, cx, cy, int(60 + 600 * eo(bo)), AMBER, (1 - bo) * 0.9, 5)
        if t >= 6.0:
            dot(im, cx, cy, int(30 + 6 * math.sin(t * 12)), AMBER, 1.0)
        text(im, (W//2, int(H*0.78)), "三个 AI 一起讨论，最后都说一样的话", F_M, INK,
             eo(seg(2.0, 3.2, t)), anchor="mm")
        text(im, (W//2, int(H*0.86)), "共享上下文 → 结论趋同 → 交叉检查失效", F_S, DIM,
             eo(seg(6.6, 7.6, t)), anchor="mm")

    # ============ B 9.6–21.6 答案：异议撞门 ============
    if 10.2 <= t < 22.2:
        gate_x = int(W * 0.66)
        gate_y0, gate_y1 = int(H*0.24), int(H*0.70)
        # 门体
        gp = eo(seg(10.2, 11.2, t))
        glass(im, gate_x, gate_y0, 240, gate_y1 - gate_y0, (60, 120, 180), gp, 3)
        text(im, (gate_x + 120, gate_y0 - 46), "执行门", F_S, DIM, gp, anchor="mm")
        # 锁
        lp = eo(seg(10.8, 11.6, t))
        hit = seg(14.4, 14.9, t)                # 撞击瞬间
        lock_col = AMBER if hit < 0.5 else RED
        shake = 0
        if 0 < hit < 1:
            shake = int(10 * math.sin(hit * 40) * (1 - hit))
        ring(im, gate_x + 120 + shake, gate_y0 + 120 + shake, 34, lock_col, lp, 4)
        text(im, (gate_x + 120 + shake, gate_y0 + 120 + shake), "锁", F_S, lock_col, lp, anchor="mm")
        # 异议粒子飞行
        fp = eio(seg(11.4, 14.4, t))
        if fp > 0:
            sx, sy = int(W*0.10), int(H*0.47)
            ex, ey = gate_x - 6, gate_y0 + 120
            x = sx + (ex - sx) * fp
            y = sy + (ey - sy) * fp
            for k in range(6):                  # 拖尾
                kk = max(0.0, fp - k * 0.045)
                tx = sx + (ex - sx) * kk; ty = sy + (ey - sy) * kk
                dot(im, tx, ty, max(2, 13 - k*2), AMBER, (1 - k/6) * 0.8, False)
            dot(im, x, y, 16, AMBER, 1.0)
        # 结论
        text(im, (int(W*0.10), int(H*0.80)), "没有证据", F_L, INK, eo(seg(15.0, 16.0, t)))
        text(im, (int(W*0.10), int(H*0.88)), "就拦住", F_L, RED, eo(seg(15.4, 16.4, t)))

    # ============ C 21.6–31.2 三创新：面板翻入 ============
    if 22.2 <= t < 31.8:
        heads = [("盲批判定", "各自独立给结论\n不看别人的推理", CYAN),
                 ("证据门控", "没有证据的主张\n永不生效", BLUE),
                 ("权限分离", "Plan Lock 与\nReview Gate 两把钥匙", VIOLET)]
        pw, gap = 470, 40
        total = pw * 3 + gap * 2
        x0 = (W - total) // 2
        y0, ph = int(H*0.28), 420
        for i, (h1, h2, col) in enumerate(heads):
            p = eio(seg(22.2 + i*0.6, 23.0 + i*0.6, t))
            if p <= 0: continue
            x = x0 + i * (pw + gap)
            # 翻入：从下方 60px + 轻微缩放
            yy = y0 + int((1 - p) * 60)
            sc = 0.94 + 0.06 * p
            w2, h2p = int(pw * sc), int(ph * sc)
            box = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(box)
            d.rounded_rectangle([x + (pw-w2)//2, yy + (ph-h2p)//2, x + (pw-w2)//2 + w2, yy + (ph-h2p)//2 + h2p],
                                radius=20, fill=GLASS + (235,), outline=col + (int(200*p),), width=3)
            im.alpha_composite(box)
            text(im, (x + pw//2, yy + 90), h1, F_M, col, p, anchor="mm")
            text(im, (x + pw//2, yy + 230), h2, F_S, DIM, p, anchor="mm")
            # 小母题
            if i == 0:
                for k in range(3):
                    ak = t * 1.6 + k * 2.1
                    dot(im, x + pw//2 + int(math.cos(ak) * 90), yy + 320 + int(math.sin(ak) * 30), 7, col, p, False)
            elif i == 1:
                ring(im, x + pw//2, yy + 320, 26, col, p * abs(math.sin(t * 4)), 3)
            else:
                line(im, (x + pw//2 - 60, yy + 320), (x + pw//2, yy + 300), col, p, 3)
                line(im, (x + pw//2, yy + 300), (x + pw//2 + 60, yy + 320), col, p, 3)

    # ============ D 31.2–40.8 数据弹入 ============
    if 31.8 <= t < 41.4:
        items = [("24/24", "闭包审计全过", 31.8), ("709", "canonical pytest", 33.0),
                 ("808", "跨节点字节 · 零丢包", 34.2), ("1/4.3", "同样的成功率，token 更省", 35.4)]
        for i, (num, lab, t0) in enumerate(items):
            p = back(seg(t0, t0 + 0.55, t))
            if p <= 0: continue
            row = i // 2; col_i = i % 2
            cx = int(W * (0.28 + 0.44 * col_i))
            cy = int(H * (0.36 + 0.33 * row))
            size = int(F_BIG.size * (0.86 + 0.14 * p))
            f = F(size, True)
            a = clamp(p)
            text(im, (cx, cy), num, f, CYAN if i % 2 == 0 else AMBER, a, anchor="mm")
            text(im, (cx, cy + 120), lab, F_S, DIM, a, anchor="mm")
            # 扫光
            sw = seg(t0 + 0.3, t0 + 1.0, t)
            if 0 < sw < 1:
                x = int(cx - 260 + 520 * sw)
                line(im, (x, cy - 90), (x, cy + 90), (200, 240, 255), 0.35 * (1 - abs(sw - 0.5) * 2), 2)

    # ============ E 40.8–49.83 定位 ============
    if 41.4 <= t:
        layers = [("应用与场景", (44, 62, 80)), ("协作与决策层 · OH-CoBid-Lite", CYAN),
                  ("模型层（异构约束强制不同）", (44, 62, 80)), ("设备与传输 · HarmonyOS", (44, 62, 80))]
        bh, gap2 = 86, 22
        x0 = int(W * 0.16); bw = int(W * 0.68)
        base = int(H * 0.70)
        for i in range(len(layers) - 1, -1, -1):   # 自下而上点亮
            name, col = layers[i]
            p = eio(seg(41.4 + (len(layers) - 1 - i) * 0.6, 42.1 + (len(layers) - 1 - i) * 0.6, t))
            if p <= 0: continue
            y = base - (i + 1) * (bh + gap2)
            is_ours = (i == 1)
            breath = 0.85 + 0.15 * abs(math.sin(t * 3.0)) if is_ours else 1.0
            glass(im, x0, y, bw, bh, col, p * breath, 3 if is_ours else 1)
            text(im, (x0 + 30, y + bh//2), name, F_S, col if is_ours else DIM, p, anchor="lm")
        text(im, (W//2, int(H*0.16)), "不做模型，也不做设备。做中间那一层。", F_L, INK,
             eo(seg(43.0, 44.2, t)), anchor="mm")
        text(im, (W//2, int(H*0.86)), "OH-CoBid-Lite · 让每一次反对都带上证据", F_M, CYAN,
             eo(seg(46.0, 47.2, t)), anchor="mm")

    # 每拍微亮（比 v1 弱得多，只做呼吸）
    ph = (t % BEAT) / BEAT
    pulse = math.exp(-ph * 9)
    light = Image.new("RGBA", (W, H), (160, 210, 255, int(9 * pulse)))
    im = Image.alpha_composite(im, light)

    if t < 0.4:
        im = Image.blend(Image.new("RGBA", (W, H), BG + (255,)), im, t / 0.4)
    if t > DUR - 0.9:
        im = Image.blend(im, Image.new("RGBA", (W, H), BG + (255,)), (t - (DUR - 0.9)) / 0.9)
    return im.convert("RGB")


def main():
    global BGD
    BGD = make_bg()
    tmp = os.path.join(ROOT, "docs", "assets", "_v2")
    os.makedirs(tmp, exist_ok=True)
    for i in range(N):
        scene(i / FPS).save(os.path.join(tmp, f"f{i:05d}.jpg"), quality=90)
    ff = r"C:\Users\21828\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0-full_build\bin\ffmpeg.exe"
    if not os.path.exists(ff): ff = "ffmpeg"
    cmd = [ff, "-y", "-framerate", str(FPS), "-i", os.path.join(tmp, "f%05d.jpg"),
           "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "22",
           "-t", str(DUR), OUT]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("ffmpeg exit:", r.returncode)
    if r.returncode != 0:
        print((r.stderr or "")[-1200:]); raise SystemExit(1)
    print("OK", OUT, os.path.getsize(OUT))


if __name__ == "__main__":
    main()
