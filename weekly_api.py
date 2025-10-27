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
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import uvicorn
from pathlib import Path

# Background services
try:
    from scripts.ingest_watcher import start_background as start_ingest
except Exception:
    start_ingest = None  # type: ignore
try:
    from scripts.monitor import start_background as start_monitor
except Exception:
    start_monitor = None  # type: ignore
app = FastAPI(title="Weekly Automation API", version="1.0.0")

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
# Serve data (outputs, thumbnails, etc.) for the browser
app.mount("/data", StaticFiles(directory="data"), name="data")

class StoryRequest(BaseModel):
    story: str

class DemoRenderRequest(BaseModel):
    story: str
    kind: str  # "short" | "medium" | "long"
    voice: str | None = None
    rate: str | None = None
    pitch: str | None = None
    style: str | None = None

class WeekPlanRequest(BaseModel):
    plan: dict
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
    # scheduling (for publish)
    now: Optional[bool] = None
    start: Optional[str] = None
    daily: Optional[int] = None
    interval_min: Optional[int] = None


class APIResponse(BaseModel):
    success: bool
    message: str
    data: Optional[dict] = None

@app.get("/")
async def root():
    """Redirect to weekly UI"""
    return FileResponse("ui/weekly.html")
@app.on_event("startup")
async def _start_background_services():
    # Start health monitor
    if start_monitor:
        try:
            app.state.monitor_stop, app.state.monitor_thread = start_monitor(20)
        except Exception:
            pass
    # Start ingest watcher (requires watchdog)
    if start_ingest:
        try:
            app.state.ingest_stop, app.state.ingest_observer, app.state.ingest_thread = start_ingest()
        except SystemExit:
            # watchdog not installed; ignore to keep API running
            pass
        except Exception:
            pass

@app.on_event("shutdown")
async def _stop_background_services():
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

