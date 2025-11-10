#!/usr/bin/env python3
"""
Scene Narrator: generate concise narration describing what's visible in a selected panel sequence.
Heuristic, offline, no external models required. Uses HSV, contrast, edges, and optional face cue.
"""
from __future__ import annotations
from pathlib import Path
from typing import Dict, List, Tuple
from PIL import Image, ImageStat, ImageFilter
import hashlib
import json
from pathlib import Path

from services.utils.io import read_yaml
from services.nlp.llm_narration import AINarrator, AISettings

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


def _load_style() -> Dict:
    """Load optional narration style config to diversify phrasing.
    Falls back to safe defaults when missing.
    """
    cfg_path = Path("configs/narration.yaml")
    if cfg_path.exists():
        try:
            cfg = read_yaml(cfg_path)
            return cfg or {}
        except Exception:
            return {}
    return {}


_STYLE = _load_style()
_AI = AINarrator(AISettings.from_config())


def _hash_pick(items: List[str], salt: str) -> str:
    if not items:
        return ""
    h = hashlib.sha256(salt.encode("utf-8")).digest()
    idx = h[0] % len(items)
    return items[idx]

def _hash_pick_alt(items: List[str], salt: str, shift: int = 1) -> str:
    if not items:
        return ""
    h = hashlib.sha256(salt.encode("utf-8")).digest()
    idx = (h[0] + (shift % len(items))) % len(items)
    return items[idx]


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

    # Try AI narration first (if enabled), then fall back to heuristic style
    if _AI.enabled():
        cues = {"avg_s": avg_s, "avg_v": avg_v, "avg_c": avg_c, "avg_e": avg_e, "face": avg_f}
        ai_text = _AI.describe_panels(story=story, kind=kind, cues=cues) or ""
        if ai_text:
            low = ai_text.lower()
            banned = [s.lower() for s in _STYLE.get("banned", [])]
            if any(b in low for b in banned):
                # Soft sanitize by trimming to first sentence and removing motion clause words
                ai_text = ai_text.split(".")[0].strip().rstrip(".") + "."
            return ai_text.strip()

    # Style pools with safe defaults; override from config if present
    lead_opts = _STYLE.get("panel_intro", [
        "We open on",
        "This moment lands",
        "The page draws us",
        "Here, we settle",
    ])
    move_opts = _STYLE.get("panel_motion", [
        "frames easing from cut to cut",
        "clean transitions that let the ink breathe",
        "steady motion that keeps the eye tracking",
        "edits that hold just enough to read",
    ])
    mood_opts = {
        "tense": _STYLE.get("mood_tense", ["low light and weight in the lines"]),
        "mysterious": _STYLE.get("mood_mysterious", ["soft contrast and quiet space"]),
        "heroic": _STYLE.get("mood_heroic", ["bright color and confident strokes"]),
        "calm": _STYLE.get("mood_calm", ["measured pacing and open panels"]),
    }
    banned = [s.lower() for s in _STYLE.get("banned", [
        "tension builds",
        "rising stakes",
        "we move through",
        "the camera",
    ])]

    salt = f"{story}:{kind}:{int(avg_s*100)}:{int(avg_v*100)}:{int(avg_e*100)}"
    lead = _hash_pick(lead_opts, salt)
    move = _hash_pick(move_opts, salt + ":m")
    mood_phrase = _hash_pick(mood_opts.get(mood, [mood]), salt + ":u") or mood
    parts = [
        f"{lead} {focus} in {story},",
        f"{move},",
        f"with {mood_phrase}.",
    ]
    line = " ".join(parts)
    low = line.lower()
    if any(b in low for b in banned):
        # Soft replace: drop the motion clause
        line = f"{lead} {focus} in {story}, with {mood_phrase}."
    return line.strip()


