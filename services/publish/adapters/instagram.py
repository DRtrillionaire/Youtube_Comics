"""Instagram DRY-RUN Adapter
Writes a pending JSON entry; replace with Graph API calls later.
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
    post_id: Optional[str]
    url: Optional[str]
    scheduled_time: Optional[str]
    error_message: Optional[str]


def dry_run_publish(content: Dict[str, Any], video_path: Path) -> DryRunResult:
    base = Path.cwd() / "data" / "publish" / "pending"
    base.mkdir(parents=True, exist_ok=True)
    pid = f"ig_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    out = base / f"{pid}.json"
    payload = {
        "caption": content.get("description"),
        "tags": content.get("tags", []),
        "video_path": str(video_path.resolve()),
        "scheduled": content.get("scheduled_datetime"),
        "status": "pending",
        "platform": "instagram",
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return DryRunResult(True, pid, None, content.get("scheduled_datetime"), None)
