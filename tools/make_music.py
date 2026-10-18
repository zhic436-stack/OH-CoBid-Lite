# -*- coding: utf-8 -*-
"""OH-CoBid-Lite 演示配乐（纯代码合成，无外部音源）。

目标：好听 + 有结构 + 可被动画对齐。
- 96 BPM，4/4，共 20 小节 = 50.0 秒（+1.5s 尾音混响）
- 和声：Am | F | C | G 循环，末段 F | G | Am 收束
- 段落：A(0-4 引入) B(4-12 推进) C(12-16 高潮) D(16-20 收束)
- 音色：暖 pad + 拨弦琶音（带混响）+ 低音 + 轻鼓 + 主旋律
- 导出 music_grid.json：小节/拍时间点与段落边界，供 make_demo_animation 对齐
"""
import json, os, wave
import numpy as np

SR = 44100
BPM = 96.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT
BARS = 20
DUR = BARS * BAR + 1.5
N = int(SR * DUR)

OUT_DIR = r"D:\OH-CoBid-Lite\docs\assets\_audio"
OUT_WAV = os.path.join(OUT_DIR, "music.wav")
OUT_GRID = os.path.join(OUT_DIR, "music_grid.json")
os.makedirs(OUT_DIR, exist_ok=True)

rng = np.random.RandomState(2026)
mix = np.zeros(N)


def note(f):
    return 440.0 * 2 ** ((f - 69) / 12.0)


def env(n, a, d, s, r, sus=0.7):
    e = np.zeros(n)
    na, nd, nr = int(a*SR), int(d*SR), int(r*SR)
    na = max(1, min(na, n))
    e[:na] = np.linspace(0, 1, na)
    i = na
    if i < n:
        seg = min(nd, n - i)
        e[i:i+seg] = np.linspace(1, sus, seg)
        i += seg
    if i < n:
        seg = min(nr, n - i)
        e[i:i+seg] = np.linspace(e[i-1] if i > 0 else sus, 0, seg)
        e[i+seg:] = 0
    return e


