# -*- coding: utf-8 -*-
"""按演示片 7 个镜头的切换点写配乐（纯代码，无外部音源）。

画面切换点（make_demo_animation.py 的真实时间轴）：
  0.0  封面      6.5  三节点      17.5 24/24     25.0 709+808
  33.5 成本柱    40.5 归因对撞    47.5 设备      52.5 收尾      56.0 结束
做法：每段用不同和声与织体，切点前 1 拍 riser、切点当拍加 impact，使段落变化与画面同步。
"""
import os, wave
import numpy as np

SR = 44100
DUR = 56.0
N = int(SR * DUR)
rng = np.random.RandomState(7)
OUT = r"D:\OH-CoBid-Lite\docs\assets\_audio\music_fit.wav"
os.makedirs(os.path.dirname(OUT), exist_ok=True)

# (起始, 结束, 和声根音MIDI, 和弦音, 织体强度, 是否进鼓)
SEC = [
    (0.0,  6.5,  57, [57, 60, 64, 69], 0.55, False),   # 封面   Am
    (6.5,  17.5, 53, [53, 57, 60, 65], 0.72, False),   # 三节点 F
    (17.5, 25.0, 48, [48, 52, 55, 60], 0.85, True),    # 24/24  C
    (25.0, 33.5, 55, [55, 59, 62, 67], 0.88, True),    # 709/808 G
    (33.5, 40.5, 57, [57, 60, 64, 69], 1.00, True),    # 成本   Am（高潮）
    (40.5, 47.5, 53, [53, 57, 60, 65], 0.95, True),    # 归因   F
    (47.5, 52.5, 48, [48, 52, 55, 60], 0.70, False),   # 设备   C（收）
    (52.5, 56.0, 45, [45, 48, 52, 57], 0.60, False),   # 收尾   Am
]
CUTS = [6.5, 17.5, 25.0, 33.5, 40.5, 47.5, 52.5]
BPM = 96.0
BEAT = 60.0 / BPM

mix = np.zeros(N)


def hz(m): return 440.0 * 2 ** ((m - 69) / 12.0)


def env(n, a, d, s, r, sus=0.7):
    e = np.zeros(n)
    na = max(1, min(int(a*SR), n))
    e[:na] = np.linspace(0, 1, na)
    i = na
    if i < n:
        seg = min(int(d*SR), n - i)
        e[i:i+seg] = np.linspace(1, sus, seg); i += seg
    if i < n:
        seg = min(int(r*SR), n - i)
        e[i:i+seg] = np.linspace(e[i-1] if i else sus, 0, seg)
        e[i+seg:] = 0
    return e


def pad(freq, dur, gain):
    n = int(dur * SR); t = np.arange(n) / SR
    sig = np.zeros(n)
    for det, w in ((1.0, 1.0), (1.003, 0.55), (0.997, 0.55)):
        sig += np.sin(2*np.pi*freq*det*t) * w
    sig += np.sin(2*np.pi*freq*2*t) * 0.22
    return sig * env(n, 0.5, 0.4, 0.62, 1.1, 0.72) * gain / 2.3


def pluck(freq, dur=1.0, gain=1.0):
    n = int(dur * SR); t = np.arange(n) / SR
    sig = (np.sin(2*np.pi*freq*t)
           + np.sin(2*np.pi*freq*2*t) * 0.30 * np.exp(-t*7)
           + np.sin(2*np.pi*freq*3*t) * 0.13 * np.exp(-t*11))
    return sig * np.exp(-t*2.4) * env(n, 0.004, 0.05, 0.2, 0.45, 0.28) * gain


def bass(freq, dur, gain):
    n = int(dur * SR); t = np.arange(n) / SR
    return (np.sin(2*np.pi*freq*t) + 0.15*np.sin(2*np.pi*freq*2*t)) * env(n, 0.008, 0.1, 0.5, 0.3, 0.6) * gain


def kick(gain=1.0):
    n = int(0.32*SR); t = np.arange(n)/SR
    f = 45 + 95*np.exp(-t*28)
    return np.sin(2*np.pi*np.cumsum(f)/SR) * np.exp(-t*10) * gain


