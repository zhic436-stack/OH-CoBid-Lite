# -*- coding: utf-8 -*-
"""生成 OH-CoBid-Lite 演示短片（<=60s，纯代码合成，无录屏无人声）。

做法：用 Pillow 逐场景画 PNG -> ffmpeg concat（每场景指定秒数）-> MP4。
所有数字取自仓库内已有证据，不编造。
"""
import os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

ROOT = r"D:\OH-CoBid-Lite"
ASSETS = os.path.join(ROOT, "docs", "assets")
OUT = os.path.join(ASSETS, "ohcobid-demo-60s.mp4")
WORK = os.path.join(ROOT, "docs", "assets", "_video_frames")
os.makedirs(WORK, exist_ok=True)

W, H = 1280, 720
BLUE_D = (18, 48, 74)      # 标题
BLUE_M = (0, 119, 204)     # 关键数字
BLUE_L = (51, 78, 104)     # 正文
GREY = (120, 140, 160)
BG = (249, 252, 255)
CARD = (255, 255, 255)
BORDER = (184, 227, 255)

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
]
def font(size, bold=False):
    for p in (FONT_CANDIDATES if not bold else [FONT_CANDIDATES[0], FONT_CANDIDATES[2]]):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()

F_TITLE = font(56, True)
F_H1 = font(40, True)
F_NUM = font(64, True)
F_BODY = font(26)
F_SMALL = font(20)
F_TAG = font(22, True)

def canvas():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 8], fill=BLUE_M)
    return img, d

def center(d, y, text, f, fill):
    w = d.textlength(text, font=f)
    d.text(((W - w) / 2, y), text, font=f, fill=fill)

def card(d, x, y, w, h):
    d.rounded_rectangle([x, y, x + w, y + h], radius=16, fill=CARD, outline=BORDER, width=2)

def footer(d, idx):
    d.text((48, H - 46), "OH-CoBid-Lite", font=F_SMALL, fill=GREY)
    t = f"{idx}/7"
    d.text((W - 48 - d.textlength(t, font=F_SMALL), H - 46), t, font=F_SMALL, fill=GREY)

def scene1():
    img, d = canvas()
    center(d, 190, "OH-CoBid-Lite", F_TITLE, BLUE_D)
    center(d, 275, "可审计的协作与异议处理机制", F_H1, BLUE_L)
    center(d, 350, "不要求达成共识，只要求每条有效反对都被解决", F_BODY, BLUE_L)
    y = 450
    for i, (num, label) in enumerate([("24/24", "闭包审计"), ("709", "测试通过"),
                                      ("808", "跨节点字节"), ("1/8", "token")]):
        x = 120 + i * 265
        card(d, x, y, 235, 140)
        w = d.textlength(num, font=F_NUM)
        d.text((x + (235 - w) / 2, y + 22), num, font=F_NUM, fill=BLUE_M)
        w2 = d.textlength(label, font=F_BODY)
        d.text((x + (235 - w2) / 2, y + 104), label, font=F_BODY, fill=BLUE_L)
    footer(d, 1)
    return img

def scene2():
    img, d = canvas()
    d.text((60, 50), "鸿蒙端：原生应用真的跑起来了", font=F_H1, fill=BLUE_D)
    shot = os.path.join(ASSETS, "device-offline-demo.png")
    if os.path.exists(shot):
        s = Image.open(shot).convert("RGB")
        s.thumbnail((720, 520))
        img.paste(s, (60, 130))
        tx = 60 + s.width + 40
    else:
        tx = 60
    lines = ["原生 ArkTS + ArkUI", "无 WebView", "", "真编 → 装机 → 前台运行",
             "HarmonyOS 7.0.0 设备", "", "离线演示：随包真实快照", "界面自带访问留证"]
    for i, t in enumerate(lines):
        d.text((tx, 150 + i * 46), t, font=F_BODY if i not in (0, 4) else F_TAG,
               fill=BLUE_D if i in (0, 4) else BLUE_L)
    footer(d, 2)
    return img

def scene3():
    img, d = canvas()
    d.text((60, 50), "跨节点：真的发出去了", font=F_H1, fill=BLUE_D)
    center(d, 150, "4 条消息 / 808 字节", F_NUM, BLUE_M)
    center(d, 270, "零丢包 · criteria_passed = true", F_H1, BLUE_L)
    d.text((80, 380), "冻结的桥：bridge-channel-v1.0-verified / cb285c3", font=F_BODY, fill=BLUE_L)
    d.text((80, 430), "传输：DSoftBus（兼容栈）", font=F_BODY, fill=BLUE_L)
    d.text((80, 500), "注：Agent 决策在主机侧，设备只承担传输与交互", font=F_SMALL, fill=GREY)
    footer(d, 3)
    return img

