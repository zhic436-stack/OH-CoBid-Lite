# -*- coding: utf-8 -*-
"""合成一条 56 秒的电子氛围配乐（纯代码，无外部音源）。
120BPM：四拍底鼓 + 反拍 hi-hat + 琶音 pluck + 低频 pad；末尾淡出。
"""
import numpy as np, wave, os, sys
SR = 44100
DUR = 56.0
N = int(SR * DUR)
mix = np.zeros((N, 2), dtype=np.float64)
BPM = 120.0
beat = 60.0 / BPM
def add(sig, t0, gain=1.0, pan=0.0):
    i0 = int(t0 * SR)
    if i0 >= N: return
    n = min(len(sig), N - i0)
    l = np.sqrt(0.5 * (1 - pan)); r = np.sqrt(0.5 * (1 + pan))
    mix[i0:i0+n, 0] += sig[:n] * gain * l
    mix[i0:i0+n, 1] += sig[:n] * gain * r
def env(n, a=0.005, d=0.15, s=0.0, r=0.1):
    e = np.ones(n)
    na, nd, nr = int(a*SR), int(d*SR), int(r*SR)
    na = max(1, min(na, n)); nd = max(1, min(nd, n - na)) if n > na else 0
    e[:na] = np.linspace(0, 1, na)
    if nd: e[na:na+nd] = np.linspace(1, s if s > 0 else 0.25, nd)
    if nd and na + nd < n: e[na+nd:] = np.linspace(e[na+nd-1], 0, n - na - nd)
    return e
def kick(dur=0.28, f0=110, f1=48):
    n = int(dur*SR); t = np.arange(n)/SR
    f = f1 + (f0-f1)*np.exp(-t*32)
    sig = np.sin(2*np.pi*np.cumsum(f)/SR) * np.exp(-t*14)
    return sig
def hat(dur=0.055, decay=90):
    n = int(dur*SR); t = np.arange(n)/SR
    noise = np.random.RandomState(7).randn(n)
    return noise * np.exp(-t*decay) * 0.5
def pluck(freq, dur=0.32, decay=9):
    n = int(dur*SR); t = np.arange(n)/SR
    sig = (np.sin(2*np.pi*freq*t) * 0.7 + np.sin(2*np.pi*freq*2*t) * 0.22 + np.sin(2*np.pi*freq*3*t) * 0.08)
    return sig * np.exp(-t*decay) * env(n, 0.004, 0.05, 0.2, 0.1)
def pad(freq, dur):
    n = int(dur*SR); t = np.arange(n)/SR
    sig = np.sin(2*np.pi*freq*t)*0.35 + np.sin(2*np.pi*freq*1.5*t)*0.12
    return sig * env(n, 0.6, 0.4, 0.6, 1.2)
# 和声：A minor 走 Am - F - C - G
prog = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (261.63, 329.63, 392.0), (196.0, 246.94, 293.66)]
bars = int(DUR / (beat*4))
for b in range(bars):
    t0 = b * beat * 4
    chord = prog[b % 4]
    add(pad(chord[0]/2, beat*4), t0, 0.20, 0.0)
    for k in range(4):
        tb = t0 + k*beat
        add(kick(), tb, 0.62)
        add(hat(), tb + beat*0.5, 0.30, 0.25)
        if k in (1, 3): add(hat(), tb + beat*0.75, 0.18, -0.3)
    for k in range(8):
        tp = t0 + k*beat*0.5
        f = chord[k % 3] * (2 if k % 4 in (1, 2) else 1)
        add(pluck(f), tp, 0.20, 0.15 if k % 2 else -0.15)
# 段落情绪：第 3、5 幕（数字登场）加大力度
for b in range(bars):
    t0 = b*beat*4
    if 17.5 <= t0 < 33.0 or 40.5 <= t0 < 48.5:
        for k in range(4): add(kick(dur=0.18, f0=150, f1=60), t0 + k*beat, 0.20)
# 淡入淡出
fade = int(1.2*SR)
mix[:fade, :] *= np.linspace(0, 1, fade)[:, None]
mix[-fade:, :] *= np.linspace(1, 0, fade)[:, None]
mix = np.tanh(mix * 1.15) * 0.85
out = r"D:\OH-CoBid-Lite\docs\assets\_audio\bed.wav"
os.makedirs(os.path.dirname(out), exist_ok=True)
data = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
with wave.open(out, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(data.tobytes())
print("OK", out, os.path.getsize(out), "bytes", DUR, "s")
