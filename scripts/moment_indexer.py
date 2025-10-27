#!/usr/bin/env python3
"""
Moment Indexer: analyze a story's panels and produce key moments for shorts/mediums.
Outputs: data/moments/{story}/{kind}/index.json
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import List, Dict, Any, Tuple
from PIL import Image, ImageStat

# Reuse scoring from scene_scanner if present
try:
    from scripts.scene_scanner import score_panels  # type: ignore
except Exception:
    score_panels = None  # type: ignore


def _mood_from_panels(panels: List[Path]) -> Tuple[str, float, float]:
    if not panels:
        return ("calm", 0.5, 0.4)
    bs, ss, n = 0.0, 0.0, 0
    for p in panels[:3]:
        try:
            im = Image.open(p).convert("RGB").resize((64, 64))
            hsv = im.convert("HSV")
            st = ImageStat.Stat(hsv)
            s_mean = float(st.mean[1]) / 255.0
            v_mean = float(st.mean[2]) / 255.0
            ss += s_mean
            bs += v_mean
            n += 1
        except Exception:
            continue
    if n == 0:
        return ("calm", 0.5, 0.4)
    avg_b = bs / n
    avg_s = ss / n
    if avg_b < 0.35:
        mood = "tense"
    elif avg_s < 0.28:
        mood = "mystery"
    elif avg_b > 0.7 and avg_s > 0.45:
        mood = "heroic"
    else:
        mood = "calm"
    return (mood, avg_b, avg_s)


def build_moment_index(ws: Path, story: str, kind: str, window: int = 5, top_k: int = 10) -> Path:
    panel_dir = ws / "data" / "panels" / story.replace(" ", "_") / kind
    panels = sorted(panel_dir.glob("panel_*.png"))
    if not panels:
        raise SystemExit(f"No panels found for {story}/{kind} at {panel_dir}")
    # scores
    if score_panels is None:
        # fallback: simple saturation + edges proxy via HSV stats
        sc: List[float] = []
        for p in panels:
            try:
                im = Image.open(p).convert("RGB").resize((64, 64))
                hsv = im.convert("HSV")
                st = ImageStat.Stat(hsv)
                s = float(st.mean[1]) / 255.0
                vstd = float(st.stddev[2]) / 128.0
                sc.append(0.6 * s + 0.4 * min(1.0, vstd))
            except Exception:
                sc.append(0.2)
    else:
        sc = score_panels(panels)
    n = len(panels)
    w = max(3, min(window, n))
    candidates: List[Tuple[float, int, int]] = []  # (avg_score, start, end)
    for i in range(0, n - w + 1):
        avg = sum(sc[i:i+w]) / float(w)
        candidates.append((avg, i, i + w))
    # Also consider slightly longer windows for mediums
    for i in range(0, n - (w + 2) + 1):
        ww = w + 2
        avg = sum(sc[i:i+ww]) / float(ww)
        candidates.append((avg, i, i + ww))
    candidates.sort(key=lambda t: t[0], reverse=True)
    top = candidates[:top_k]
    # Build records with mood
    records: List[Dict[str, Any]] = []
    for avg, s, e in top:
        sub = panels[s:e]
        mood, b, s_mean = _mood_from_panels(sub)
        records.append({
            "start": s,
            "end": e,  # exclusive
            "avg_score": float(avg),
            "mood": mood,
            "brightness": b,
            "saturation": s_mean,
            "count": e - s,
        })
    out_dir = ws / "data" / "moments" / story.replace(" ", "_") / kind
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "index.json"
    out.write_text(json.dumps({
        "story": story,
        "kind": kind,
        "total_panels": n,
        "moments": records,
    }, indent=2))
    return out


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--story", required=True)
    p.add_argument("--kind", required=True, choices=["short","medium","long"])
    p.add_argument("--window", type=int, default=5)
    p.add_argument("--top_k", type=int, default=10)
    args = p.parse_args()
    ws = Path.cwd()
    path = build_moment_index(ws, args.story, args.kind, args.window, args.top_k)
    print(f"Moments index written: {path}")

if __name__ == "__main__":
    main()
