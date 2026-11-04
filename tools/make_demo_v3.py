# -*- coding: utf-8 -*-
"""OH-CoBid-Lite 演示片 v3 —— 高密度联动版（45.8s / 100BPM / 30fps）。

相对 v2：同一屏内多组动画同时进行并相互联动；把项目的硬点铺成 16 块磁贴分波入场；
配色换成"深靛蓝 + 青 + 柠檬"的高级感三色；磁贴自带微动效（呼吸/旋转/脉冲/抖动）。
"""
import math, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# 仓库根 = 本文件所在目录的上一级。**不要写死绝对路径** —— 别人 clone 到别的盘就失效。
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "assets", "ohcobid-demo.mp4")
FPS, W, H = 30, 1920, 1080
DUR = 45.8
N = int(FPS * DUR)
BEAT = 0.6

# 配色：深靛蓝底 + 青 + 柠檬，高级感三色
BG    = (9, 12, 26)
INK   = (238, 242, 255)
DIM   = (146, 158, 190)
CYAN  = (86, 214, 255)
LIME  = (196, 245, 120)
VIOL  = (150, 128, 255)
AMBER = (255, 186, 92)
RED   = (255, 104, 120)
TILE  = (18, 22, 42)


def F(size, bold=False):
    for p in ([r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc"] if bold
              else [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, size)
            except Exception: pass
    return ImageFont.load_default()


F_HUGE, F_H, F_M, F_S, F_XS = F(150, True), F(84, True), F(46), F(28), F(22)


def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def eo(t): t = clamp(t); return 1 - (1 - t) ** 3
def eio(t):
    t = clamp(t)
    return 4*t*t*t if t < .5 else 1 - (-2*t+2)**3/2
def back(t, s=1.6):
    t = clamp(t) - 1
    return 1 + (s + 1) * t**3 + s * t**2
def seg(t0, t1, t):
    if t <= t0: return 0.0
    if t >= t1: return 1.0
    return (t - t0) / (t1 - t0)


def make_bg():
    im = Image.new("RGB", (W, H), BG)
    for i in range(60, 0, -1):
        r = int(1000 * i / 60); a = int(10 * (1 - i/60) + 1)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse([W*0.2-r, H*0.18-r, W*0.2+r, H*0.18+r], fill=(40, 60, 160, a))
        im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")
    for i in range(50, 0, -1):
        r = int(700 * i / 50); a = int(8 * (1 - i/50) + 1)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse([W*0.85-r, H*0.9-r, W*0.85+r, H*0.9+r], fill=(90, 200, 150, a))
        im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(im)
    for x in range(0, W, 80): d.line([(x, 0), (x, H)], fill=(13, 17, 34), width=1)
    for y in range(0, H, 80): d.line([(0, y), (W, y)], fill=(13, 17, 34), width=1)
    return im


BGD = None


def T(im, xy, s, f, fill, a=1.0, anchor="la"):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(xy, s, font=f, fill=fill + (int(255*clamp(a)),), anchor=anchor)
    im.alpha_composite(layer)


def dot(im, cx, cy, r, col, a=1.0):
    if a <= 0.01 or r <= 0: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for k in range(4, 0, -1):
        rr = r * (1 + k * 0.8)
        d.ellipse([cx-rr, cy-rr, cx+rr, cy+rr], fill=col + (int(9*a),))
    d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=col + (int(240*a),))
    im.alpha_composite(layer)


def line(im, p1, p2, col, a=1.0, w=3):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).line([p1, p2], fill=col + (int(210*a),), width=w)
    im.alpha_composite(layer)


def arc(im, cx, cy, r, a0, a1, col, a=1.0, w=3):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).arc([cx-r, cy-r, cx+r, cy+r], a0, a1, fill=col + (int(200*a),), width=w)
    im.alpha_composite(layer)


def tile(im, x, y, w, h, col, a=1.0, glow=False):
    if a <= 0.01: return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x, y, x+w, y+h], radius=16, fill=TILE + (int(228*a),),
                        outline=col + (int(170*a),), width=2)
    d.rounded_rectangle([x+2, y+2, x+w-2, y+12], radius=10, fill=(255, 255, 255, int(8*a)))
    im.alpha_composite(layer)


