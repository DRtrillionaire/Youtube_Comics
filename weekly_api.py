#!/usr/bin/env python3
"""
Weekly Automation API
Simple FastAPI backend to connect UI with automation scripts
"""

import json
import asyncio
import subprocess
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

from fastapi import FastAPI, HTTPException
from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import uvicorn
from pathlib import Path
from api.highlights import router as highlights_router
from api.metrics import router as metrics_router
from services.publish.publish_queue import PublishItem, enqueue as enqueue_publish
from services.publish.publish_queue import filter_items as pq_filter
from services.analytics.tracker import log_event
from services.compliance.audit import write_action
from core.logging import configure_logging
from core.settings import get_settings
from services.quality.manifest_validation import validate_highlight_manifest
from services.quality.shorts_quality import gate as quality_gate

# Background services
try:
    from scripts.ingest_watcher import start_background as start_ingest
except Exception:
    start_ingest = None  # type: ignore
try:
    from scripts.monitor import start_background as start_monitor
except Exception:
    start_monitor = None  # type: ignore
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: initialize background services (monitor, ingest)
    if start_monitor:
        try:
            app.state.monitor_stop, app.state.monitor_thread = start_monitor(20)
        except Exception:
            pass
    if start_ingest:
        try:
            app.state.ingest_stop, app.state.ingest_observer, app.state.ingest_thread = start_ingest()
        except SystemExit:
            pass
        except Exception:
            pass
    yield
    # Shutdown: tear down background services
    try:
        if getattr(app.state, "monitor_stop", None):
            app.state.monitor_stop.set()
    except Exception:
        pass
    try:
        if getattr(app.state, "ingest_stop", None):
            app.state.ingest_stop.set()
            if getattr(app.state, "ingest_observer", None):
                app.state.ingest_observer.stop()
                app.state.ingest_observer.join()
    except Exception:
        pass

app = FastAPI(title="Weekly Automation API", version="1.0.0", lifespan=lifespan)

# Configure logging
configure_logging()
settings = get_settings()

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/ui", StaticFiles(directory="ui"), name="ui")
app.mount("/data", StaticFiles(directory="data"), name="data")
# Include sub-routers
app.include_router(highlights_router)
app.include_router(metrics_router)

class StoryRequest(BaseModel):
    story: str
class IngestEnqueueRequest(BaseModel):
    story: str
    kind: str  # short|medium|long
    path: Optional[str] = None  # local path or URL
    split: Optional[str] = None  # none|vertical|horizontal
    max: Optional[int] = None
    start: Optional[int] = None
    end: Optional[int] = None
 
class StoryKindRequest(BaseModel):
    story: str
    kind: str  # short|medium
    target_sec: Optional[float] = None
    limit: Optional[int] = None


class APIResponse(BaseModel):
    success: bool
    message: str
    data: Optional[dict] = None

@app.get("/")
async def root():
    """Redirect to weekly UI"""
    return FileResponse("ui/weekly.html")

@app.get("/api/health")
async def get_health():
    idx = Path.cwd() / "data" / "status" / "health.json"
    if idx.exists():
        try:
            return {"success": True, "message": "health", "data": json.loads(idx.read_text())}
        except Exception:
            pass
    # compute on demand
    try:
        from scripts.monitor import compute_health
        return {"success": True, "message": "health", "data": compute_health()}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.get("/api/ingest/status")
async def get_ingest_status():
    idx = Path.cwd() / "data" / "status" / "ingest_queue.json"
    if idx.exists():
        try:
            return {"success": True, "message": "ingest_queue", "data": json.loads(idx.read_text())}
        except Exception:
            pass
    return {"success": True, "message": "ingest_queue", "data": {"queue": [], "history": []}}

def _load_ingest_queue() -> dict:
    idx = Path.cwd() / "data" / "status" / "ingest_queue.json"
    if idx.exists():
        try:
            return json.loads(idx.read_text())
        except Exception:
            pass
    return {"queue": [], "history": []}

def _save_ingest_queue(data: dict) -> None:
    STATUS = Path.cwd() / "data" / "status"
    STATUS.mkdir(parents=True, exist_ok=True)
    tmp = STATUS / "ingest_queue.tmp"
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(STATUS / "ingest_queue.json")

@app.post("/api/ingest/enqueue")
async def enqueue_ingest(req: IngestEnqueueRequest):
    k = req.kind.lower().strip()
    if k not in {"short","medium","long"}:
        raise HTTPException(status_code=400, detail="kind must be short|medium|long")
    q = _load_ingest_queue()
    extra_args = []
    if req.split in {"none","vertical","horizontal"}:
        extra_args += ["--split", req.split]
    if isinstance(req.max, int) and req.max > 0:
        extra_args += ["--max", str(req.max)]
    if isinstance(req.start, int) and req.start > 0:
        extra_args += ["--start", str(req.start)]
    if isinstance(req.end, int) and req.end > 0:
        extra_args += ["--end", str(req.end)]
    item = {
        "story": req.story,
        "kind": k,
        "path": req.path,
        "ts": int(datetime.now().timestamp()),
        "status": "pending",
        "attempts": 0,
        "next_ts": 0,
        "extra_args": extra_args,
    }
    q.setdefault("queue", []).append(item)
    _save_ingest_queue(q)
    return {"success": True, "message": "enqueued", "data": item}

