# -*- coding: utf-8 -*-
"""抖音风 DJ/EDM 配乐（原创，风格对齐而非复刻任何现有曲子）。

- 128 BPM，四拍底鼓、反拍 offbeat bass、sidechain 泵感 pad、琶音 pluck、白噪扫频、riser
- 段落切点与加速后画面严格对齐（画面按 1.3 倍速处理，切点 = 原切点 / 1.3）
- 原切点：6.5 / 17.5 / 25.0 / 33.5 / 40.5 / 47.5 / 52.5 / 56.0
"""
import os, wave
import numpy as np

SR = 44100
SPEED = 1.3
ORIG_CUTS = [6.5, 17.5, 25.0, 33.5, 40.5, 47.5, 52.5, 56.0]
CUTS = [round(c / SPEED, 4) for c in ORIG_CUTS]
DUR = CUTS[-1]
N = int(SR * DUR)
BPM = 128.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT
rng = np.random.RandomState(11)

OUT = r"D:\OH-CoBid-Lite\docs\assets\_audio\music_dj.wav"
os.makedirs(os.path.dirname(OUT), exist_ok=True)

mix = np.zeros(N)
side = np.zeros(N)          # sidechain 控制信号（1=不压，0=压下去）


def hz(m): return 440.0 * 2 ** ((m - 69) / 12.0)


def add(sig, t0, gain=1.0, wide=0.22):
    i0 = int(t0 * SR)
    if i0 >= N or i0 < 0: return
    n = min(len(sig), N - i0)
    mix[i0:i0+n] += sig[:n] * gain
    d = int(0.010 * SR)
    if i0 + d + n <= N:
        mix[i0+d:i0+d+n] += sig[:n] * gain * wide


def duck(t0, dur, depth=0.55):
    i0 = int(t0 * SR); n = min(int(dur * SR), N - i0)
    if i0 >= N: return
    t = np.linspace(0, 1, n)
    side[i0:i0+n] = np.minimum(1.0, 1.0 - depth * np.exp(-t * 12))


def kick(gain=1.0):
    n = int(0.36 * SR); t = np.arange(n) / SR
    f = 42 + 120 * np.exp(-t * 26)
    body = np.sin(2*np.pi*np.cumsum(f)/SR) * np.exp(-t*7.5)
    click = rng.randn(n) * np.exp(-t*180) * 0.25
    return (body + click) * gain


def clap(gain=1.0):
    n = int(0.24 * SR); t = np.arange(n) / SR
    return rng.randn(n) * np.exp(-t*22) * 0.6 * gain


def hat(gain=1.0, open_=False):
    n = int((0.16 if open_ else 0.045) * SR); t = np.arange(n) / SR
    return rng.randn(n) * np.exp(-t*(28 if open_ else 95)) * 0.5 * gain


def bass_saw(freq, dur, gain=1.0):
    n = int(dur * SR); t = np.arange(n) / SR
    sig = np.zeros(n)
    for k in range(1, 7):
        sig += np.sin(2*np.pi*freq*k*t) / k
    e = np.minimum(1, t/0.004) * np.exp(-t*3.0)
    return sig * e * gain / 2.2


def pluck(freq, dur=0.6, gain=1.0):
    n = int(dur * SR); t = np.arange(n) / SR
    sig = (np.sin(2*np.pi*freq*t) + 0.34*np.sin(2*np.pi*freq*2*t)*np.exp(-t*9)
           + 0.16*np.sin(2*np.pi*freq*3*t)*np.exp(-t*14))
    return sig * np.exp(-t*5.0) * np.minimum(1, t/0.003) * gain


def stab(chord_freqs, dur, gain=1.0):
    n = int(dur * SR); t = np.arange(n) / SR
    sig = np.zeros(n)
    for f in chord_freqs:
        for det in (1.0, 1.006, 0.994):
            sig += np.sin(2*np.pi*f*det*t)
    e = np.minimum(1, t/0.006) * np.exp(-t*4.2)
    return sig * e * gain / (len(chord_freqs) * 3)


