#!/usr/bin/env python3
"""
Scene Narrator: generate concise narration describing what's visible in a selected panel sequence.
Heuristic, offline, no external models required. Uses HSV, contrast, edges, and optional face cue.
"""
from __future__ import annotations
from pathlib import Path
from typing import List, Tuple
from PIL import Image, ImageStat, ImageFilter

try:
    import cv2  # type: ignore
except Exception:
    cv2 = None  # type: ignore


def _metrics(p: Path) -> Tuple[float, float, float, float]:
    """Return (sat, bright, contrast, edges) ~ 0..1."""
    try:
        im = Image.open(p).convert("RGB").resize((128, 128))
        hsv = im.convert("HSV")
        st = ImageStat.Stat(hsv)
        s = float(st.mean[1]) / 255.0
        v = float(st.mean[2]) / 255.0
        vstd = float(st.stddev[2]) / 128.0
        edges = im.convert("L").filter(ImageFilter.FIND_EDGES)
        e = ImageStat.Stat(edges).mean[0] / 255.0
        return (s, v, min(1.0, vstd), e)
    except Exception:
        return (0.3, 0.5, 0.2, 0.2)


def _face_cue(p: Path) -> float:
    if cv2 is None:
        return 0.0
    try:
        img = cv2.imread(str(p))
        if img is None:
            return 0.0
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        try:
            cascade_path = getattr(cv2, 'data').haarcascades + 'haarcascade_frontalface_default.xml'  # type: ignore
        except Exception:
            return 0.0
        cc = cv2.CascadeClassifier(cascade_path)
        faces = cc.detectMultiScale(gray, 1.2, 5)
        return min(1.0, 0.2 * len(faces))
    except Exception:
        return 0.0


def _mood(avg_s: float, avg_v: float) -> str:
    if avg_v < 0.35:
        return "tense"
    if avg_s < 0.28:
        return "mysterious"
    if avg_v > 0.7 and avg_s > 0.45:
        return "heroic"
    return "calm"


def describe_panels(panels: List[Path], story: str, kind: str) -> str:
    if not panels:
        return f"A brief visual moment from {story}."
    # Aggregate simple features
    S = V = C = E = F = 0.0
    n = 0
    for p in panels:
        s, v, c, e = _metrics(p)
        f = _face_cue(p)
        S += s; V += v; C += c; E += e; F += f
        n += 1
    avg_s, avg_v, avg_c, avg_e, avg_f = (S/n, V/n, C/n, E/n, F/n) if n else (0.4, 0.5, 0.3, 0.3, 0.0)
    mood = _mood(avg_s, avg_v)
    pace = "quick" if avg_e > 0.45 or avg_c > 0.5 else "measured"
    focus = "close-ups" if avg_f > 0.1 else "wide frames"
    # Build a concise, present-tense narration that invites the viewer in
    intro = f"In {story}, the scene opens with a {mood} tone."
    body = (
        f" Panels glide across the page with {pace} movement. "
        f"We move through {focus}, crisp inks and saturated colors hinting at rising stakes. "
        f"Each cut holds just long enough for the eye to catch the action before we transition to the next beat."
    )
    outro = " The moment builds, framing the conflict with momentum and clarity."
    return (intro + body + outro).strip()