def pad_note(freq, dur, gain=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    # 三个轻微失谐的正弦叠成暖垫
    sig = np.zeros(n)
    for det, w in ((1.0, 1.0), (1.0025, 0.6), (0.9975, 0.6)):
        sig += np.sin(2*np.pi*freq*det*t) * w
    sig += np.sin(2*np.pi*freq*2*t) * 0.25
    return sig * env(n, 0.55, 0.5, 0.65, 1.4, 0.75) * gain / 2.4


def pluck_note(freq, dur=0.9, gain=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = (np.sin(2*np.pi*freq*t) * 1.0
           + np.sin(2*np.pi*freq*2*t) * 0.32 * np.exp(-t*7)
           + np.sin(2*np.pi*freq*3*t) * 0.14 * np.exp(-t*11)
           + np.sin(2*np.pi*freq*4.01*t) * 0.06 * np.exp(-t*16))
    return sig * np.exp(-t*2.6) * env(n, 0.004, 0.06, 0.25, 0.5, 0.3) * gain


def bass_note(freq, dur, gain=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.sin(2*np.pi*freq*t) + 0.18*np.sin(2*np.pi*freq*2*t)
    return sig * env(n, 0.01, 0.12, 0.55, 0.35, 0.6) * gain


def kick(gain=1.0):
    n = int(0.30*SR); t = np.arange(n)/SR
    f = 46 + 90*np.exp(-t*30)
    return np.sin(2*np.pi*np.cumsum(f)/SR) * np.exp(-t*11) * gain


def hat(gain=1.0):
    n = int(0.05*SR); t = np.arange(n)/SR
    return rng.randn(n) * np.exp(-t*70) * 0.5 * gain


def riser(dur, gain=1.0):
    n = int(dur*SR); t = np.arange(n)/SR
    noise = rng.randn(n)
    # 简单一阶高通 + 渐强
    hp = np.diff(np.concatenate([[0.0], noise]))
    return hp * (t/dur)**1.6 * gain * 0.35


def add(sig, t0, p1=0.0, p2=0.0, gain=1.0):
    global mix
    i0 = int(t0 * SR)
    if i0 >= N or i0 < 0:
        return
    n = min(len(sig), N - i0)
    mix[i0:i0+n] += sig[:n] * gain * (1.0 - abs(p1)*0.35)
    # 双声道轻微展宽：第二声道延迟 8ms 的拷贝
    d = int(0.008 * SR)
    if i0 + d + n <= N:
        mix[i0+d:i0+d+n] += sig[:n] * gain * 0.22 * (1.0 - abs(p2)*0.35)


# ---- 和声进行（20 小节）----
# Am F C G 循环 4 轮 = 16 小节，最后 F G Am + 1 小节延长
CHORDS = {
    "Am": (57, [57, 60, 64, 69]),
    "F":  (53, [53, 57, 60, 65]),
    "C":  (48, [48, 52, 55, 60]),
    "G":  (55, [55, 59, 62, 67]),
}
PROG = ["Am", "F", "C", "G"] * 4 + ["F", "G", "Am", "Am"]
SECTIONS = [
    {"name": "intro",  "bars": [0, 4]},
    {"name": "build",  "bars": [4, 12]},
    {"name": "peak",   "bars": [12, 16]},
    {"name": "outro",  "bars": [16, 20]},
]


def section_of(bar):
    for s in SECTIONS:
        if s["bars"][0] <= bar < s["bars"][1]:
            return s["name"]
    return "outro"


# ---- 主旋律动机（8 分音符，A 小调）----
MOTIF = [69, 72, 76, 72, 74, 72, 69, 67]   # A4 C5 E5 C5 D5 C5 A4 G4
MOTIF2 = [72, 74, 76, 79, 76, 74, 72, 74]

for bar in range(BARS):
    t_bar = bar * BAR
    name = PROG[bar]
    root, tones = CHORDS[name]
    sec = section_of(bar)

    # pad：每小节一个和弦（引入段轻，高潮段厚）
    pad_gain = {"intro": 0.55, "build": 0.72, "peak": 0.95, "outro": 0.6}[sec]
    for i, f in enumerate(tones[1:]):
        add(pad_note(note(f), BAR * 0.98, pad_gain * 0.5), t_bar)

    # bass：1、3 拍
    add(bass_note(note(root - 12), BEAT * 0.9, 0.55), t_bar)
    add(bass_note(note(root - 12), BEAT * 0.9, 0.42), t_bar + 2*BEAT)

    # 琶音：8 分音符，引入段只在上半拍
    arp = tones[1:] + [tones[2] + 12]
    steps = 8 if sec != "intro" else 4
    for k in range(steps):
        f = arp[k % len(arp)] + (12 if (k % 4 == 3 and sec in ("peak",)) else 0)
        g = {"intro": 0.22, "build": 0.3, "peak": 0.38, "outro": 0.24}[sec]
        add(pluck_note(note(f), 1.1, g), t_bar + k * BEAT * 0.5)

    # 鼓：build 后半段进，peak 加满
    drum_on = bar >= 8
    if drum_on:
        add(kick(0.55), t_bar)
        add(kick(0.5), t_bar + 2*BEAT)
        if sec == "peak":
            add(kick(0.35), t_bar + 3*BEAT)
        for k in range(4):
            add(hat(0.28 if sec == "peak" else 0.2), t_bar + k*BEAT + BEAT*0.5)
    # 进入高潮前一小节加 riser
    if bar in (11, 15):
        add(riser(BAR * 0.95, 0.6), t_bar)

    # 主旋律：build 后半 + peak + outro 首句
    if bar >= 8:
        motif = MOTIF if (bar // 2) % 2 == 0 else MOTIF2
        for k, f in enumerate(motif):
            if sec == "peak" or (sec == "build" and k % 2 == 0) or (sec == "outro" and k < 4):
                add(pluck_note(note(f + 12), 1.3, 0.30), t_bar + k * BEAT * 0.5)

# ---- 混响（与生成脉冲卷积，指数衰减噪声）----
ir_len = int(1.5 * SR)
ir_t = np.arange(ir_len) / SR
ir = rng.randn(ir_len) * np.exp(-ir_t * 3.2)
ir[:int(0.012*SR)] = 0.0
ir /= np.sqrt(np.sum(ir**2)) + 1e-9
wet = np.convolve(mix, ir, mode="full")[:N] * 0.28
mix = mix * 0.92 + wet

# ---- 母带：轻微饱和 + 淡入淡出 ----
mix = np.tanh(mix * 1.1) * 0.86
fi = int(0.6 * SR)
mix[:fi] *= np.linspace(0, 1, fi)
mix[-int(1.2*SR):] *= np.linspace(1, 0, int(1.2*SR))
mix = np.clip(mix, -1, 1)
stereo = np.stack([mix, np.roll(mix, int(0.004*SR))], axis=1)
data = (stereo * 32767).astype(np.int16)
with wave.open(OUT_WAV, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(data.tobytes())

grid = {
    "bpm": BPM, "beat_sec": BEAT, "bar_sec": BAR, "bars": BARS,
    "duration": BARS * BAR,
    "sections": SECTIONS,
    "progression": PROG,
    "bar_times": [round(b * BAR, 3) for b in range(BARS + 1)],
    "beat_times": [round(b * BEAT, 3) for b in range(BARS * 4 + 1)],
}
with open(OUT_GRID, "w", encoding="utf-8") as f:
    json.dump(grid, f, ensure_ascii=False, indent=2)

print("OK", OUT_WAV, os.path.getsize(OUT_WAV), "bytes")
print("GRID", OUT_GRID, "bars=", BARS, "bar_sec=", round(BAR, 3), "total=", round(BARS*BAR, 2), "s")
