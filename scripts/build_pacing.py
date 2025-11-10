#!/usr/bin/env python3
"""
Build pacing.json from OCR outputs.

Reads data/ocr/<Story>/**/ocr.json files (produced by scripts.ocr_topics),
computes per-panel duration hints using configs/pacing.yaml, and writes
data/story/<Story>/pacing.json with a 'reading_seconds' array.

Ordering: pages and panels are sorted lexicographically and by recorded 'order' in per-page OCR.
Safe: CPU-only, handles missing files gracefully.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from services.utils.io import read_yaml, ensure_dir


def _panel_texts(ocr_root: Path) -> List[str]:
    texts: List[str] = []
    if not ocr_root.exists():
        return texts
    pages = sorted([p for p in ocr_root.iterdir() if p.is_dir()])
    for page in pages:
        o = page / "ocr.json"
        if not o.exists():
            continue
        try:
            data = json.loads(o.read_text())
            panels = data.get("panels") or []
            panels = sorted(panels, key=lambda x: int(x.get("order", 0)))
            for it in panels:
                texts.append(str(it.get("text") or ""))
        except Exception:
            continue
    return texts


def _estimate_secs(text: str, cfg: Dict) -> float:
    cps = float(cfg.get("cps", 13.0))
    min_sec = float(cfg.get("min_sec", 1.8))
    max_sec = float(cfg.get("max_sec", 6.0))
    per_line = float(cfg.get("per_line_bonus", 0.25))
    ws_w = float(cfg.get("whitespace_weight", 0.2))
    t = text or ""
    # Count characters excluding spaces; weight whitespace/newlines separately
    chars = sum(1 for ch in t if not ch.isspace())
    lines = max(1, t.count("\n") + 1)
    ws = sum(1 for ch in t if ch.isspace())
    base = (chars / max(1.0, cps)) + (lines - 1) * per_line + ws_w * (ws / max(1.0, cps))
    return float(max(min_sec, min(max_sec, base)))


def build_pacing(ws: Path, story: str) -> Dict:
    cfg = read_yaml(ws / "configs" / "pacing.yaml") if (ws / "configs" / "pacing.yaml").exists() else {}
    ocr_root = ws / "data" / "ocr" / story.replace(" ", "_")
    texts = _panel_texts(ocr_root)
    secs = [_estimate_secs(t, cfg) for t in texts]
    out = {
        "story": story,
        "source": "ocr",
        "cps": float(cfg.get("cps", 13.0)),
        "reading_seconds": [round(x, 2) for x in secs],
        "count_panels": len(secs),
    }
    out_dir = ws / "data" / "story" / story.replace(" ", "_")
    ensure_dir(out_dir)
    (out_dir / "pacing.json").write_text(json.dumps(out, indent=2))
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    args = ap.parse_args()
    ws = Path.cwd()
    res = build_pacing(ws, args.story)
    print(f"Wrote pacing: {ws / 'data' / 'story' / args.story.replace(' ', '_') / 'pacing.json'} ({res.get('count_panels', 0)} panels)")


if __name__ == "__main__":
    main()
