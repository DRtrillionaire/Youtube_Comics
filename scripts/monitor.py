#!/usr/bin/env python3
"""
Background health monitor. Periodically writes data/status/health.json with:
- ffmpeg/ffprobe availability and versions
- counts of panels and outputs
- ingest queue stats (pending/error)
- disk usage and load average

Run standalone:
  python -m scripts.monitor

Or import start_background() from weekly_api startup.
"""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from threading import Thread, Event
from typing import Dict, Any

STATUS_DIR = Path.cwd() / "data" / "status"


def compute_health() -> Dict[str, Any]:
    ws = Path.cwd()
    STATUS_DIR.mkdir(parents=True, exist_ok=True)

    def cmd_ver(cmd: str) -> Dict[str, Any]:
        try:
            res = subprocess.run([cmd, "-version"], capture_output=True, text=True, timeout=10)
            ok = res.returncode == 0
            first = (res.stdout or res.stderr).splitlines()[0] if (res.stdout or res.stderr) else ""
            return {"ok": ok, "line": first}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    ffmpeg = cmd_ver("ffmpeg")
    ffprobe = cmd_ver("ffprobe")

    # Counts
    panels = len(list((ws / "data" / "panels").rglob("panel_*.png")))
    outputs = len(list((ws / "data" / "outputs").rglob("*.mp4")))

    # Ingest queue
    qfile = STATUS_DIR / "ingest_queue.json"
    queue = {"pending": 0, "errors": 0, "history": 0}
    if qfile.exists():
        try:
            q = json.loads(qfile.read_text())
            queue["pending"] = sum(1 for it in q.get("queue", []) if it.get("status") == "pending")
            queue["history"] = len(q.get("history", []))
            queue["errors"] = sum(1 for it in q.get("history", []) if it.get("status") in {"error", "timeout"})
        except Exception:
            pass

    # Disk and load
    try:
        du = shutil.disk_usage(str(ws))
        disk = {"total": du.total, "used": du.used, "free": du.free}
    except Exception:
        disk = {}
    try:
        load = os.getloadavg()
        loadavg = {"1m": load[0], "5m": load[1], "15m": load[2]}
    except Exception:
        loadavg = {}

    return {
        "timestamp": time.time(),
        "ffmpeg": ffmpeg,
        "ffprobe": ffprobe,
        "counts": {"panels": panels, "outputs": outputs},
        "ingest_queue": queue,
        "system": {"disk": disk, "loadavg": loadavg},
    }


def write_health():
    STATUS_DIR.mkdir(parents=True, exist_ok=True)
    data = compute_health()
    (STATUS_DIR / "health.json").write_text(json.dumps(data, indent=2))
    return data


def start_background(interval_seconds: int = 30):
    stop_event = Event()
    def loop():
        while not stop_event.is_set():
            try:
                write_health()
            except Exception:
                pass
            time.sleep(interval_seconds)
    t = Thread(target=loop, daemon=True)
    t.start()
    return stop_event, t


def main():
    stop, t = start_background(15)
    print("Health monitor running. Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop.set()


if __name__ == "__main__":
    main()