# 16 个硬点（都来自仓库里的真实机制/工程做法）
HARDS = [
    ("状态机", "确定性状态机"), ("租约", "租约与超时回收"), ("资源锁", "资源独占与排队"),
    ("崩溃恢复", "安全边界续跑"), ("fail-closed", "副作用不明即拒绝"), ("能力契约", "角色范围受限"),
    ("证据门控", "无证据不生效"), ("盲批判定", "不看别人推理"), ("异构家族", "强制不同模型"),
    ("权限分离", "Plan Lock ≠ Review Gate"), ("双层审计", "契约门 + 闭包审计"), ("计量纪律", "unknown 就是 unknown"),
    ("指纹锁", "可恢复 run 唯一"), ("协议抽象", "换传输不改一行"), ("离线契约", "无绑定 API 也能验"), ("单一终态", "终态只提交一次"),
]


def scene(t):
    im = BGD.copy().convert("RGBA")
    # 背景漂浮光斑（3 个不同相位，跟拍）
    for i, (bx, by, col) in enumerate([(0.15, 0.3, VIOL), (0.8, 0.25, CYAN), (0.5, 0.85, LIME)]):
        phase = t * 0.5 + i * 1.7
        cx = int(W * (bx + 0.05 * math.sin(phase)))
        cy = int(H * (by + 0.05 * math.cos(phase * 1.3)))
        dot(im, cx, cy, 8 + 3 * math.sin(t * 4 + i), col, 0.5)

    # ---------- 0–6 开场 ----------
    if t < 6.4:
        a = eo(seg(0.2, 1.2, t))
        T(im, (W//2, int(H*0.40)), "OH-CoBid-Lite", F_HUGE, INK, a, anchor="mm")
        T(im, (W//2, int(H*0.53)), "让每一次反对，都带上证据", F_M, CYAN, eo(seg(1.0, 2.0, t)), anchor="mm")
        T(im, (W//2, int(H*0.62)), "16 项工程硬点 · 3 个机制创新 · 24 项闭包审计", F_S, DIM,
          eo(seg(2.2, 3.2, t)), anchor="mm")

    # ---------- 6–16 痛点 → 答案 ----------
    if 6.2 <= t < 16.6:
        cx, cy = W//2, int(H*0.42)
        conv = eio(seg(6.4, 10.0, t))
        pts = [(cx + math.cos(a)*300, cy + math.sin(a)*300) for a in (-math.pi/2, math.pi/6, 5*math.pi/6)]
        if t < 10.0:
            for i, p in enumerate(pts):
                x = p[0] + (cx-p[0])*conv; y = p[1] + (cy-p[1])*conv
                dot(im, x, y, 20, CYAN, eo(seg(6.2+i*0.1, 6.8+i*0.1, t)))
        bo = seg(10.0, 11.2, t)
        if 0 < bo < 1:
            arc(im, cx, cy, int(60+520*eo(bo)), 0, 360, AMBER, (1-bo)*0.8, 5)
        if t >= 10.0: dot(im, cx, cy, 26, AMBER, 1.0)
        T(im, (W//2, int(H*0.76)), "三个 AI 一起讨论，最后都说一样的话", F_M, INK, eo(seg(8.0, 9.0, t)), anchor="mm")
        # 异议撞击 + 门
        gp = eo(seg(11.6, 12.4, t))
        gx = int(W*0.72)
        tile(im, gx, int(H*0.30), 200, 300, RED if t > 14.2 else AMBER, gp, True)
        fp = eio(seg(12.4, 14.2, t))
        if 0 < fp < 1:
            dot(im, int(W*0.14 + (gx - W*0.14)*fp), int(H*0.46), 14, AMBER, 1.0)
        T(im, (W//2, int(H*0.86)), "没有证据，就拦住", F_H, RED, eo(seg(14.4, 15.4, t)), anchor="mm")

    # ---------- 16–34 硬点矩阵（16 块分四波，联动弧线）----------
    if 16.4 <= t < 34.6:
        T(im, (W//2, int(H*0.10)), "16 项工程硬点，铺在一屏里", F_M, INK, eo(seg(16.4, 17.2, t)), anchor="mm")
        cols, rows = 4, 4
        tw, th, gx, gy = 400, 150, 30, 26
        total_w = cols*tw + (cols-1)*gx
        x0 = (W - total_w)//2
        y0 = int(H*0.18)
        pos = {}
        for i, (k, note) in enumerate(HARDS):
            r, c = divmod(i, cols)
            wave = (r + c)                 # 对角线波次 0..6
            t0 = 17.0 + wave * 0.30
            p = back(seg(t0, t0 + 0.5, t))
            if p <= 0: continue
            x = x0 + c * (tw + gx)
            y = y0 + r * (th + gy)
            pos[i] = (x, y)
            col = [CYAN, VIOL, LIME, AMBER][i % 4]
            sc = 0.9 + 0.1 * p
            w2, h2 = int(tw*sc), int(th*sc)
            xx = x + (tw-w2)//2; yy = y + (th-h2)//2
            tile(im, xx, yy, w2, h2, col, clamp(p))
            T(im, (x + tw//2, y + 56), k, F_S, col, clamp(p), anchor="mm")
            T(im, (x + tw//2, y + 104), note, F_XS, DIM, clamp(p), anchor="mm")
            # 每块自带微动效
            ph = (t * 2.2 + i * 0.7) % (2*math.pi)
            if i % 4 == 0:
                dot(im, x + tw//2 + int(120*math.cos(ph)), y + 30 + int(8*math.sin(ph*2)), 5, col, p)
            elif i % 4 == 1:
                arc(im, x + tw//2, y + th//2, 40, int(ph*57) % 360, (int(ph*57) % 360) + 90, col, 0.5*p, 2)
            elif i % 4 == 2:
                line(im, (x+tw//2-14, y+th//2), (x+tw//2+14, y+th//2), col, 0.5*p*abs(math.sin(ph)), 2)
            else:
                arc(im, x + tw//2, y + th//2, 38, 0, 360, col, 0.35*p, 2)
        # 联动弧线：相邻磁贴之间闪一下
        for i, (x, y) in pos.items():
            j = i + 1
            if j in pos and (i % cols) != cols - 1:
                x2, y2 = pos[j]
                blink = abs(math.sin(t * 3.0 + i))
                line(im, (x + tw, y + th//2), (x2, y2 + th//2), LIME, 0.25 * blink, 2)
            k = i + cols
            if k in pos:
                x2, y2 = pos[k]
                blink = abs(math.cos(t * 2.6 + i))
                line(im, (x + tw//2, y + th), (x2 + tw//2, y2), CYAN, 0.22 * blink, 2)

    # ---------- 34–41 数字条 ----------
    if 34.6 <= t < 41.4:
        items = [("24/24", "闭包审计全过", 34.8), ("709", "测试通过", 35.4),
                 ("808", "跨节点字节", 36.0), ("1/4.3", "token 更省", 36.6)]
        for i, (num, lab, t0) in enumerate(items):
            p = back(seg(t0, t0 + 0.5, t))
            if p <= 0: continue
            cx = int(W * (0.2 + 0.2 * i))
            f = F(int(96 * (0.86 + 0.14 * p)), True)
            T(im, (cx, int(H*0.45)), num, f, [CYAN, LIME, VIOL, AMBER][i], clamp(p), anchor="mm")
            T(im, (cx, int(H*0.58)), lab, F_XS, DIM, clamp(p), anchor="mm")
        T(im, (W//2, int(H*0.72)), "全部来自真实运行，不是估算", F_S, DIM, eo(seg(37.4, 38.4, t)), anchor="mm")

    # ---------- 41–45.8 收尾 ----------
    if t >= 41.4:
        a = eo(seg(41.4, 42.2, t))
        T(im, (W//2, int(H*0.38)), "OH-CoBid-Lite", F_H, INK, a, anchor="mm")
        T(im, (W//2, int(H*0.50)), "把「谁有权决定可以执行」工程化", F_M, CYAN, eo(seg(42.0, 43.0, t)), anchor="mm")
        T(im, (W//2, int(H*0.62)), "16 项硬点 · 证据门控 · 权限分离 · 24 项闭包审计", F_S, DIM,
          eo(seg(42.8, 43.8, t)), anchor="mm")

    # 每拍极轻的整体呼吸（比 v2 更轻）
    ph = (t % BEAT) / BEAT
    gl = Image.new("RGBA", (W, H), (150, 200, 255, int(6 * math.exp(-ph * 10))))
    im = Image.alpha_composite(im, gl)

    if t < 0.4:
        im = Image.blend(Image.new("RGBA", (W, H), BG + (255,)), im, t/0.4)
    if t > DUR - 0.8:
        im = Image.blend(im, Image.new("RGBA", (W, H), BG + (255,)), (t-(DUR-0.8))/0.8)
    return im.convert("RGB")


def main():
    global BGD
    BGD = make_bg()
    tmp = os.path.join(ROOT, "docs", "assets", "_v3")
    os.makedirs(tmp, exist_ok=True)
    for i in range(N):
        scene(i / FPS).save(os.path.join(tmp, f"f{i:05d}.jpg"), quality=90)
        if i % 400 == 0:
            print("frame", i, "/", N, flush=True)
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
