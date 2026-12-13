#!/usr/bin/env python3
"""Сводит озвучку + звуки монтажа (синтезируются здесь же) в assets/mix.mp3 на всю длину ролика."""
import json, os, subprocess, sys
import numpy as np, librosa, soundfile as sf
from scipy.signal import lfilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR = 44100
rng = np.random.default_rng(1)
t_ = lambda d: np.arange(int(d * SR)) / SR

def env(n, a=.005, r=None):
    e = np.ones(n); k = max(1, int(a * SR)); e[:k] = np.linspace(0, 1, k)
    return e

def lp(x, cut):  # однополюсный фильтр низких частот
    a = np.exp(-2 * np.pi * cut / SR)
    return lfilter([1 - a], [1, -a], x)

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


def chime():
    t = t_(1.2); y = np.zeros(len(t))
    for k, f in enumerate([1568, 2093, 2637, 3136, 4186]):
        d = int(k * .045 * SR); tt = t[:len(t) - d]
        y[d:] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 5) * (.5 if k < 3 else .35)
    return y / np.abs(y).max() * .45

# ---------- синт-луп «дискотека 90-х»: 118 BPM, Am–F–C–G ----------
BPM = 118
def saw(f, t, n=9, tilt=1.0):
    return sum(np.sin(2 * np.pi * k * f * t) / k ** tilt for k in range(1, n + 1))

def disco_loop():
    beat = 60 / BPM; bar = 4 * beat; L = int(4 * bar * SR)
    y_k = np.zeros(L); y_s = np.zeros(L); y_h = np.zeros(L); y_b = np.zeros(L); y_p = np.zeros(L); y_a = np.zeros(L)
    def put(buf, i, x):
        j = min(L, i + len(x)); buf[i:j] += x[:j - i]
    # бочка — каждая доля
    tk = t_(.35); kick = np.sin(2 * np.pi * np.cumsum(45 + 90 * np.exp(-tk * 30)) / SR) * np.exp(-tk * 9)
    # хлопок — 2 и 4 доли
    ts = t_(.22); nz = rng.normal(0, 1, len(ts)); snare = (nz - lp(nz, 900)) * np.exp(-ts * 22) * .55
    # открытый хэт — на «и»
    th = t_(.12); nh = rng.normal(0, 1, len(th)); hat = (nh - lp(nh, 6000)) * np.exp(-th * 30) * .3
    roots = [110.0, 87.31, 130.81, 98.0]
    chords = [[220, 261.63, 329.63], [174.61, 220, 261.63], [261.63, 329.63, 392], [196, 246.94, 293.66]]
    for b in range(4):
        for q in range(4):
            i = int((b * bar + q * beat) * SR)
            put(y_k, i, kick)
            if q % 2: put(y_s, i, snare)
            put(y_h, int(i + beat / 2 * SR), hat)
            # бас на слабую долю: октава вверх, как в евроденсе
            tb = t_(beat / 2 * .9); env_b = np.exp(-tb * 7)
            put(y_b, int(i + beat / 2 * SR), saw(roots[b] * 2, tb, 8, 1.3) * env_b * .5)
            put(y_b, i, saw(roots[b], t_(beat / 2 * .8), 8, 1.3) * np.exp(-t_(beat / 2 * .8) * 9) * .35)
        # пэд на весь такт
        tp = t_(bar); env_p = np.minimum(1, tp / .25) * np.minimum(1, (bar - tp) / .2)
        pad = sum(saw(f * d, tp, 6, 1.6) for f in chords[b] for d in (1, 1.004))
        put(y_p, int(b * bar * SR), pad * env_p * .07)
        # арпеджио 16-ми
        for k in range(16):
            f = chords[b][[0, 1, 2, 1][k % 4]] * 2
            ta = t_(beat / 4 * .9)
            sq = np.sign(np.sin(2 * np.pi * f * ta)) * .5 + np.sin(2 * np.pi * f * ta) * .5
            put(y_a, int((b * bar + k * beat / 4) * SR), sq * np.exp(-ta * 18) * .09)
    y_b = lp(y_b, 700)
    y_a = lp(y_a, 3500)
    y_p = lp(y_p, 2500)
    mix = y_k * .9 + y_s * .6 + y_h * .5 + y_b * .8 + y_p + y_a
    return mix / np.abs(mix).max() * .9

