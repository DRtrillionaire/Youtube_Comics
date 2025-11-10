#!/usr/bin/env python3
"""
Workspace cleanup utility (safe by default).

Removes generated artifacts from known folders. Dry-run by default.

Targets (configurable):
  - logs/
  - data/outputs/, data/captions/, data/thumbnails/, data/audio/, data/music/, data/sfx/
  - data/panels/, data/pages/, data/review/, data/moments/, data/ocr/
  - temp/, **/__pycache__/

Usage:
  python -m scripts.cleanup --dry-run       # show what would be deleted
  python -m scripts.cleanup --yes           # actually delete
  python -m scripts.cleanup --only data/outputs data/captions

This tool never touches configs/, scripts/, services/, assets/, or git metadata.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path
from typing import List


DEFAULT_TARGETS = [
    "logs",
    "data/outputs",
    "data/captions",
    "data/thumbnails",
    "data/audio",
    "data/music",
    "data/sfx",
    "data/panels",
    "data/pages",
    "data/review",
    "data/moments",
    "data/ocr",
    "temp",
]


def _find_pycache(root: Path) -> List[Path]:
    return [p for p in root.rglob("__pycache__") if p.is_dir()]


def cleanup(ws: Path, targets: List[str], dry_run: bool) -> List[str]:
    removed: List[str] = []
    for t in targets:
        p = (ws / t).resolve()
        if p.exists():
            removed.append(str(p))
            if not dry_run:
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    try:
                        p.unlink()
                    except Exception:
                        pass
    # Remove __pycache__ everywhere
    for pc in _find_pycache(ws):
        removed.append(str(pc))
        if not dry_run:
            shutil.rmtree(pc, ignore_errors=True)
    return removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="List what would be removed, do not delete")
    ap.add_argument("--yes", action="store_true", help="Proceed with deletion")
    ap.add_argument("--only", nargs="*", default=None, help="Limit to specific target paths relative to repo root")
    args = ap.parse_args()

    ws = Path.cwd()
    targets = args.only if args.only else DEFAULT_TARGETS
    dry = args.dry_run or (not args.yes)
    removed = cleanup(ws, targets, dry)
    if dry:
        print("DRY-RUN: would remove:")
    else:
        print("Removed:")
    for r in removed:
        print(" -", r)


if __name__ == "__main__":
    main()
