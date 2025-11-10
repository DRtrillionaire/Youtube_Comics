#!/usr/bin/env python3
"""Metrics API router
Provides aggregate operational metrics for dashboards.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Dict, Any

from fastapi import APIRouter
from services.publish.publish_queue import iter_queue

router = APIRouter(prefix="/api", tags=["metrics"])


def _safe_json(path: Path) -> Dict[str, Any]:
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return {}
    return {}

@router.get("/metrics")
async def metrics_root() -> Dict[str, Any]:
    ws = Path.cwd()
    q_items = iter_queue()
    queue_counts: Dict[str, int] = {}
    for it in q_items:
        k = f"{it.get('kind')}_{it.get('status')}"
        queue_counts[k] = queue_counts.get(k, 0) + 1
    # Highlight count
    highlights_path = ws / "data" / "story"
    highlight_total = 0
    for story_dir in highlights_path.iterdir() if highlights_path.exists() else []:
        hfile = story_dir / "highlights.json"
        if hfile.exists():
            try:
                data = json.loads(hfile.read_text())
                highlight_total += len(data.get("highlights", []))
            except Exception:
                pass
    # Episode total (rough scan)
    outputs = ws / "data" / "outputs"
    episode_total = len(list(outputs.rglob("episodes/*.mp4"))) if outputs.exists() else 0
    return {
        "success": True,
        "queue_counts": queue_counts,
        "highlight_total": highlight_total,
        "episode_total": episode_total,
    }

@router.get("/publish/queue/summary")
async def publish_queue_summary() -> Dict[str, Any]:
    items = iter_queue()
    summary: Dict[str, Dict[str, int]] = {}
    for it in items:
        kind = str(it.get("kind") or "unknown")
        status = str(it.get("status") or "unknown")
        if kind not in summary:
            summary[kind] = {}
        existing = summary[kind].get(status, 0)
        summary[kind][status] = existing + 1
    return {"success": True, "summary": summary}

if __name__ == "__main__":
    import uvicorn, fastapi
    app = fastapi.FastAPI()
    app.include_router(router)
    uvicorn.run(app, host="0.0.0.0", port=8200)
