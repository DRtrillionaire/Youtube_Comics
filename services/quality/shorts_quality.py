"""Quality heuristics for short highlight videos.

Computes metrics from a highlight manifest + optional video info
and returns a structured report with pass/fail flags.

We intentionally avoid heavy decoding of media to keep tests light;
ffprobe-derived data in the manifest is used when present.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import json
from typing import Dict, Any, List, Tuple

MIN_PANELS = 3
MAX_DUPLICATE_PANEL_HASH_RATIO = 0.5  # allow <=50% duplicates
MIN_DURATION = 8.0
MAX_DURATION = 40.0
TARGET_ASPECTS = {
    "9x16": (9, 16),
    "16x9": (16, 9),
    "1x1": (1, 1),
}


@dataclass
class QualityReport:
    variant: str
    duration: float | None
    panel_count: int
    unique_panel_ratio: float
    aspect_ok: bool
    duration_ok: bool
    min_panels_ok: bool
    narration_present: bool
    captions_present: bool
    overall_pass: bool
    problems: List[str]

    def to_dict(self) -> Dict[str, Any]:  # convenience
        d = asdict(self)
        return d


def _safe_json(p: Path) -> Dict[str, Any]:
    try:
        return json.loads(p.read_text())
    except Exception:
        return {}


def _hash_panel_path(p: str) -> str:
    # hash only filename segment to avoid long paths; not cryptographic
    return Path(p).name.lower()


def evaluate_manifest(manifest_path: Path) -> QualityReport:
    if not manifest_path.exists():
        return QualityReport(
            variant="?", duration=None, panel_count=0, unique_panel_ratio=0.0,
            aspect_ok=False, duration_ok=False, min_panels_ok=False,
            narration_present=False, captions_present=False,
            overall_pass=False, problems=["manifest missing"],
        )
    data = _safe_json(manifest_path)
    variant = str(data.get("variant", "?"))
    panels: List[str] = [str(p) for p in data.get("panels") or []]
    panel_count = len(panels)
    narration_present = bool(data.get("audio"))
    captions_present = bool(data.get("captions"))
    duration_target = float(data.get("duration_target", 0.0) or 0.0)
    vinfo = data.get("video") or {}
    duration_probe = vinfo.get("duration") if isinstance(vinfo, dict) else None
    duration = float(duration_probe or duration_target or 0.0) if (duration_probe or duration_target) else None
    problems: List[str] = []

    # Panels uniqueness (filename hash heuristic)
    if panel_count:
        hashes = [_hash_panel_path(p) for p in panels]
        uniq = len(set(hashes))
        unique_ratio = uniq / panel_count
    else:
        unique_ratio = 0.0
    if panel_count < MIN_PANELS:
        problems.append(f"too few panels: {panel_count} < {MIN_PANELS}")
    if unique_ratio < (1 - MAX_DUPLICATE_PANEL_HASH_RATIO):
        problems.append(f"low uniqueness ratio: {unique_ratio:.2f}")

    # Duration checks
    duration_ok = True
    if duration is None or duration <= 0:
        problems.append("missing or invalid duration")
        duration_ok = False
    else:
        if duration < MIN_DURATION:
            problems.append(f"duration too short: {duration:.1f}s < {MIN_DURATION}s")
            duration_ok = False
        if duration > MAX_DURATION:
            problems.append(f"duration too long: {duration:.1f}s > {MAX_DURATION}s")
            duration_ok = False

    # Aspect ratio from video info if present
    aspect_ok = True
    if isinstance(vinfo, dict) and vinfo.get("width") and vinfo.get("height"):
        try:
            w_raw = vinfo.get("width")
            h_raw = vinfo.get("height")
            w = int(w_raw) if w_raw is not None else -1
            h = int(h_raw) if h_raw is not None else -1
        except Exception:
            w, h = -1, -1
        if w > 0 and h > 0:
            target = TARGET_ASPECTS.get(variant)
            if target:
                tw, th = target
                # Accept small tolerance by comparing reduced ratios
                if abs((w / h) - (tw / th)) > 0.01:
                    problems.append(f"aspect mismatch: got {w}x{h} vs target {tw}:{th}")
                    aspect_ok = False
        else:
            aspect_ok = False
            problems.append("invalid width/height values")
    else:
        # If no video info, we can't assert aspect; keep it tentative but warn.
        problems.append("no video dimension info")
        aspect_ok = False

    min_panels_ok = panel_count >= MIN_PANELS

    if not narration_present:
        problems.append("narration missing")
    if not captions_present:
        problems.append("captions missing")

    overall_pass = (
        duration_ok and aspect_ok and min_panels_ok and narration_present and captions_present and unique_ratio >= (1 - MAX_DUPLICATE_PANEL_HASH_RATIO)
    )

    return QualityReport(
        variant=variant,
        duration=duration,
        panel_count=panel_count,
        unique_panel_ratio=unique_ratio,
        aspect_ok=aspect_ok,
        duration_ok=duration_ok,
        min_panels_ok=min_panels_ok,
        narration_present=narration_present,
        captions_present=captions_present,
        overall_pass=overall_pass,
        problems=problems,
    )


def gate(manifest_path: Path, allow_override: bool = False) -> Tuple[bool, QualityReport]:
    """Return (allowed, report). override bypasses failures but still returns metrics."""
    report = evaluate_manifest(manifest_path)
    if report.overall_pass:
        return True, report
    return (allow_override, report)