def sweep(dur, gain=1.0):
    n = int(dur * SR); t = np.arange(n) / SR
    noise = rng.randn(n)
    hp = np.diff(np.concatenate([[0.0], noise]))
    return hp * (t/dur) ** 1.4 * gain


def riser(dur, gain=1.0):
    n = int(dur*SR); t = np.arange(n)/SR
    f = 220 * (2 ** (t/dur * 3))
    sweep_tone = np.sin(2*np.pi*np.cumsum(f)/SR)
    noise = np.diff(np.concatenate([[0.0], rng.randn(n)]))
    return (sweep_tone*0.3 + noise*0.7) * (t/dur) ** 1.8 * gain


# 和声：A 小调 DJ（Am - F - C - G），每段循环
CH = {"Am": ([69, 72, 76], 45), "F": ([65, 69, 72], 41), "C": ([64, 67, 72], 36), "G": ([67, 71, 74], 43)}
PROG = ["Am", "F", "C", "G", "Am", "F", "C", "G", "Am", "F", "C", "G", "Am", "F", "C", "G"]

BEATS = int(DUR / BEAT) + 1
for b in range(BEATS):
    t0 = b * BEAT
    if t0 >= DUR - 0.05: break
    bar_i = int(t0 // BAR) % len(PROG)
    name = PROG[bar_i]
    chord, root = CH[name]
    beat_in_bar = (b % 4)
    # 底鼓：四拍
    add(kick(0.95 if beat_in_bar == 0 else 0.85), t0)
    duck(t0, BEAT * 0.85, 0.62)
    # clap：2、4 拍
    if beat_in_bar in (1, 3):
        add(clap(0.5), t0, wide=0.3)
    # 反拍 bass（offbeat）
    add(bass_saw(hz(root - 12), BEAT * 0.55, 0.62), t0 + BEAT * 0.5)
    # hi-hat：16 分
    for k in range(4):
        tk = t0 + k * BEAT / 4
        add(hat(0.20 if k % 2 else 0.13, open_=(k == 2)), tk, wide=0.15)
    # pad stab / chord：每小节头
    if beat_in_bar == 0:
        add(stab([hz(m + 12) for m in chord], BAR * 0.95, 0.55), t0)
    # 琶音：16 分
    for k in range(4):
        f = hz(chord[k % 3] + 24)
        add(pluck(f, 0.5, 0.20), t0 + k * BEAT / 4, wide=0.3)
    # 切点前一小节：riser / sweep
    for c in CUTS[:-1]:
        if abs(t0 - (c - BAR)) < 0.02:
            add(riser(BAR * 0.98, 0.75), t0)
        if abs(t0 - (c - BEAT * 2)) < 0.02:
            add(sweep(BEAT * 2, 0.5), t0)

# sidechain 应用到非鼓成分（近似：整体压，鼓已在峰值）
mix = mix * (0.55 + 0.45 * side)

# 切点 impact（低频冲击）
for c in CUTS[:-1]:
    n = int(0.9 * SR); t = np.arange(n) / SR
    f = 36 + 80 * np.exp(-t*16)
    imp = np.sin(2*np.pi*np.cumsum(f)/SR) * np.exp(-t*3.2)
    add(imp * 0.85, c)

# 轻混响
ir_n = int(1.1 * SR); ir_t = np.arange(ir_n) / SR
ir = rng.randn(ir_n) * np.exp(-ir_t * 4.2)
ir[:int(0.010*SR)] = 0.0
ir /= (np.sqrt(np.sum(ir**2)) + 1e-9)
mix = mix * 0.92 + np.convolve(mix, ir, mode="full")[:N] * 0.22

mix = np.tanh(mix * 1.2) * 0.92
fi = int(0.25 * SR); fo = int(1.0 * SR)
mix[:fi] *= np.linspace(0, 1, fi)
mix[-fo:] *= np.linspace(1, 0, fo)
mix = np.clip(mix, -1, 1)
st = np.stack([mix, np.roll(mix, int(0.003*SR))], axis=1)
with wave.open(OUT, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((st*32767).astype(np.int16).tobytes())
print("OK", OUT, os.path.getsize(OUT), "bytes", round(DUR,2), "s", "BPM", BPM, "cuts", CUTS)
