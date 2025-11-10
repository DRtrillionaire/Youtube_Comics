"""Simple publish queue worker (dry-run).

Processes queued items and marks them as 'published' for demo purposes.
Later, integrate real platform adapters and per-platform logic.
"""
from __future__ import annotations
from pathlib import Path
from typing import Optional
import time

from .publish_queue import iter_queue, save_full


def process_once(kind: Optional[str] = None) -> int:
    items = iter_queue()
    changed = 0
    for it in items:
        if it.get("status") != "queued":
            continue
        if kind and it.get("kind") != kind:
            continue
        # Simulate work
        it["status"] = "published"
        it["platform"] = (it.get("platform") or "youtube")
        changed += 1
    if changed:
        save_full(items)
    return changed


def main_loop(interval: float = 5.0, kind: Optional[str] = None) -> None:
    while True:
        n = process_once(kind)
        time.sleep(interval if n == 0 else 0.5)

if __name__ == "__main__":
    main_loop()
