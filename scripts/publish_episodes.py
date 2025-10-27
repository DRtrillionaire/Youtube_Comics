#!/usr/bin/env python3
"""
Publish episodic renders to YouTube (or save pending jobs if auth is unavailable).
- Reads data/outputs/<Story>/<kind>/episodes/index.json
- Uses per-episode title/description/tags/thumbnail from the index
- Supports simple scheduling (now, start+daily cadence, or fixed intervals)
"""
from __future__ import annotations
import argparse
import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List

from scripts.youtube_scheduler import WeeklyYouTubeScheduler


def load_episode_index(ws: Path, story: str, kind: str) -> Dict[str, Any]:
    idx = ws / "data" / "outputs" / story.replace(" ", "_") / kind / "episodes" / "index.json"
    if not idx.exists():
        raise SystemExit(f"No episodes index found at {idx}. Run scripts.render_episodes first.")
    return json.loads(idx.read_text())


def iter_items(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = data.get("items") or []
    return [it for it in items if it.get("ok") and it.get("mp4")]


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short", "medium"])  # episodes target
    ap.add_argument("--playlist", help="YouTube playlist ID or title to add episodes to (pending metadata if unauthenticated)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--now", action="store_true", help="Upload now as private (no schedule)")
    g.add_argument("--start", help="RFC3339 start datetime (e.g., 2025-10-27T10:00:00)")
    ap.add_argument("--daily", type=int, default=0, help="Videos per day to schedule (0 = don't schedule)")
    ap.add_argument("--interval-min", type=int, default=180, help="Minutes between videos when daily=0 and start provided")
    ap.add_argument("--limit", type=int, default=0, help="Only publish first N episodes")
    return ap.parse_args()


def schedule_times(now: datetime, count: int, start_iso: Optional[str], daily: int, interval_min: int) -> List[Optional[str]]:
    times: List[Optional[str]] = []
    base = now
    if start_iso:
        try:
            base = datetime.fromisoformat(start_iso)
        except Exception:
            base = now
    if daily > 0:
        day_offsets = [9, 13, 18, 21]  # reasonable episode times
        per_day = max(1, min(daily, len(day_offsets)))
        slots = day_offsets[:per_day]
        d = 0
        sidx = 0
        for _ in range(count):
            hour = slots[sidx]
            dt = base.replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=d)
            times.append(dt.isoformat())
            sidx += 1
            if sidx >= per_day:
                sidx = 0
                d += 1
    else:
        for i in range(count):
            if start_iso is None:
                times.append(None)
            else:
                dt = base + timedelta(minutes=i * max(5, interval_min))
                times.append(dt.isoformat())
    return times


def build_content_piece(story: str, kind: str, item: Dict[str, Any], scheduled_iso: Optional[str], playlist: Optional[str]) -> Dict[str, Any]:
    title = item.get("title") or f"{story}: Episode {item.get('idx')}"
    description = item.get("description") or ""
    tags = item.get("tags") or []
    mp4_val = item.get("mp4") or ""
    try:
        fn = Path(mp4_val).name if mp4_val else f"{story.replace(' ','_').lower()}_{kind}_ep_{item.get('idx')}.mp4"
    except Exception:
        fn = f"{story.replace(' ','_').lower()}_{kind}_ep_{item.get('idx')}.mp4"
    hook = (description.splitlines()[0] if description else title)[:120]
    return {
        "type": kind,
        "title": title,
        "filename": fn,
        "beat_summary": story,
        "hook": hook,
        "scheduled_datetime": scheduled_iso,
        "description": description,
        "tags": tags,
        "thumbnail": item.get("thumbnail"),
        "episode_number": item.get("idx"),
        "playlist": playlist,
    }


def main():
    args = parse_args()
    ws = Path.cwd()
    story = args.story
    kind = args.kind

    data = load_episode_index(ws, story, kind)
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
        piece = build_content_piece(story, kind, item, sch, args.playlist)
        upload_res = asyncio.run(scheduler.upload_single_video(piece, video_path))
        results.append({
            "idx": item.get("idx"),
            "status": "uploaded" if upload_res.success else "pending",
            "video_id": upload_res.video_id,
            "video_url": upload_res.video_url,
            "scheduled": upload_res.scheduled_time,
            "error": upload_res.error_message,
            "mp4": str(video_path),
        })

    out_dir = ws / "data" / "publish" / "logs"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    out = out_dir / f"publish_{story.replace(' ','_').lower()}_{kind}_episodes_{stamp}.json"
    out.write_text(json.dumps({
        "story": story,
        "kind": kind,
        "count": len(results),
        "results": results,
    }, indent=2))
    print(f"Publish summary written: {out}")


if __name__ == "__main__":
    main()
