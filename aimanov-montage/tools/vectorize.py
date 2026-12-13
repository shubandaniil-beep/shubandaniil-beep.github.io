#!/usr/bin/env python3
"""Фото -> многослойный SVG-«гравюрный» портрет для анимации.

Использование:
    python3 tools/vectorize.py assets/photos/aimanov.jpg aimanov
    python3 tools/vectorize.py assets/photos/aimanov.jpg aimanov --levels 4 --crop 0.1,0.05,0.9,0.95

Создаёт два файла:
    assets/vectors/<name>.svg  — обычный SVG (можно открыть или вставить в CapCut)
    assets/vectors/<name>.js   — тот же рисунок для анимации в index.html

Зависимости: pip install pillow potracer numpy
"""
import argparse
import json
import os

import numpy as np
import potrace
from PIL import Image, ImageFilter, ImageOps

TONES = ["#f1e6cf", "#cdbb98", "#8f7a5a", "#4a3b2a", "#1c150e"]  # от светлого к тёмному (сепия)


def curve_to_d(curve):
    s = curve.start_point
    parts = [f"M{s.x:.1f} {s.y:.1f}"]
    for seg in curve.segments:
        e = seg.end_point
        if seg.is_corner:
            parts.append(f"L{seg.c.x:.1f} {seg.c.y:.1f}L{e.x:.1f} {e.y:.1f}")
        else:
            parts.append(
                f"C{seg.c1.x:.1f} {seg.c1.y:.1f} {seg.c2.x:.1f} {seg.c2.y:.1f} {e.x:.1f} {e.y:.1f}"
            )
    parts.append("Z")
    return "".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("name")
    ap.add_argument("--levels", type=int, default=4, help="сколько тонов (2–5)")
    ap.add_argument("--width", type=int, default=700, help="рабочая ширина в px")
    ap.add_argument("--crop", default=None, help="x0,y0,x1,y1 в долях от 0 до 1")
    ap.add_argument("--turd", type=int, default=6, help="убрать пятна меньше N px")
    args = ap.parse_args()

    im = Image.open(args.image).convert("L")
    if args.crop:
        x0, y0, x1, y1 = (float(v) for v in args.crop.split(","))
        W, H = im.size
        im = im.crop((int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H)))
    h = round(im.height * args.width / im.width)
    im = im.resize((args.width, h), Image.LANCZOS)
    im = ImageOps.autocontrast(im, cutoff=1).filter(ImageFilter.GaussianBlur(1.2))
    a = np.asarray(im, dtype=np.float32)

    levels = max(2, min(5, args.levels))
    # пороги по квантилям, чтобы тона распределились по картинке равномерно
    qs = np.linspace(0, 1, levels + 1)[1:-1]
    thresholds = sorted(np.quantile(a, qs), reverse=True)  # от светлого к тёмному
    tones = TONES[-levels:] if levels < len(TONES) else TONES

    layers = []
    outline = []
    for i, t in enumerate(thresholds):
        mask = a < t
        bm = potrace.Bitmap(~mask)  # potracer трассирует «пустые» пиксели, поэтому инвертируем
        plist = bm.trace(turdsize=args.turd, alphamax=1.0, opticurve=True, opttolerance=0.3)
        ds = [curve_to_d(c) for c in plist]
        layers.append({"fill": tones[i + 1], "d": "".join(ds)})
        if i == len(thresholds) - 1:
            # самые тёмные контуры — для анимации «рисования линией»
            outline = sorted(ds, key=len, reverse=True)[:220]

    data = {"w": args.width, "h": h, "bg": tones[0], "layers": layers, "outline": outline}

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "assets", "vectors")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, args.name + ".js"), "w", encoding="utf-8") as f:
        f.write("window.VECTORS=window.VECTORS||{};")
        f.write(f"window.VECTORS[{json.dumps(args.name)}]=")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {args.width} {h}">',
        f'<rect width="100%" height="100%" fill="{tones[0]}"/>',
    ]
    svg += [f'<path fill="{L["fill"]}" fill-rule="evenodd" d="{L["d"]}"/>' for L in layers]
    svg.append("</svg>")
    with open(os.path.join(out_dir, args.name + ".svg"), "w", encoding="utf-8") as f:
        f.write("\n".join(svg))
    size = sum(len(L["d"]) for L in layers) // 1024
    print(f"OK: assets/vectors/{args.name}.svg / .js  ({levels} тона, ~{size} КБ путей)")


if __name__ == "__main__":
    main()
