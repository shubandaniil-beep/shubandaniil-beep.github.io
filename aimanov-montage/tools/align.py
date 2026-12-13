#!/usr/bin/env python3
"""Привязка текста интервью к озвучке: находит начало и конец каждого предложения по паузам.

    python3 tools/align.py assets/interview.mp3

Результат: assets/timing.js (window.TIMING = {...}) — по нему строятся склейки и субтитры.
Распознавание речи не нужно: используются паузы в звуке и длина каждого предложения в символах.
"""
import json
import re
import sys
import os

import numpy as np
import librosa

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "script.txt")


def load_script():
    lines = []
    for raw in open(SCRIPT, encoding="utf-8"):
        raw = raw.strip()
        if not raw:
            continue
        who, text = raw.split(":", 1)
        text = re.sub(r"\[[^\]]*\]\s*", "", text).strip()  # убрать теги эмоций
        sents = [s.strip() for s in re.split(r"(?<=[.!?…»])\s+(?=[«А-ЯЁA-Z])", text) if s.strip()]
        lines.append({"speaker": "host" if who.strip().lower().startswith("вед") else "guest", "sentences": sents})
    return lines


def pauses(y, sr, hop=160):
    rms = librosa.feature.rms(y=y, frame_length=640, hop_length=hop)[0]
    db = 20 * np.log10(rms + 1e-9)
    speech_db = np.percentile(db, 90)
    thr = speech_db - 28
    quiet = db < thr
    out, i, n = [], 0, len(quiet)
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            a, b = i * hop / sr, j * hop / sr
            if b - a >= 0.12:
                out.append((a, b))
            i = j
        else:
            i += 1
    return out


def diarize(y, sr, hop=320):
    """Два голоса → кластеры по тембру (MFCC). Возвращает [(начало, конец, кластер)]."""
    from sklearn.cluster import KMeans
    from scipy.ndimage import median_filter, uniform_filter1d
    M = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=20, hop_length=hop, n_fft=1024)
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=hop)[0]
    db = 20 * np.log10(rms + 1e-9)
    sp = db > np.percentile(db, 90) - 25
    X = M[1:].T
    X = (X - X[sp].mean(0)) / X[sp].std(0)
    X = uniform_filter1d(X, 25, axis=0)
    lab = np.full(len(sp), -1)
    lab[sp] = KMeans(2, n_init=10, random_state=0).fit(X[sp]).labels_
    cur = lab[sp][0]
    for i in range(len(lab)):
        if lab[i] < 0:
            lab[i] = cur
        else:
            cur = lab[i]
    lab = median_filter(lab, size=75)
    t = np.arange(len(lab)) * hop / sr
    ch = [0] + [i for i in range(1, len(lab)) if lab[i] != lab[i - 1]]
    return [(t[c], t[ch[k + 1]] if k + 1 < len(ch) else t[-1], int(lab[c])) for k, c in enumerate(ch)]


def align_sentences(sents, inner, s0, s1):
    """Внутри одной реплики: границы предложений ставим на паузы (DP по ожидаемому времени)."""
    if len(sents) == 1:
        return [s0], [s1]
    w = np.array([len(x) + 6 for x in sents], float)
    expect = s0 + np.cumsum(w)[:-1] / w.sum() * (s1 - s0)
    S, M = len(expect), len(inner)
    if M < S:  # пауз не хватает — делим пропорционально
        b = list(expect)
        return [s0] + b, b + [s1]
    mids = np.array([(a + b) / 2 for a, b in inner])
    lens = np.array([b - a for a, b in inner])
    INF = 1e18
    cost = np.full((S + 1, M + 1), INF)
    back = np.zeros((S + 1, M + 1), int)
    cost[0, :] = 0
    for i in range(1, S + 1):
        best, arg = INF, -1
        for j in range(1, M + 1):
            if cost[i - 1, j - 1] < best:
                best, arg = cost[i - 1, j - 1], j - 1
            c = ((mids[j - 1] - expect[i - 1]) / 1.6) ** 2 - 4 * min(lens[j - 1], 0.7)
            cost[i, j] = best + c
            back[i, j] = arg
    j = int(np.argmin(cost[S, 1:])) + 1
    picks = []
    for i in range(S, 0, -1):
        picks.append(j - 1)
        j = back[i, j]
    bounds = [inner[p] for p in picks[::-1]]
    return [s0] + [b for _, b in bounds], [a for a, _ in bounds] + [s1]