# ---------- свой хип-хоп бит для сцены с Канье: 80 BPM, 808, хлопок, хэты ----------
def hiphop(dur):
    beat = 60 / 80; L = int(dur * SR); y = np.zeros(L)
    def put(i, x, g=1.):
        if i >= L: return
        j = min(L, i + len(x)); y[i:j] += x[:j - i] * g
    t8 = t_(1.6)
    def k808(f0):  # бас-бочка 808 с длинным хвостом и лёгким перегрузом
        f = f0 * (1 + 2.5 * np.exp(-t8 * 40))
        return np.tanh(2.2 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t8 * 1.6)) * .8
    tc = t_(.3); nc = rng.normal(0, 1, len(tc))
    clap = sum(np.roll((nc - lp(nc, 1200)) * np.exp(-tc * 28), int(d * SR)) for d in (0, .012, .024)) * .35
    th = t_(.05); nh = rng.normal(0, 1, len(th)); hat = (nh - lp(nh, 7000)) * np.exp(-th * 90) * .25
    tp = t_(1.2)
    def stab(fs):  # тёмный аккорд, как семпл пианино
        return sum(np.sin(2 * np.pi * f * tp) * (1 + .5 * np.sin(2 * np.pi * 2 * f * tp)) for f in fs) * np.exp(-tp * 2.2) * .08
    prog = [([55.0], [220, 261.63, 329.63]), ([43.65], [174.61, 220, 261.63]), ([49.0], [196, 233.08, 293.66]), ([41.2], [164.81, 207.65, 246.94])]
    for bar in range(int(dur / (4 * beat)) + 1):
        b0 = bar * 4 * beat; root, ch = prog[bar % 4]
        for q, f in ((0, 1), (1.5, 1), (2.75, 1.5)):
            put(int((b0 + q * beat) * SR), k808(root[0] * f))
        put(int((b0 + 2 * beat) * SR), clap)
        for s16 in range(16):
            g = .6 + .4 * (s16 % 2 == 0)
            put(int((b0 + s16 * beat / 4) * SR), hat, g)
            if s16 in (14, 15):  # дробь хэтов в конце такта
                put(int((b0 + (s16 + .5) * beat / 4) * SR), hat, .5)
        put(int(b0 * SR), stab(ch)); put(int((b0 + 2.5 * beat) * SR), stab(ch), .7)
    y = np.tanh(y * 1.3)
    return y / (np.abs(y).max() + 1e-9) * .9

SOUNDS = {k: f() for k, f in dict(chime=chime, hit=hit, whoosh=whoosh, shutter=shutter, glitch=glitch, beep=beep, tick=tick, pop=pop, clap=clap, type=typ, ring=ring).items()}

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
    # музыка: громко на заставке и в финале, тихо под голосом
    loop = disco_loop(); mus = np.tile(loop, N // len(loop) + 1)[:N]
    if os.environ.get('NO_MUSIC'): mus = mus * 0
    v_slow = lp(np.abs(vbus), 1.5)
    speak = np.clip(v_slow / .05, 0, 1)
    mgain = .7 - .47 * speak
    post = data.get('post') or dur
    fade = np.minimum(1, t / .2) * np.clip((post - t) / 1.5, 0, 1)
    mix = vbus + fxbus * .3 * duck + bed * duck * .5 + mus * mgain * fade
    if post < dur:  # сцена с Канье: свой бит
        hp = hiphop(dur - post + .1); a = int(post * SR); n = min(len(hp), N - a)
        tt = np.arange(n) / SR; env_h = np.minimum(1, tt / .05) * np.clip((dur - post - tt) / .8, 0, 1)
        mix[a:a + n] += hp[:n] * env_h * .75
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    mix = mix[:int(dur * SR)]
    wav = os.path.join(ROOT, 'out', 'mix.wav'); sf.write(wav, mix, SR)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-codec:a', 'libmp3lame', '-b:a', '160k', os.path.join(ROOT, 'assets', os.environ.get('MIX', 'mix.mp3'))], check=True)
    print('OK: assets/' + os.environ.get('MIX', 'mix.mp3'), round(dur, 2), 'с')

if __name__ == '__main__':
    main()
