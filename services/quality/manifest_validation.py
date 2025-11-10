"""Highlight manifest validation utilities.

Lightweight checks to ensure a rendered highlight variant is suitable for
publishing. This module avoids heavy dependencies (like actually probing
media) so tests can run fast and offline; when richer metadata is present
in the manifest (e.g., video width/height/fps), it will be validated.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any, List, Tuple

EXPECTED_VARIANTS = {
    "9x16": {"width": 1080, "height": 1920, "min_sec": 8.0, "max_sec": 40.0},
    "16x9": {"width": 1920, "height": 1080, "min_sec": 8.0, "max_sec": 60.0},
    "1x1": {"width": 1080, "height": 1080, "min_sec": 8.0, "max_sec": 40.0},
}


def _load_json(p: Path) -> Dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def validate_highlight_manifest(manifest_path: Path, variant_expected: str) -> Tuple[bool, List[str]]:
    """Validate the given highlight manifest.

    Returns (ok, problems). On success, problems is empty.
    The function performs best-effort checks without requiring ffprobe.
    """
    problems: List[str] = []
    if not manifest_path.exists():
        return False, ["manifest not found"]
    try:
        data = _load_json(manifest_path)
    except Exception as e:
        return False, [f"manifest unreadable: {e}"]

    # Basic fields
    variant = str(data.get("variant")) if data.get("variant") is not None else ""
    if variant != variant_expected:
        problems.append(f"variant mismatch: expected {variant_expected}, got {variant or 'missing'}")

    if not data.get("ok", False):
        problems.append("render ok=false")

    story = data.get("story")
    if not story:
        problems.append("missing story")

    # Panels present
    panels = data.get("panels") or []
    if not isinstance(panels, list) or len(panels) == 0:
        problems.append("no panels listed")

    # Optional video info validation
    exp = EXPECTED_VARIANTS.get(variant_expected)
    vinfo = data.get("video") or {}
    if exp and isinstance(vinfo, dict):
        try:
            w_raw = vinfo.get("width")
            w = int(w_raw) if w_raw is not None else None
        except Exception:
            w = None
        try:
            h_raw = vinfo.get("height")
            h = int(h_raw) if h_raw is not None else None
        except Exception:
            h = None
        if w and h:
            if w != exp["width"] or h != exp["height"]:
                problems.append(f"resolution mismatch: expected {exp['width']}x{exp['height']}, got {w}x{h}")
        dur = float(vinfo.get("duration", 0.0) or 0.0)
        # Only check if duration present
        if dur > 0.0:
            if not (exp["min_sec"] <= dur <= exp["max_sec"]):
                problems.append(f"duration out of range: {dur:.1f}s not in [{exp['min_sec']},{exp['max_sec']}]s")

    return (len(problems) == 0), problems
