#!/usr/bin/env python3
"""Apply Schedule

Build a simple weekly schedule for queued publish items (highlights/episodes) and
update their scheduled timestamp in the publish queue.

Usage:
  python -m scripts.apply_schedule --kind highlight --per-day 3 --start "2025-11-10T09:00:00" --days 5

Notes:
- Only items with status=queued and no scheduled timestamp are considered.
- Spreads items across day slots: 09:00, 13:00, 17:00, 21:00 (truncated by per-day)
- Writes updated queue back to data/publish/queue.jsonl
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path
from typing import List

from services.publish.publish_queue import iter_queue, save_full

SLOTS = [9, 13, 17, 21]

def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="highlight", choices=["highlight","episode","moment"], help="Item kind to schedule")
    ap.add_argument("--per-day", type=int, default=2, help="Items per day (<=4)")
    ap.add_argument("--start", required=True, help="Start date ISO (e.g. 2025-11-10T09:00:00)")
    ap.add_argument("--days", type=int, default=7, help="Number of days to schedule")
    return ap.parse_args()


def main():
    args = parse_args()
    try:
        base = datetime.fromisoformat(args.start)
    except Exception:
        raise SystemExit("Invalid --start datetime format")
    per_day = max(1, min(args.per_day, len(SLOTS)))
    items = iter_queue()
    targets = [it for it in items if it.get("kind") == args.kind and it.get("status") == "queued" and not it.get("scheduled")]
    day = 0
    slot_idx = 0
    for it in targets:
        if day >= args.days:
            break
        hour = SLOTS[slot_idx]
        dt = base.replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=day)
        it["scheduled"] = dt.isoformat()
        slot_idx += 1
        if slot_idx >= per_day:
            slot_idx = 0
            day += 1
    # Persist
    save_full(items)
    print(f"Scheduled {len(targets)} {args.kind} items across {day+1} days")

if __name__ == "__main__":
    main()