@app.post("/api/generate-week-plan")
async def generate_week_plan(request: StoryRequest):
    """Generate weekly content plan for storyline"""
    
    try:
        # Run weekly planner script
        cmd = ["python", "scripts/weekly_planner.py", request.story]
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=Path.cwd())
        
        if result.returncode != 0:
            raise HTTPException(status_code=500, detail=f"Planner failed: {result.stderr}")
        
        # Find the generated plan file
        plans_dir = Path.cwd() / "data" / "plans"
        plan_files = list(plans_dir.glob("*.json"))
        
        if not plan_files:
            raise HTTPException(status_code=404, detail="No plan file generated")
        
        # Get the latest plan file
        latest_plan = max(plan_files, key=lambda p: p.stat().st_mtime)
        
        with open(latest_plan) as f:
            plan_data = json.load(f)
        
        return {
            "success": True,
            "message": f"Week plan generated for {request.story}",
            "data": {
                "plan": plan_data,
                "plan_file": str(latest_plan),
                "total_videos": len(plan_data.get("pieces", [])),
                "week_start": plan_data.get("week_start"),
                "story": plan_data.get("story")
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/create-videos")
async def create_videos(request: WeekPlanRequest):
    """Create all videos for the week plan"""
    
    try:
        plan_data = request.plan.get("data", {}).get("plan", {})
        
        # Run script generator
        cmd = ["python", "scripts/script_generator.py"]
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=Path.cwd())
        
        if result.returncode != 0:
            raise HTTPException(status_code=500, detail=f"Script generation failed: {result.stderr}")
        
        # Run video assembler for each piece
        pieces = plan_data.get("pieces", [])
        videos_created = 0
        
        for piece in pieces:
            try:
                # Create individual video
                cmd = ["python", "scripts/video_assembler.py", "--piece", json.dumps(piece)]
                result = subprocess.run(cmd, capture_output=True, text=True, cwd=Path.cwd())
                
                if result.returncode == 0:
                    videos_created += 1
                
            except Exception as e:
                print(f"Failed to create video for {piece.get('filename', 'unknown')}: {e}")
                continue
        
        return {
            "success": True,
            "message": f"Created {videos_created}/{len(pieces)} videos",
            "data": {
                "videos_created": videos_created,
                "total_videos": len(pieces),
                "success_rate": f"{(videos_created/len(pieces)*100):.1f}%" if pieces else "0%"
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/demo/render")
async def demo_render(req: DemoRenderRequest):
    """One-off demo: script -> tts -> captions -> assemble, returns evidence JSON."""
    from scripts.script_generator import ScriptGenerator
    from scripts.tts_local import synthesize_tts
    from scripts.captions import save_srt
    # Optional forced alignment (aeneas). If unavailable, we silently skip.
    try:
        from scripts.captions_align import align_srt  # type: ignore
    except Exception:
        align_srt = None  # type: ignore
    from scripts.video_assembler import WeeklyVideoAssembler

    story = req.story.strip()
    kind = req.kind.strip().lower()
    if kind not in {"short","medium","long"}:
        raise HTTPException(status_code=400, detail="kind must be short|medium|long")

    ws = Path.cwd()
    gen = ScriptGenerator(ws)
    # We'll still generate a base script for metadata, but narration will be scene-specific
    beat = f"{story}: key beats and visual storytelling analysis"
    hook = f"{story} — the moment everything changes."
    cliff = "More in our next deep dive."
    script = gen.generate_commentary_script(beat_summary=beat, hook=hook, cliffhanger=cliff, content_type=kind)
    base_name = f"{story.replace(' ','_').lower()}_{kind}"
    script_json = gen.save_script(script, base_name)

    # TTS path and captions path
    audio_path = ws / "data" / "audio" / f"{base_name}.mp3"
    cap_path = ws / "data" / "captions" / f"{base_name}.srt"

    # Scene-specific narration
    from scripts.video_assembler import WeeklyVideoAssembler
    asm = WeeklyVideoAssembler(ws)
    # decide duration targets and panel targets consistent with assembler
    duration = 50.0 if kind == "short" else (6*60.0 if kind == "medium" else 2*60.0)
    min_panels = 5 if kind == "short" else (18 if kind == "medium" else 24)
    # Select panels up front so we can write narration that matches the visuals
    selected_panels = asm.select_panels(story, kind, script.title, beat, min_panels)
    try:
        from scripts.scene_narrator import describe_panels  # type: ignore
        script_text = describe_panels(selected_panels, story, kind)
    except Exception:
        # Fallback to the generic script if narrator fails
        script_text = "\n\n".join(seg.text for seg in script.segments)
    # Choose voice profile based on story if not provided
    v = req.voice
    rate = req.rate
    pitch = req.pitch
    style = req.style
    low_story = story.lower()
    if not v:
        if any(k in low_story for k in ["crisis", "darkseid", "apokolips", "watchmen"]):
            v = "en-US-GuyNeural"  # deeper tone
            rate = rate or "-10%"
            pitch = pitch or "-2st"
            style = style or "narration-professional"
        else:
            v = "en-US-AriaNeural"
            rate = rate or "-5%"
            style = style or "narration-relaxed"
    # Synthesize TTS (edge-tts -> pyttsx3 -> tone)
    tts_info = synthesize_tts(script_text, str(audio_path), voice=v, rate=rate, pitch=pitch, style=style)
    # Save SRT roughly matching duration
    from math import isfinite
    dur_hint = tts_info.get("seconds", 0.0)
    if not isinstance(dur_hint, (int,float)) or not isfinite(float(dur_hint)) or float(dur_hint) <= 0:
        dur_hint = script.total_duration
    cap_file, cap_dur = save_srt(script_text, str(cap_path), float(dur_hint))
    # Try forced alignment if available and audio exists
    if audio_path.exists() and align_srt:
        try:
            aligned, _ = align_srt(script_text, str(audio_path), str(cap_path))  # type: ignore
            if aligned:
                cap_file = Path(aligned)
        except Exception:
            # If alignment fails, continue with heuristic SRT
            pass

    # Render rolling-panels video
    title = script.title
    # Render using the selected panels directly so visuals match the narration
    spec = asm.video_specs["short" if kind == "short" else ("medium" if kind == "medium" else "long")]
    out_dir = ws / "data" / "outputs" / story.replace(" ", "_") / kind
    out_dir.mkdir(parents=True, exist_ok=True)
    final_mp4 = out_dir / "final.mp4"
    ok, ffmpeg_tail = asm.render_from_panels(selected_panels, spec, duration, Path(cap_path) if cap_path and Path(cap_path).exists() else None, audio_path if audio_path.exists() else None, final_mp4)
    if not ok:
        # Fallback: previous path
        final_mp4, ffmpeg_tail = asm.render_one_demo(story, kind, title, beat, script_text, Path(cap_path) if cap_path else None, audio_path if audio_path.exists() else None)

    # Evidence helpers
    def ffprobe_info(p: Path):
        if not p or not p.exists():
            return {"exists": False}
        try:
            res = subprocess.run([
                "ffprobe","-hide_banner","-v","error","-print_format","json","-show_streams","-show_format",str(p)
            ], capture_output=True, text=True, check=True)
            info = json.loads(res.stdout)
            fmt = info.get("format", {})
            streams = info.get("streams", [])
            v = next((s for s in streams if s.get("codec_type")=="video"), {})
            return {
                "exists": True,
                "duration": float(fmt.get("duration")) if fmt.get("duration") else None,
                "size_bytes": int(fmt.get("size")) if fmt.get("size") else p.stat().st_size,
                "width": v.get("width"),
                "height": v.get("height"),
            }
        except Exception as e:
            return {"exists": True, "error": str(e), "size_bytes": p.stat().st_size}

    # Build evidence JSON and also print required proofs to stdout
    script_preview = "\n".join(script_text.splitlines()[:5])
    audio_info = ffprobe_info(audio_path)
    video_info = ffprobe_info(final_mp4) if final_mp4 else {"exists": False}

    print("SCRIPT (first 5 lines):")
    print(script_preview)
    if audio_info.get("exists"):
        print(f"MP3: {audio_path.resolve()}  size={audio_info.get('size_bytes')} bytes")
        print(f"MP3 duration: {audio_info.get('duration')} s")
    if final_mp4 and video_info.get("exists"):
        print(f"MP4: {final_mp4.resolve()}  size={video_info.get('size_bytes')} bytes")
        print(f"MP4 duration: {video_info.get('duration')} s  resolution: {video_info.get('width')}x{video_info.get('height')}")
        print("FFMPEG (last 20 lines):")
        print(ffmpeg_tail)

    return {
        "success": True if (final_mp4 and Path(final_mp4).exists()) else False,
        "message": f"Rendered {kind} for {story}",
        "data": {
            "story": story,
            "kind": kind,
            "script": {"path": str(script_json.resolve()), "preview_first5": script_preview, "mode": "scene-specific"},
            "srt": {"path": str(cap_file.resolve()) if cap_file else None, "seconds": cap_dur},
            "mp3": {"path": str(audio_path.resolve()), **audio_info},
            "mp4": {"path": str(final_mp4.resolve()) if final_mp4 else None, **video_info},
            "ffmpeg_tail": ffmpeg_tail,
        },
    }

@app.post("/api/schedule-uploads")
async def schedule_uploads(request: WeekPlanRequest):
    """Schedule YouTube uploads for all videos"""
    
    try:
        # Run YouTube scheduler
        cmd = ["python", "scripts/youtube_scheduler.py"]
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=Path.cwd())
        
        if result.returncode != 0:
            raise HTTPException(status_code=500, detail=f"Upload scheduling failed: {result.stderr}")
        
        # Find the generated CSV report
        csv_dir = Path.cwd() / "data" / "publish"
        csv_files = list(csv_dir.glob("*.csv"))
        
        if not csv_files:
            raise HTTPException(status_code=404, detail="No upload report generated")
        
        # Get the latest CSV file
        latest_csv = max(csv_files, key=lambda p: p.stat().st_mtime)
        
        # Parse CSV to get upload results
        import csv
        uploads = []
        
        with open(latest_csv) as f:
            reader = csv.DictReader(f)
            uploads = list(reader)
        
        # Count statuses
        uploaded_count = sum(1 for u in uploads if u.get("status") == "uploaded")
        pending_count = sum(1 for u in uploads if u.get("status") == "pending")
        failed_count = sum(1 for u in uploads if u.get("status") == "failed")
        
        return {
            "success": True,
            "message": f"Upload scheduling complete: {uploaded_count} uploaded, {pending_count} pending",
            "data": {
                "uploads": uploads,
                "csv_file": str(latest_csv),
                "uploaded_count": uploaded_count,
                "pending_count": pending_count,
                "failed_count": failed_count,
                "total_count": len(uploads)
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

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

@app.post("/api/story/analyze")
async def api_story_analyze(req: StoryKindRequest):
    """Run story analyzer for arcs/characters/reading-times."""
    try:
        cmd = ["python", "-m", "scripts.story_analyzer", "--story", req.story, "--kind", req.kind]
        res = subprocess.run(cmd, capture_output=True, text=True, cwd=Path.cwd())
        if res.returncode != 0:
            raise HTTPException(status_code=500, detail=res.stderr)
        out = Path.cwd() / "data" / "story" / req.story.replace(" ", "_") / "analysis.json"
        return {"success": True, "message": "analyzed", "data": {"analysis": str(out)}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/story/plan")
async def api_story_plan(req: StoryKindRequest):
    """Build episodic plan aligned to arcs."""
    try:
        target = str(req.target_sec or (90.0 if req.kind == "short" else 6*60.0))
        cmd = ["python", "-m", "scripts.arc_planner", "--story", req.story, "--kind", req.kind, "--target", target]
        res = subprocess.run(cmd, capture_output=True, text=True, cwd=Path.cwd())
        if res.returncode != 0:
            raise HTTPException(status_code=500, detail=res.stderr)
        out = Path.cwd() / "data" / "arc" / req.story.replace(" ", "_") / req.kind / "plan.json"
        return {"success": True, "message": "planned", "data": {"plan": str(out)}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/story/render-episodes")
async def api_story_render(req: StoryKindRequest):
    """Render cohesive episodes with readability pacing."""
    try:
        args = ["python", "-m", "scripts.render_episodes", "--story", req.story, "--kind", req.kind]
        if isinstance(req.limit, int) and req.limit > 0:
            args += ["--limit", str(req.limit)]
        # Encourage readable pacing via environment toggles
        env = dict(**{})
        env.update({"YTC_STYLE": "dramatic", "YTC_PAN": "smart", "YTC_READABLE": "1", "YTC_FAST": "1"})
        res = subprocess.run(args, capture_output=True, text=True, cwd=Path.cwd(), env={**env, **{}})
        if res.returncode != 0:
            raise HTTPException(status_code=500, detail=res.stderr)
        out_dir = Path.cwd() / "data" / "outputs" / req.story.replace(" ", "_") / req.kind / "episodes"
        return {"success": True, "message": "rendered", "data": {"dir": str(out_dir)}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/story/publish-episodes")
async def api_story_publish(req: StoryKindRequest):
    """Queue episodes for upload (or save pending when auth missing)."""
    try:
        args = ["python", "-m", "scripts.publish_episodes", "--story", req.story, "--kind", req.kind]
        if req.now:
            args += ["--now"]
        if req.start:
            args += ["--start", req.start]
        if isinstance(req.daily, int) and req.daily > 0:
            args += ["--daily", str(req.daily)]
        if isinstance(req.interval_min, int) and req.interval_min > 0:
            args += ["--interval-min", str(req.interval_min)]
        if isinstance(req.limit, int) and req.limit > 0:
            args += ["--limit", str(req.limit)]
        res = subprocess.run(args, capture_output=True, text=True, cwd=Path.cwd())
        if res.returncode != 0:
            raise HTTPException(status_code=500, detail=res.stderr)
        return {"success": True, "message": "publish queued", "data": {}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/review/build")
async def api_review_build(req: StoryKindRequest):
    """Build a review kit (HTML) for episodes or moments to collect notes before upload."""
    try:
        source = "episodes"  # can extend to moments on demand
        args = ["python", "-m", "scripts.review_kit", "--story", req.story, "--kind", req.kind, "--source", source, "--tag", "draft"]
        if isinstance(req.limit, int) and req.limit > 0:
            args += ["--limit", str(req.limit)]
        res = subprocess.run(args, capture_output=True, text=True, cwd=Path.cwd())
        if res.returncode != 0:
            raise HTTPException(status_code=500, detail=res.stderr)
        out_dir = Path.cwd() / "data" / "review" / req.story.replace(" ", "_") / req.kind / "draft"
        return {"success": True, "message": "review kit ready", "data": {"path": str(out_dir / "index.html"), "url": f"/data/review/{req.story.replace(' ','_')}/{req.kind}/draft/index.html"}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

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