@app.get("/weekly")
async def weekly_ui():
    """Serve weekly automation UI"""
    return FileResponse("ui/weekly.html")

## Removed legacy endpoints for medium/long workflows and external scheduling to simplify to shorts/highlights only.

@app.get("/api/status")
async def get_status():
    """Get current automation status"""
    
    try:
        status = {
            "plans_available": len(list((Path.cwd() / "data" / "plans").glob("*.json"))),
            "videos_created": len(list((Path.cwd() / "data" / "outputs" / "weekly").rglob("*.mp4"))),
            "uploads_pending": len(list((Path.cwd() / "data" / "publish" / "pending").glob("*.json"))),
            "uploads_completed": len(list((Path.cwd() / "data" / "publish" / "completed").glob("*.json"))),
            "last_activity": datetime.now().isoformat()
        }
        
        return {
            "success": True,
            "message": "Status retrieved",
            "data": status
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

## Removed story analysis/plan/render/publish/review endpoints for simplification.

@app.get("/api/logs")
async def get_logs():
    """Get recent automation logs"""
    
    try:
        # This would read from actual log files in a real implementation
        logs = [
            {"timestamp": datetime.now().isoformat(), "level": "info", "message": "YouTube upload system available"},
            {"timestamp": datetime.now().isoformat(), "level": "info", "message": "Weekly automation ready"},
            {"timestamp": datetime.now().isoformat(), "level": "warning", "message": "Waiting for story input..."}
        ]
        
        return {
            "success": True,
            "message": "Logs retrieved",
            "data": {"logs": logs}
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/library")
async def get_library_index():
    """Return the generated library index or a minimal scan if missing."""
    try:
        idx = Path.cwd() / "data" / "library" / "index.json"
        if idx.exists():
            return {
                "success": True,
                "message": "Library index",
                "data": json.loads(idx.read_text())
            }
        # Minimal scan
        base = Path.cwd() / "data" / "outputs"
        items = []
        for story_dir in base.iterdir() if base.exists() else []:
            for kind_dir in story_dir.iterdir():
                mp4 = kind_dir / "final.mp4"
                if mp4.exists():
                    items.append({
                        "story": story_dir.name.replace("_", " "),
                        "kind": kind_dir.name,
                        "mp4": str(mp4)
                    })
        return {"success": True, "message": "Scanned library", "data": {"generated": items}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class HighlightQueueRequest(BaseModel):
    story: str
    id: str
    variant: str | None = None

@app.post("/api/highlights/queue")
async def api_highlight_queue(req: HighlightQueueRequest, force: bool | None = False):
    """Queue a rendered highlight variant for publishing (DRY_RUN safe)."""
    story = req.story
    hid = req.id
    var = req.variant or "9x16"
    ws = Path.cwd()
    base = ws / "data" / "outputs" / story.replace(" ", "_") / "highlights" / hid
    manifest = base / f"{var}.manifest.json"
    mp4 = base / f"{var}.mp4"
    if not manifest.exists() or not mp4.exists():
        raise HTTPException(status_code=404, detail=f"Missing render for {hid} {var}")
    # Quality/manifest validation before enqueue (unless forced)
    if not force:
        ok, problems = validate_highlight_manifest(manifest, var)
        if not ok:
            raise HTTPException(status_code=422, detail={"message": "manifest validation failed", "problems": problems})
        allowed, report = quality_gate(manifest)
        if not allowed:
            return {"success": False, "message": "quality gate failed", "data": report.to_dict()}
    item = PublishItem(id=hid, story=story, kind="highlight", mp4=str(mp4.resolve()), manifest=str(manifest.resolve()), variant=var)
    enqueue_publish(item)
    log_event("highlight_queued", {"id": hid, "story": story, "variant": var})
    write_action("queue", subject=f"highlight:{hid}", refs={"manifest": str(manifest), "mp4": str(mp4)})
    return {"success": True, "message": "queued", "data": {"id": hid, "variant": var}}

class PublishQueueQuery(BaseModel):
    story: str | None = None
    kind: str | None = None
    status: str | None = None

@app.get("/api/publish/queue")
async def api_publish_queue(story: str | None = None, kind: str | None = None, status: str | None = None):
    items = pq_filter(kind=kind, status=status)
    if story:
        low = story.lower()
        items = [i for i in items if i.get("story"," ").lower() == low]
    return {"success": True, "count": len(items), "items": items}

if __name__ == "__main__":
    print("🚀 Starting Weekly Automation API...")
    print("📱 UI available at: http://localhost:8000/weekly")
    print("📋 API docs at: http://localhost:8000/docs")
    
    uvicorn.run(
        "weekly_api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )