#!/usr/bin/env python3
"""
Story analyzer for omnibus/CBZ/PDF ingests.
- Computes lightweight per-panel features (brightness, saturation, edge density, red ratio)
- Estimates reading time per panel (for on-screen readability pacing)
- Derives coarse story arcs and key plot points from feature dynamics
- Produces a character shortlist using simple heuristics (story name + keywords)

Outputs: data/story/<Story>/analysis.json
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Dict, Any, List, Tuple
from PIL import Image, ImageStat, ImageFilter


def _panel_features(p: Path) -> Dict[str, float]:
    try:
        im = Image.open(p).convert("RGB").resize((256, 256))
        hsv = im.convert("HSV")
        st = ImageStat.Stat(hsv)
        s_mean = float(st.mean[1]) / 255.0
        v_mean = float(st.mean[2]) / 255.0
        # Edge density
        edges = im.convert("L").filter(ImageFilter.FIND_EDGES)
        est = ImageStat.Stat(edges)
        edge_mean = float(est.mean[0]) / 255.0
        # Red ratio
        r, g, b = im.split()
        rst = ImageStat.Stat(r); gst = ImageStat.Stat(g); bst = ImageStat.Stat(b)
        r_mean = float(rst.mean[0]); g_mean = float(gst.mean[0]); b_mean = float(bst.mean[0])
        red_ratio = max(0.0, (r_mean - (g_mean + b_mean)/2.0) / 255.0)
        return {"sat": s_mean, "bright": v_mean, "edge": edge_mean, "red": red_ratio}
    except Exception:
        return {"sat": 0.4, "bright": 0.5, "edge": 0.2, "red": 0.0}


def _estimate_read_seconds(p: Path) -> float:
    try:
        im = Image.open(p).convert("L").resize((256, 256))
        pix = im.load()
        w, h = im.size
        bright = 0
        total = (w // 2) * (h // 2)
        if pix is None:
            return 2.5
        for y in range(0, h, 2):
            for x in range(0, w, 2):
                pv = pix[x, y]
                if isinstance(pv, tuple):
                    v = float(sum(pv)) / max(1, len(pv))
                else:
                    v = float(pv)
                if v >= 230:
                    bright += 1
        frac = bright / max(1, total)
        dur = 2.2 + 4.0 * min(1.0, frac)
        return float(max(2.0, min(7.0, dur)))
    except Exception:
        return 2.5


def _guess_characters(story: str) -> List[str]:
    s = story.lower()
    chars: List[str] = []
    # Seed for Infinite Crisis/DC; extendable
    dc_core = [
        "superman", "batman", "wonder woman", "flash", "green lantern",
        "martian manhunter", "green arrow", "nightwing", "superboy",
        "power girl", "deathstroke", "darkseid", "lex luthor", "shazam",
    ]
    if "crisis" in s or "dc" in s:
        chars.extend(dc_core)
    if "batman" in s:
        chars.append("batman")
    if "superman" in s:
        chars.append("superman")
    return sorted(list({c for c in chars}))


def analyze_story(ws: Path, story: str, kind: str) -> Dict[str, Any]:
    pdir = ws / "data" / "panels" / story.replace(" ", "_") / kind
    panels = sorted(pdir.glob("panel_*.png"))
    N = len(panels)
    feats = [_panel_features(p) for p in panels]
    read_secs = [_estimate_read_seconds(p) for p in panels]

    # Coarse arcs by quartiles
    arcs = []
    labels = ["Setup", "Rising Action", "Crisis", "Resolution"]
    for i, name in enumerate(labels):
        start = int(i * N / 4)
        end = int((i + 1) * N / 4)
        arcs.append({"label": name, "start": start, "end": end})

    # Plot points: pick top 5 local maxima in edge density (action beats)
    import math
    edges = [f.get("edge", 0.0) for f in feats]
    peaks: List[Tuple[int, float]] = []
    for i in range(1, max(1, N - 1)):
        if i >= len(edges)-1:
            break
        if edges[i] > edges[i-1] and edges[i] > edges[i+1]:
            peaks.append((i, edges[i]))
    peaks = sorted(peaks, key=lambda t: t[1], reverse=True)[:5]
    plot_points = [
        {"panel": idx, "edge": val} for idx, val in sorted(peaks, key=lambda t: t[0])
    ]

    characters = _guess_characters(story)

    analysis = {
        "story": story,
        "kind": kind,
        "total_panels": N,
        "arcs": arcs,
        "plot_points": plot_points,
        "characters": characters,
        "reading_seconds": read_secs,
        "features_sample": feats[:10],
    }
    out_dir = ws / "data" / "story" / story.replace(" ", "_")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "analysis.json").write_text(json.dumps(analysis, indent=2))
    return analysis


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short", "medium"])  # same panel roots
    args = ap.parse_args()
    ws = Path.cwd()
    res = analyze_story(ws, args.story, args.kind)
    print(f"Analyzed {args.story} ({args.kind}) -> {ws / 'data' / 'story' / args.story.replace(' ', '_') / 'analysis.json'}")


if __name__ == "__main__":
    main()
