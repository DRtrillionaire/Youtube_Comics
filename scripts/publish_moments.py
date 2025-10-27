#!/usr/bin/env python3
"""
Publish rendered moments to YouTube (or save pending jobs if auth is unavailable).
- Reads data/outputs/<Story>/<kind>/moments/index.json
- Builds content pieces with titles/descriptions/tags/thumbnails
- Schedules uploads at a simple cadence or leaves unscheduled (private)

Usage examples:
  python -m scripts.publish_moments --story "Infinite Crisis" --kind short --daily 2 --start "2025-10-27T10:00:00"
  python -m scripts.publish_moments --story "Infinite Crisis" --kind short --now

Notes:
- When YouTube auth isn't configured, entries are saved to data/publish/pending/*.json
- Thumbnails from render_moments are used if present; otherwise the scheduler will attempt a frame grab
"""
from __future__ import annotations
import argparse
import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List

from scripts.youtube_scheduler import WeeklyYouTubeScheduler


def load_moments_index(ws: Path, story: str, kind: str) -> Dict[str, Any]:
    idx = ws / "data" / "outputs" / story.replace(" ", "_") / kind / "moments" / "index.json"
    if not idx.exists():
        raise SystemExit(f"No moments index found at {idx}. Run scripts.render_moments first.")
    return json.loads(idx.read_text())


def iter_items(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = data.get("items") or []
    # Filter to successful renders only
    return [it for it in items if it.get("ok") and it.get("mp4")]


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short", "medium"])  # focus on shorts/mediums
    # Scheduling options
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--now", action="store_true", help="Upload now as private (no schedule)")
    g.add_argument("--start", help="RFC3339 start datetime (e.g., 2025-10-27T10:00:00)")
    ap.add_argument("--daily", type=int, default=0, help="Videos per day to schedule (0 = don't schedule)")
    ap.add_argument("--interval-min", type=int, default=180, help="Minutes between videos when daily=0 and start provided")
    ap.add_argument("--limit", type=int, default=0, help="Only publish first N items")
    return ap.parse_args()


def schedule_times(now: datetime, count: int, start_iso: Optional[str], daily: int, interval_min: int) -> List[Optional[str]]:
    times: List[Optional[str]] = []
    if start_iso:
        try:
            base = datetime.fromisoformat(start_iso)
        except Exception:
            base = now
    else:
        base = now

    if daily > 0:
        # Spread items evenly each day (e.g., 2/day: 10:00 and 18:00 local)
        day_offsets = [0, 8, 12, 16, 20]  # candidate hour slots
        per_day = max(1, min(daily, len(day_offsets)))
        hour_slots = day_offsets[:per_day]
        day = 0
        slot_idx = 0
        for i in range(count):
            hour = hour_slots[slot_idx]
            dt = base.replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=day)
            times.append(dt.isoformat())
            slot_idx += 1
            if slot_idx >= per_day:
                slot_idx = 0
                day += 1
    else:
        # No daily cadence: either immediate or fixed interval from base
        for i in range(count):
            if start_iso is None:
                times.append(None)
            else:
                dt = base + timedelta(minutes=i * max(5, interval_min))
                times.append(dt.isoformat())
    return times


def build_content_piece(story: str, kind: str, item: Dict[str, Any], scheduled_iso: Optional[str]) -> Dict[str, Any]:
    # Use our generated metadata; scheduler will repackage for YouTube
    title = item.get("title") or f"{story} — {kind.title()} Moment {item.get('idx')}"
    description = item.get("description") or f"{story} {kind} moment"
    tags = item.get("tags") or []

    # filename used only for record naming; we also pass absolute video path separately
    mp4_val = item.get("mp4") or ""
    try:
        fn = Path(mp4_val).name if mp4_val else f"{story.replace(' ','_').lower()}_{kind}_moment_{item.get('idx','')}.mp4"
    except Exception:
        fn = f"{story.replace(' ','_').lower()}_{kind}_moment_{item.get('idx','')}.mp4"

    # hook = first line of description for extra SEO punch
    hook = description.splitlines()[0][:120] if description else title

    return {
        "type": kind,
        "title": title,
        "filename": fn,
        "beat_summary": story,
        "hook": hook,
        "scheduled_datetime": scheduled_iso,
        # For pending JSON visibility, include our metadata too
        "description": description,
        "tags": tags,
        # pass-through for downstreams/tools that might read this directly
        "thumbnail": item.get("thumbnail"),
        "moment_idx": item.get("idx"),
    }


def main():
    args = parse_args()
    ws = Path.cwd()
    story = args.story
    kind = args.kind

    data = load_moments_index(ws, story, kind)
    items = iter_items(data)
    if args.limit and args.limit > 0:
        items = items[:args.limit]

    scheduler = WeeklyYouTubeScheduler(ws)

    now = datetime.now()
    times = schedule_times(now, len(items), None if args.now else args.start, args.daily, args.interval_min)

    results: List[Dict[str, Any]] = []

    for item, sch in zip(items, times):
        video_path = Path(item["mp4"]).resolve()
        if not video_path.exists():
            results.append({"idx": item.get("idx"), "status": "skip", "reason": "video missing", "mp4": str(video_path)})
            continue
        content_piece = build_content_piece(story, kind, item, sch)
        # Use the scheduler's single upload path; it gracefully falls back to pending
        upload_res = asyncio.run(scheduler.upload_single_video(content_piece, video_path))
        results.append({
            "idx": item.get("idx"),
            "status": "uploaded" if upload_res.success else "pending",
            "video_id": upload_res.video_id,
            "video_url": upload_res.video_url,
            "scheduled": upload_res.scheduled_time,
            "error": upload_res.error_message,
            "mp4": str(video_path),
        })

    # Persist a small batch report
    out_dir = ws / "data" / "publish" / "logs"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    out = out_dir / f"publish_{story.replace(' ','_').lower()}_{kind}_{stamp}.json"
    out.write_text(json.dumps({
        "story": story,
        "kind": kind,
        "count": len(results),
        "results": results,
    }, indent=2))
    print(f"Publish summary written: {out}")


if __name__ == "__main__":
    main()
