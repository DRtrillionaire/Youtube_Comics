"""YouTube DRY-RUN Adapter

This is a dry-run uploader that simulates a YouTube publish by writing
pending JSON entries compatible with WeeklyYouTubeScheduler. Replace
with real API calls when OAuth is configured.
"""
from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

@dataclass
class DryRunResult:
    success: bool
    video_id: Optional[str]
    video_url: Optional[str]
    scheduled_time: Optional[str]
    error_message: Optional[str]


def dry_run_publish(content: Dict[str, Any], video_path: Path) -> DryRunResult:
    base = Path.cwd() / "data" / "publish" / "pending"
    base.mkdir(parents=True, exist_ok=True)
    # Assign a pseudo id
    vid = f"dry_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    out = base / f"{vid}.json"
    payload = {
        "title": content.get("title"),
        "description": content.get("description"),
        "tags": content.get("tags", []),
        "video_path": str(video_path.resolve()),
        "scheduled": content.get("scheduled_datetime"),
        "status": "pending",
        "platform": "youtube",
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return DryRunResult(True, vid, None, content.get("scheduled_datetime"), None)