def _beat_template(s: float, v: float, c: float, e: float, face: float, pos: int, total: int, alt: int = 0) -> str:
    """Return a short, natural present-tense line tailored to per-panel cues.
    Inputs in ~0..1. Avoids naming characters; focuses on visible mood and motion.
    """
    leadins = _STYLE.get("beat_leads", [
        "We slide in",
        "The frame settles",
        "We ease across",
        "A quick shift",
        "We hold for a breath",
    ])
    lead = (_hash_pick_alt(leadins, f"lead:{pos}:{total}:{int(s*100)}{int(v*100)}", alt)
        if alt else _hash_pick(leadins, f"lead:{pos}:{total}:{int(s*100)}{int(v*100)}"))
    mood = "tense" if v < 0.35 else ("muted" if s < 0.28 else ("bold" if (v > 0.7 and s > 0.45) else "measured"))
    pace = "quick" if (e > 0.45 or c > 0.5) else "steady"
    focus = "close" if face > 0.1 else "wide"
    focus_bits = {
        "close": _STYLE.get("focus_close", ["on faces and motive", "tight on reaction"]),
        "wide": _STYLE.get("focus_wide", ["over wide inks and motion", "framing the space"]),
    }
    mood_bits = {
        "tense": _STYLE.get("mood_bits_tense", ["with quiet pressure", "in low light"]),
        "muted": _STYLE.get("mood_bits_muted", ["with softened contrast", "kept restrained"]),
        "bold": _STYLE.get("mood_bits_bold", ["with color hitting hard", "lines punching through"]),
        "measured": _STYLE.get("mood_bits_measured", ["with lines breathing", "room to read"]),
    }
    pace_bits = {
        "quick": _STYLE.get("pace_quick", ["before the cut", "then we snap"]),
        "steady": _STYLE.get("pace_steady", ["long enough to land", "we let it sit"]),
    }
    banned = [s.lower() for s in _STYLE.get("banned", [])]
    choices = [
        (_hash_pick_alt(focus_bits[focus], f"f:{pos}", alt) if alt else _hash_pick(focus_bits[focus], f"f:{pos}")),
        (_hash_pick_alt(mood_bits[mood], f"m:{pos}", alt) if alt else _hash_pick(mood_bits[mood], f"m:{pos}")),
        (_hash_pick_alt(pace_bits[pace], f"p:{pos}", alt) if alt else _hash_pick(pace_bits[pace], f"p:{pos}")),
    ]
    line = f"{lead} {', '.join(choices)}."
    if any(b in line.lower() for b in banned):
        # regenerate by rotating choices
        alt_choices = [choices[1], choices[2], choices[0]]
        line = f"{lead} {', '.join(alt_choices)}."
    return line


def describe_beats(panels: List[Path], limit: int | None = None) -> List[str]:
    """Produce a list of short, human-sounding beat lines, one per panel (or up to limit).
    Uses the same light metrics as describe_panels. Keeps each line concise for TTS.
    """
    if not panels:
        return []
    beats: List[str] = []
    n = len(panels)
    use_n = min(n, limit if isinstance(limit, int) and limit > 0 else n)
    # If AI is enabled, try a single-shot multi-beat generation first
    if _AI.enabled():
        cues: List[Dict[str, float]] = []
        for p in panels[:use_n]:
            s, v, c, e = _metrics(p)
            f = _face_cue(p)
            cues.append({"s": s, "v": v, "c": c, "e": e, "f": f})
        ai_lines = _AI.describe_beats(story="", cues_per_panel=cues, limit=use_n)
        if ai_lines:
            # Enforce banlist softly
            banned = [s.lower() for s in _STYLE.get("banned", [])]
            cleaned: List[str] = []
            for ln in ai_lines[:use_n]:
                l = ln.strip()
                if any(b in l.lower() for b in banned):
                    # Replace with templated fallback for this position
                    idx = len(cleaned)
                    c = cues[idx]
                    l = _beat_template(c["s"], c["v"], c["c"], c["e"], c["f"], idx, use_n)
                cleaned.append(l)
            return cleaned
    # Fallback heuristic beats
    for i, p in enumerate(panels[:use_n]):
        s, v, c, e = _metrics(p)
        f = _face_cue(p)
        line = _beat_template(s, v, c, e, f, i, use_n)
        if beats and line.strip().lower() == beats[-1].strip().lower():
            # generate an alternate variant to reduce repetition
            line = _beat_template(s, v, c, e, f, i, use_n, alt=1)
        beats.append(line)
    return beats