def main():
    audio = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "assets", "interview.mp3")
    y, sr = librosa.load(audio, sr=16000, mono=True)
    dur = len(y) / sr
    P = pauses(y, sr)
    # речь начинается после первой тишины в начале и заканчивается перед последней
    t_start = P[0][1] if P and P[0][0] < 0.05 else 0.0
    t_end = P[-1][0] if P and P[-1][1] > dur - 0.05 else dur
    inner = [(a, b) for a, b in P if a > t_start + 0.05 and b < t_end - 0.05]

    lines = load_script()
    turns = diarize(y, sr)
    if len(turns) != len(lines):
        sys.exit(f"Нашёл {len(turns)} смен говорящего, а реплик в script.txt {len(lines)}. Проверьте текст.")
    mids_all = [((a + b) / 2, b - a, a, b) for a, b in P]

    def snap(t):  # ближайшая пауза к смене говорящего
        best = min(mids_all, key=lambda m: abs(m[0] - t))
        return best if abs(best[0] - t) < 0.8 else (t, 0, t, t)

    line_spans = []
    for k in range(len(lines)):
        s0 = t_start if k == 0 else snap(turns[k][0])[3]
        s1 = t_end if k == len(lines) - 1 else snap(turns[k + 1][0])[2]
        line_spans.append((s0, s1))

    starts, ends, flat = [], [], []
    for (s0, s1), L in zip(line_spans, lines):
        sents = L["sentences"]
        flat += [(lines.index(L), s) for s in sents]
        inner = [(a, b) for a, b in P if a > s0 + 0.05 and b < s1 - 0.05]
        st, en = align_sentences(sents, inner, s0, s1)
        starts += st
        ends += en

    # проверка: средний тон голоса у каждого предложения — ведущий и гость должны различаться
    f0, vflag, _ = librosa.pyin(y, fmin=60, fmax=320, sr=sr, frame_length=1024, hop_length=320)
    tt = np.arange(len(f0)) * 320 / sr

    out_lines = [{"speaker": L["speaker"], "sentences": []} for L in lines]
    for k, (li, s) in enumerate(flat):
        m = (tt >= starts[k]) & (tt <= ends[k]) & vflag
        pitch = float(np.nanmedian(f0[m])) if m.any() else 0.0
        out_lines[li]["sentences"].append({"text": s, "start": round(starts[k], 3), "end": round(ends[k], 3), "f0": round(pitch, 1)})
    for L in out_lines:
        L["start"] = L["sentences"][0]["start"]
        L["end"] = L["sentences"][-1]["end"]

    env = librosa.feature.rms(y=y, frame_length=640, hop_length=320)[0]
    env = np.clip(env / np.percentile(env, 98), 0, 1) ** 0.8  # громкость голоса, 50 значений в секунду
    data = {"audio": os.path.basename(audio), "duration": round(dur, 3), "lines": out_lines,
            "env": [round(float(x), 2) for x in env], "envRate": 50}
    with open(os.path.join(ROOT, "assets", "timing.js"), "w", encoding="utf-8") as f:
        f.write("window.TIMING=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n")

    for li, L in enumerate(out_lines):
        print(f"--- {li + 1:2d} {L['speaker']:5s} {L['start']:7.2f}–{L['end']:7.2f}")
        for s in L["sentences"]:
            print(f"     {s['start']:7.2f}–{s['end']:7.2f}  f0={s['f0']:5.0f}  {s['text'][:60]}")


if __name__ == "__main__":
    main()
