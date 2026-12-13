#!/usr/bin/env python3
"""Сводит озвучку + звуки монтажа (синтезируются здесь же) в assets/mix.mp3 на всю длину ролика."""
import json, os, subprocess, sys
import numpy as np, librosa, soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR = 44100
rng = np.random.default_rng(1)
t_ = lambda d: np.arange(int(d * SR)) / SR

def env(n, a=.005, r=None):
    e = np.ones(n); k = max(1, int(a * SR)); e[:k] = np.linspace(0, 1, k)
    return e

def lp(x, cut):  # однополюсный фильтр низких частот
    a = np.exp(-2 * np.pi * cut / SR); y = np.zeros_like(x); s = 0.
    for i, v in enumerate(x): s = (1 - a) * v + a * s; y[i] = s
    return y

def hit():
    t = t_(.5); f = 38 + 50 * np.exp(-t * 18)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7)
    click = rng.normal(0, 1, len(t)) * np.exp(-t * 120) * .5
    return np.tanh(1.8 * (body + click)) * .9

def whoosh():
    d = .45; t = t_(d); n = rng.normal(0, 1, len(t))
    S = librosa.stft(n, n_fft=1024, hop_length=256)
    fr = librosa.fft_frequencies(sr=SR, n_fft=1024)[:, None]
    tt = np.linspace(0, 1, S.shape[1])[None, :]
    c = 250 * (14 ** tt)
    mask = np.exp(-((np.log(fr + 1) - np.log(c)) ** 2) / .5)
    y = librosa.istft(S * mask, hop_length=256, length=len(t))
    shape = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2
    y = y * shape; return y / (np.abs(y).max() + 1e-9) * .7

def shutter():
    t = t_(.12); n = rng.normal(0, 1, len(t))
    y = (n - lp(n, 2500)) * (np.exp(-t * 90) + .7 * np.exp(-np.clip(t - .05, 0, None) * 90) * (t > .05))
    return y / np.abs(y).max() * .6

def glitch():
    t = t_(.28); y = np.zeros(len(t))
    for k in range(6):
        a, b = int(k / 6 * len(t)), int((k + 1) / 6 * len(t))
        f = rng.uniform(120, 1600); y[a:b] = np.sign(np.sin(2 * np.pi * f * t[a:b]))
    y = np.round(y * 3) / 3 * .35 + rng.normal(0, .15, len(t))
    return y * np.linspace(1, .3, len(t))

def beep():
    t = t_(.16); return np.sin(2 * np.pi * 1000 * t) * env(len(t)) * np.exp(-t * 6) * .5

def tick():
    t = t_(.04); n = rng.normal(0, 1, len(t)); return (n - lp(n, 1500)) * np.exp(-t * 200) * .6

def pop():
    t = t_(.3); f = 300 + 1200 * t / .3
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14) * .4 + rng.normal(0, 1, len(t)) * np.exp(-t * 60) * .3

def clap():
    t = t_(.3); n = rng.normal(0, 1, len(t))
    return np.tanh(2 * ((n - lp(n, 800)) * np.exp(-t * 45) + .8 * np.sin(2 * np.pi * 70 * t) * np.exp(-t * 20))) * .9

def typ():
    t = t_(.025); n = rng.normal(0, 1, len(t)); return (n - lp(n, 3000)) * np.exp(-t * 300) * .35

def ring():
    t = t_(1.0); g = (np.sin(2 * np.pi * 22 * t) > 0)
    return (np.sin(2 * np.pi * 1400 * t) + .6 * np.sin(2 * np.pi * 2100 * t)) * g * np.exp(-t * 1.5) * .25

SOUNDS = {k: f() for k, f in dict(hit=hit, whoosh=whoosh, shutter=shutter, glitch=glitch, beep=beep, tick=tick, pop=pop, clap=clap, type=typ, ring=ring).items()}

def main():
    data = json.load(open(os.path.join(ROOT, 'out', 'sfx.json')))
    dur, leader = data['duration'], data['leader']
    N = int(dur * SR) + SR
    fxbus = np.zeros(N)
    for e in data['sfx']:
        s = SOUNDS.get(e['type']); i = int(e['t'] * SR)
        if s is None or i < 0: continue
        j = min(N, i + len(s)); fxbus[i:j] += s[:j - i] * e['g']
    # треск кинопроектора на фоне
    t = np.arange(N) / SR
    noise = rng.normal(0, 1, N)
    bed = lp(noise, 900) * (.55 + .45 * (np.sin(2 * np.pi * 18 * t) > .6)) * .06 + np.sin(2 * np.pi * 50 * t) * .004
    voice, _ = librosa.load(os.path.join(ROOT, 'assets', 'interview.mp3'), sr=SR, mono=True)
    voice = voice / (np.abs(voice).max() + 1e-9) * .89
    vbus = np.zeros(N); a = int(leader * SR); vbus[a:a + len(voice)] = voice[:N - a]
    # приглушаем эффекты, когда звучит голос
    ve = lp(np.abs(vbus), 8); duck = 1 - .45 * np.clip(ve / .12, 0, 1)
    mix = vbus + fxbus * .32 * duck + bed * duck
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    mix = mix[:int(dur * SR)]
    wav = os.path.join(ROOT, 'out', 'mix.wav'); sf.write(wav, mix, SR)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-codec:a', 'libmp3lame', '-b:a', '160k', os.path.join(ROOT, 'assets', 'mix.mp3')], check=True)
    print('OK: assets/mix.mp3', round(dur, 2), 'с')

if __name__ == '__main__':
    main()
