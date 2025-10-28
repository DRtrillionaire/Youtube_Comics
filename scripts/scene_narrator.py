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


def _beat_template(s: float, v: float, c: float, e: float, face: float, pos: int, total: int) -> str:
    """Return a short, natural present-tense line tailored to per-panel cues.
    Inputs in ~0..1. Avoids naming characters; focuses on visible mood and motion.
    """
    leadins = [
        "We slide in",
        "The frame settles",
        "We ease across",
        "A quick shift",
        "The camera drifts",
        "We hold for a breath",
    ]
    lead = leadins[pos % len(leadins)]
    mood = "tense" if v < 0.35 else ("muted" if s < 0.28 else ("bold" if (v > 0.7 and s > 0.45) else "measured"))
    pace = "quick" if (e > 0.45 or c > 0.5) else "steady"
    focus = "close" if face > 0.1 else "wide"
    # Build a compact clause mix; keep to ~12–16 words
    bits: List[str] = []
    if focus == "close":
        bits.append("on faces and motive")
    else:
        bits.append("over wide inks and motion")
    if mood in ("tense", "muted"):
        bits.append("with quiet pressure")
    elif mood == "bold":
        bits.append("with color hitting hard")
    else:
        bits.append("with lines breathing")
    if pace == "quick":
        bits.append("before the cut")
    else:
        bits.append("long enough to land")
    return f"{lead} {', '.join(bits)}."


def describe_beats(panels: List[Path], limit: int | None = None) -> List[str]:
    """Produce a list of short, human-sounding beat lines, one per panel (or up to limit).
    Uses the same light metrics as describe_panels. Keeps each line concise for TTS.
    """
    if not panels:
        return []
    beats: List[str] = []
    n = len(panels)
    use_n = min(n, limit if isinstance(limit, int) and limit > 0 else n)
    for i, p in enumerate(panels[:use_n]):
        s, v, c, e = _metrics(p)
        f = _face_cue(p)
        beats.append(_beat_template(s, v, c, e, f, i, use_n))
    return beats