def scene4():
    img, d = canvas()
    d.text((60, 50), "引擎：走完一次完整生命周期", font=F_H1, fill=BLUE_D)
    center(d, 150, "24 / 24", F_NUM, BLUE_M)
    center(d, 270, "只读闭包审计 R1–R11 全过", F_H1, BLUE_L)
    for i, t in enumerate(["全部必需任务 DONE", "canonical PROJECT SUCCESS",
                           "ReviewGate 真实裁决 [1,1,1,1]", "终态只提交一次"]):
        d.text((300, 360 + i * 52), "·  " + t, font=F_BODY, fill=BLUE_L)
    center(d, 600, "canonical pytest 709 passed", F_TAG, BLUE_M)
    footer(d, 4)
    return img

def scene5():
    img, d = canvas()
    d.text((60, 50), "同样的活，1/8 的成本", font=F_H1, fill=BLUE_D)
    card(d, 120, 150, 480, 220)
    d.text((150, 175), "OH-CoBid-Lite", font=F_TAG, fill=BLUE_L)
    d.text((150, 210), "170.0", font=F_NUM, fill=BLUE_M)
    d.text((150, 300), "平均 tokens / 题 · 1 次模型调用", font=F_SMALL, fill=GREY)
    card(d, 680, 150, 480, 220)
    d.text((710, 175), "一轮 Debate", font=F_TAG, fill=BLUE_L)
    d.text((710, 210), "1413.4", font=F_NUM, fill=(150, 90, 90))
    d.text((710, 300), "平均 tokens / 题 · 6 次模型调用", font=F_SMALL, fill=GREY)
    center(d, 430, "1 次对 6 次调用", F_H1, BLUE_L)
    center(d, 520, "900 次运行 · 5 个 seed · 6 种方法 · 真实模型", F_BODY, GREY)
    footer(d, 5)
    return img

def scene6():
    img, d = canvas()
    d.text((60, 50), "机制归因：功劳属于交叉检查", font=F_H1, fill=BLUE_D)
    card(d, 90, 150, 520, 210)
    d.text((120, 175), "全机制", font=F_TAG, fill=BLUE_L)
    d.text((120, 210), "0.0000", font=F_NUM, fill=BLUE_M)
    d.text((120, 295), "未被发现的错误率", font=F_SMALL, fill=GREY)
    card(d, 670, 150, 520, 210)
    d.text((700, 175), "关掉交叉检查 / 单 Agent", font=F_TAG, fill=BLUE_L)
    d.text((700, 210), "0.1333", font=F_NUM, fill=(150, 90, 90))
    d.text((700, 295), "未被发现的错误率", font=F_SMALL, fill=GREY)
    center(d, 420, "成功率两者相同（0.8667）：我们主张的是漏检率与成本", F_BODY, BLUE_L)
    center(d, 490, "这个差异在消融里可定位、可复现", F_BODY, GREY)
    footer(d, 6)
    return img

def scene7():
    img, d = canvas()
    center(d, 220, "OH-CoBid-Lite", F_TITLE, BLUE_D)
    center(d, 310, "atomgit.com/zhichen1024/OH-CoBid-Lite", F_H1, BLUE_M)
    center(d, 390, "证据全在仓库里：每个数字都能点开查", F_BODY, BLUE_L)
    center(d, 460, "24/24 · 709 passed · 808 字节 · 1/8 tokens · 0.0000 vs 0.1333", F_BODY, GREY)
    footer(d, 7)
    return img

SCENES = [(scene1, 8), (scene2, 9), (scene3, 8), (scene4, 9), (scene5, 8), (scene6, 8), (scene7, 6)]

def main():
    paths = []
    for i, (fn, secs) in enumerate(SCENES, 1):
        p = os.path.join(WORK, f"scene{i}.png")
        fn().save(p)
        paths.append((p, secs))
    listfile = os.path.join(WORK, "list.txt")
    with open(listfile, "w", encoding="utf-8") as f:
        for p, secs in paths:
            f.write(f"file '{p.replace(chr(92), '/')}'\n")
            f.write(f"duration {secs}\n")
        f.write(f"file '{paths[-1][0].replace(chr(92), '/')}'\n")
    ff = r"C:\Users\21828\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0-full_build\bin\ffmpeg.exe"
    if not os.path.exists(ff):
        ff = "ffmpeg"
    cmd = [ff, "-y", "-f", "concat", "-safe", "0", "-i", listfile,
           "-vf", "fps=30,format=yuv420p", "-t", "56", "-c:v", "libx264", "-preset", "medium", "-crf", "20", OUT]
    print("RUN:", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("ffmpeg exit:", r.returncode)
    if r.returncode != 0:
        print((r.stderr or "")[-1500:])
        sys.exit(1)
    print("OK:", OUT, os.path.getsize(OUT), "bytes")

if __name__ == "__main__":
    main()
