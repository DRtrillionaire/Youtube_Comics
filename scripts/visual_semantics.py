#!/usr/bin/env python3
"""
Visual semantics CLI (optional).

Runs multimodal analysis over a selected set of panels to generate compact JSON
with tags, mood, and actions. Outputs:
- data/story/<Story>/visual.json

Safe defaults: disabled unless configs/vision_ai.yaml enabled or YTC_AI_VISUAL=1.
If API keys are missing, writes a stub.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from services.vision.llm_visual import VisualAI, VisualAISettings
from services.utils.io import ensure_dir


def _panels(ws: Path, story: str, kind: str) -> List[Path]:
    pdir = ws / "data" / "panels" / story.replace(" ", "_") / kind
    return sorted(pdir.glob("panel_*.png"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short", "medium"])
    ap.add_argument("--limit", type=int, default=12, help="Max panels to sample")
    args = ap.parse_args()

    ws = Path.cwd()
    vis = VisualAI(VisualAISettings.from_config())
    panels = _panels(ws, args.story, args.kind)
    sample = panels[: max(0, min(len(panels), args.limit))]

    results: List[Dict[str, Any]] = []
    if vis.enabled():
        for i, p in enumerate(sample):
            obj = vis.analyze_panel(p)
            results.append({"panel": p.name, "idx": i, "analysis": obj or {}})
    else:
        # Stub: minimal heuristic tags
        for i, p in enumerate(sample):
            results.append({"panel": p.name, "idx": i, "analysis": {"tags": ["panel", "ink"], "mood": "measured"}})

    out_dir = ws / "data" / "story" / args.story.replace(" ", "_")
    ensure_dir(out_dir)
    (out_dir / "visual.json").write_text(json.dumps({
        "story": args.story,
        "kind": args.kind,
        "panels": results,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print("OK")


if __name__ == "__main__":
    main()
