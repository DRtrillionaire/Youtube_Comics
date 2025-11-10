#!/usr/bin/env python3
"""
CLI to build cinematic highlights for a story using HighlightEngine.

Usage:
  python -m scripts.build_highlights --story "Infinite Crisis" --top-k 50 --seed 4242
"""
from __future__ import annotations

import argparse
from pathlib import Path
from services.ai.highlight_engine import HighlightEngine, write_highlights


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--top-k", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--window", type=int, default=6, help="Panels per highlight window")
    args = ap.parse_args()
    ws = Path.cwd()
    seed = args.seed if args.seed != 0 else None
    eng = HighlightEngine(ws, seed=seed)
    payload = eng.build(args.story, top_k=int(args["top-k"]) if isinstance(args, dict) and "top-k" in args else args.top_k, window_panels=args.window)
    out = write_highlights(ws, args.story, payload)
    print(f"Wrote highlights: {out} ({len(payload.get('highlights', []))} items)")


if __name__ == "__main__":
    main()