def hat(gain=1.0):
    n = int(0.05*SR); t = np.arange(n)/SR
    return rng.randn(n) * np.exp(-t*75) * 0.45 * gain


def riser(dur, gain=1.0):
    n = int(dur*SR); t = np.arange(n)/SR
    hp = np.diff(np.concatenate([[0.0], rng.randn(n)]))
    return hp * (t/dur)**1.7 * gain * 0.4


def impact(gain=1.0):
    n = int(1.2*SR); t = np.arange(n)/SR
    f = 38 + 70*np.exp(-t*14)
    body = np.sin(2*np.pi*np.cumsum(f)/SR) * np.exp(-t*3.2)
    noise = rng.randn(n) * np.exp(-t*9) * 0.28
    return (body + noise) * gain


def add(sig, t0, gain=1.0):
    i0 = int(t0 * SR)
    if i0 >= N or i0 < 0:
        return
    n = min(len(sig), N - i0)
    mix[i0:i0+n] += sig[:n] * gain
    d = int(0.009 * SR)
    if i0 + d + n <= N:
        mix[i0+d:i0+d+n] += sig[:n] * gain * 0.24


# ---- 逐段铺 ----
for si, (t0, t1, root, tones, inten, drums) in enumerate(SEC):
    seg_len = t1 - t0
    # 小节的近似：段内按整小节切，末段补齐
    pos = t0
    bar_i = 0
    while pos < t1 - 1e-6:
        blen = min(4 * BEAT, t1 - pos)
        # pad
        for f in tones[1:]:
            add(pad(hz(f), blen * 0.98, 0.5 * inten), pos)
        # bass
        add(bass(hz(root - 12), min(BEAT*0.95, blen), 0.5 * inten), pos)
        if blen > 2 * BEAT:
            add(bass(hz(root - 12), BEAT*0.9, 0.4 * inten), pos + 2*BEAT)
        # 琶音
        arp = tones[1:] + [tones[2] + 12]
        steps = int(blen / (BEAT*0.5))
        for k in range(steps):
            g = 0.30 * inten
            add(pluck(hz(arp[k % len(arp)]), 1.0, g), pos + k*BEAT*0.5)
        # 鼓
        if drums:
            add(kick(0.55*inten), pos)
            if blen > 2*BEAT:
                add(kick(0.48*inten), pos + 2*BEAT)
            for k in range(int(blen/BEAT)):
                add(hat(0.2*inten), pos + k*BEAT + BEAT*0.5)
        # 主旋律（后半段更密）
        if si >= 2:
            motif = [69, 72, 76, 72, 74, 72, 69, 67] if bar_i % 2 == 0 else [72, 74, 76, 79, 76, 74, 72, 74]
            for k, m in enumerate(motif):
                tt = pos + k*BEAT*0.5
                if tt < t1 and (si >= 4 or k % 2 == 0):
                    add(pluck(hz(m + 12), 1.2, 0.26*inten), tt)
        pos += blen
        bar_i += 1

# ---- 切点：riser + impact ----
for c in CUTS:
    add(riser(1.25, 0.5), c - 1.25)
    add(impact(0.55), c)

# ---- 混响 ----
ir_n = int(1.5*SR)
ir_t = np.arange(ir_n)/SR
ir = rng.randn(ir_n) * np.exp(-ir_t*3.4)
ir[:int(0.012*SR)] = 0.0
ir /= (np.sqrt(np.sum(ir**2)) + 1e-9)
mix = mix*0.9 + np.convolve(mix, ir, mode="full")[:N]*0.30

mix = np.tanh(mix*1.05) * 0.88
fade_in = int(0.5*SR)
fade_out = int(1.4*SR)
mix[:fade_in] *= np.linspace(0, 1, fade_in)
mix[-fade_out:] *= np.linspace(1, 0, fade_out)
mix = np.clip(mix, -1, 1)
st = np.stack([mix, np.roll(mix, int(0.004*SR))], axis=1)
with wave.open(OUT, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((st*32767).astype(np.int16).tobytes())
print("OK", OUT, os.path.getsize(OUT), "bytes", DUR, "s", len(CUTS), "cuts")
