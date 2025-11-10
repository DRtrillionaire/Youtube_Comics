"""Analytics Tracker

Append-only JSONL tracker for key events.
Usage:
  from services.analytics.tracker import log_event
  log_event("highlight_selected", {"id": "hl_0001", "story": "Infinite Crisis"})
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, Any

LOG_PATH = Path.cwd() / "data" / "logs" / "events.jsonl"
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

def log_event(event_type: str, props: Dict[str, Any]) -> None:
    rec = {
        "ts": int(time.time()),
        "event": event_type,
        "props": props,
    }
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
