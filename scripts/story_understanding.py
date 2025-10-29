#!/usr/bin/env python3
"""
Story Understanding: derive beat boundaries and lightweight summaries.
- Optional OCR via pytesseract if installed; else text stays empty
- Visual similarity via basic features (saturation/brightness/edges)
- Boundary detection where similarity drops or features change sharply
- Output: data/story/<Story>/beats.json

This improves episode planning by aligning to semantic beats instead
of fixed panel counts.
"""
from __future__ import annotations
from pathlib import Path
from typing import List, Dict, Any, Tuple
import json
import math

try:
    import pytesseract  # type: ignore
    from PIL import Image
except Exception:  # Pillow is required elsewhere too
    from PIL import Image  # type: ignore
    pytesseract = None  # type: ignore

from PIL import ImageStat, ImageFilter


def _panel_paths(ws: Path, story: str, kind: str) -> List[Path]:
    pdir = ws / "data" / "panels" / story.replace(" ", "_") / kind
    return sorted(pdir.glob("panel_*.png"))


def _ocr_text(p: Path) -> str:
    if pytesseract is None:
        return ""
    try:
        im = Image.open(p)
        txt = pytesseract.image_to_string(im)
        return (txt or "").strip()
    except Exception:
        return ""


def _features(p: Path) -> Tuple[float, float, float]:
    """Return (sat, bright, edge) in 0..1."""
    try:
        im = Image.open(p).convert("RGB").resize((256, 256))
        hsv = im.convert("HSV")
        st = ImageStat.Stat(hsv)
        s = float(st.mean[1]) / 255.0
        v = float(st.mean[2]) / 255.0
        e = ImageStat.Stat(im.convert("L").filter(ImageFilter.FIND_EDGES)).mean[0] / 255.0
        return (s, v, e)
    except Exception:
        return (0.4, 0.5, 0.2)


def _bow(text: str) -> Dict[str, int]:
    import re
    words = re.findall(r"[A-Za-z0-9']+", (text or "").lower())
    bag: Dict[str, int] = {}
    for w in words:
        if len(w) < 3:
            continue
        bag[w] = bag.get(w, 0) + 1
    return bag


def _cosine(a: Dict[str, int], b: Dict[str, int]) -> float:
    if not a and not b:
        return 1.0
    import math
    inter = set(a) & set(b)
    dot = sum(a[k] * b[k] for k in inter)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _delta(f1: Tuple[float,float,float], f2: Tuple[float,float,float]) -> float:
    return abs(f1[0]-f2[0]) + abs(f1[1]-f2[1]) + abs(f1[2]-f2[2])


def derive_beats(ws: Path, story: str, kind: str) -> Dict[str, Any]:
    panels = _panel_paths(ws, story, kind)
    N = len(panels)
    # Gather per-panel text bag and features
    bows: List[Dict[str,int]] = []
    feats: List[Tuple[float,float,float]] = []
    for p in panels:
        txt = _ocr_text(p)
        bows.append(_bow(txt))
        feats.append(_features(p))
    # Load reading seconds if available
    read_secs: List[float] = []
    ajson = ws / "data" / "story" / story.replace(" ", "_") / "analysis.json"
    if ajson.exists():
        try:
            data = json.loads(ajson.read_text())
            read_secs = [float(x) for x in data.get("reading_seconds", [])]
        except Exception:
            read_secs = []
    if not read_secs:
        read_secs = [2.5] * N
    # Compute boundary scores between i-1 and i
    bounds: List[int] = [0]
    for i in range(1, N):
        sim = _cosine(bows[i-1], bows[i])
        dv = _delta(feats[i-1], feats[i])
        # Low similarity or large visual change -> boundary
        score = (1.0 - sim) * 0.6 + min(1.0, dv) * 0.4
        if score > 0.55:
            bounds.append(i)
    if bounds[-1] != N:
        bounds.append(N)
    # Build beats from boundaries
    beats = []
    for j in range(1, len(bounds)):
        s = bounds[j-1]
        e = bounds[j]
        secs = sum(read_secs[s:e])
        # Build tiny summary from top words in span
        span: Dict[str,int] = {}
        for k in range(s, e):
            for w, c in bows[k].items():
                span[w] = span.get(w, 0) + c
        top = sorted(span.items(), key=lambda t: t[1], reverse=True)[:5]
        kws = ", ".join(w for w,_ in top)
        summary = (f"Beat {len(beats)+1}: {kws}" if kws else f"Beat {len(beats)+1}")
        beats.append({"start": s, "end": e, "seconds": round(secs, 2), "summary": summary})
    out = {"story": story, "kind": kind, "beats": beats, "panels": N}
    out_dir = ws / "data" / "story" / story.replace(" ", "_")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "beats.json").write_text(json.dumps(out, indent=2))
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short","medium"])
    args = ap.parse_args()
    ws = Path.cwd()
    res = derive_beats(ws, args.story, args.kind)
    print(f"Derived beats: {ws / 'data' / 'story' / args.story.replace(' ', '_') / 'beats.json'} ({len(res.get('beats', []))} beats)")


if __name__ == "__main__":
    main()
