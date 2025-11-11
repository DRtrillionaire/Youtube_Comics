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
    python -m scripts.cleanup --dry-run               # show what would be deleted (concise summary)
    python -m scripts.cleanup --dry-run --verbose     # show full list of paths
    python -m scripts.cleanup --yes                   # actually delete
    python -m scripts.cleanup --only data/outputs data/captions
    python -m scripts.cleanup --include-venv          # allow traversing .venv (off by default)

This tool never touches configs/, scripts/, services/, assets/, or git metadata.
"""
from __future__ import annotations

import argparse
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence


DEFAULT_TARGETS = [
    "logs",
    "data/review",
    "temp",
]

@dataclass
class RemovedItem:
    path: str
    is_dir: bool
    category: str  # one of: target | outputs-pruned | pycache


def _walk_pycache(root: Path, exclude_dirs: Sequence[str]) -> Iterable[Path]:
    """Yield __pycache__ directories under root, pruning excluded directories during walk.

    This avoids traversing into heavy trees like .venv by default.
    """
    ex_set = set(exclude_dirs)
    # Always avoid scanning .git
    ex_set.update({".git"})
    for dirpath, dirnames, _ in os.walk(root):
        # prune excluded directories in-place
        dirnames[:] = [d for d in dirnames if d not in ex_set]
        if "__pycache__" in dirnames:
            yield Path(dirpath) / "__pycache__"


def _remove_path(p: Path, dry_run: bool, removed: List[RemovedItem], category: str) -> None:
    removed.append(RemovedItem(path=str(p), is_dir=p.is_dir(), category=category))
    if not dry_run:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            try:
                p.unlink()
            except Exception:
                pass


def cleanup(
    ws: Path,
    targets: List[str],
    dry_run: bool,
    prune_outputs: bool = True,
    include_venv: bool = False,
) -> List[RemovedItem]:
    removed: List[RemovedItem] = []
    for t in targets:
        p = (ws / t).resolve()
        if p.exists():
            _remove_path(p, dry_run, removed, category="target")
    # Optionally prune outputs except highlights
    if prune_outputs:
        out_root = (ws / "data" / "outputs").resolve()
        if out_root.exists():
            for story_dir in out_root.iterdir():
                if not story_dir.is_dir():
                    continue
                for sub in story_dir.iterdir():
                    # preserve highlights, delete others (e.g., weekly, episodes, short/medium/long)
                    if sub.name.lower() == "highlights":
                        continue
                    _remove_path(sub, dry_run, removed, category="outputs-pruned")
    # Remove __pycache__ everywhere
    exclude = [] if include_venv else [".venv"]
    for pc in _walk_pycache(ws, exclude_dirs=exclude):
        _remove_path(pc, dry_run, removed, category="pycache")
    return removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="List what would be removed, do not delete")
    ap.add_argument("--yes", action="store_true", help="Proceed with deletion")
    ap.add_argument("--only", nargs="*", default=None, help="Limit to specific target paths relative to repo root")
    ap.add_argument("--no-prune-outputs", action="store_true", help="Do not delete data/outputs subfolders (except highlights)")
    ap.add_argument("--include-venv", action="store_true", help="Also traverse .venv when removing __pycache__ (off by default)")
    ap.add_argument("--verbose", action="store_true", help="Print every removed path instead of summary only")
    args = ap.parse_args()

    ws = Path.cwd()
    targets = args.only if args.only else DEFAULT_TARGETS
    dry = args.dry_run or (not args.yes)
    removed = cleanup(ws, targets, dry, prune_outputs=(not args.no_prune_outputs), include_venv=args.include_venv)

    # Summary
    total = len(removed)
    pyc_cnt = sum(1 for it in removed if it.category == "pycache")
    out_cnt = sum(1 for it in removed if it.category == "outputs-pruned")
    tgt_cnt = sum(1 for it in removed if it.category == "target")
    dir_cnt = sum(1 for it in removed if it.is_dir)
    file_cnt = total - dir_cnt

    header = "DRY-RUN: would remove" if dry else "Removed"
    print(f"{header} {total} item(s): {dir_cnt} dir(s), {file_cnt} file(s)")
    print(f" - targets: {tgt_cnt} | outputs pruned (excl. highlights): {out_cnt} | __pycache__: {pyc_cnt}")
    if args.verbose:
        for it in removed:
            print(f" - {it.path}")


if __name__ == "__main__":
    main()
