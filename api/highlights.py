#!/usr/bin/env python3
"""
Highlights API
Provides endpoints to list and retrieve cinematic highlight windows for a story.

GET /api/highlights?story=Infinite%20Crisis
GET /api/highlights/{hid}?story=Infinite%20Crisis

Reads data/story/<Story>/highlights.json produced by scripts.build_highlights.
Designed for lightweight curation UI consumption (filtering by character/keyword).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api", tags=["highlights"])


def _story_dir(ws: Path, story: str) -> Path:
    return ws / "data" / "story" / story.replace(" ", "_")


def _load_highlights(ws: Path, story: str) -> Dict[str, Any]:
    p = _story_dir(ws, story) / "highlights.json"
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"Highlights not found for story '{story}'. Build them first.")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed reading highlights: {e}")


@router.get("/highlights")
async def list_highlights(
    story: str = Query(..., description="Story name as used in build_highlights"),
    limit: int = Query(0, ge=0, description="Optional max items"),
    character: Optional[str] = Query(None, description="Filter to highlights containing character (case-insensitive substring)"),
    keyword: Optional[str] = Query(None, description="Filter to highlights containing keyword (case-insensitive substring)"),
) -> Dict[str, Any]:
    ws = Path.cwd()
    data = _load_highlights(ws, story)
    items = data.get("highlights", [])
    if character:
        cl = character.lower()
        items = [h for h in items if any(cl in str(c).lower() for c in h.get("characters", []))]
    if keyword:
        kl = keyword.lower()
        items = [h for h in items if any(kl in str(k).lower() for k in h.get("keywords", []))]
    if limit and limit > 0:
        items = items[:limit]
    return {"success": True, "story": story, "count": len(items), "items": items}


@router.get("/highlights/{hid}")
async def get_highlight(hid: str, story: str = Query(...)) -> Dict[str, Any]:
    ws = Path.cwd()
    data = _load_highlights(ws, story)
    items = data.get("highlights", [])
    for h in items:
        if h.get("id") == hid:
            return {"success": True, "story": story, "item": h}
    raise HTTPException(status_code=404, detail=f"Highlight '{hid}' not found for story '{story}'")


# Integration helper: mount this router inside an existing FastAPI app
# from api.highlights import router as highlights_router
# app.include_router(highlights_router)
if __name__ == "__main__":
    # Minimal dev server for quick manual testing
    import uvicorn
    from fastapi import FastAPI

    app = FastAPI(title="Highlights API")
    app.include_router(router)
    uvicorn.run(app, host="0.0.0.0", port=8100, reload=True)
