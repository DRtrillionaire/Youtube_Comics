#!/usr/bin/env python3
"""
Auto-ingest watcher: monitors data/sources* for new items and ingests them
into data/panels/{story}/{kind} using ingest_sources.py.

- Watches:
  - data/sources/short
  - data/sources/medium
  - data/sources/long

- Accepts:
  - Folders of images
  - CBZ/ZIP archives
  - PDF (if pdf2image available)

- Each item should be placed under one of the above subfolders.
  The leaf name is used as the story name, with `_` replaced by spaces.
  Examples:
    data/sources/short/Final_Crisis.cbz -> story "Final Crisis", kind=short
    data/sources/medium/Watchmen/ -> story "Watchmen", kind=medium

State tracking:
  - data/status/ingest_queue.json: queue and last results
  - data/status/errors.log: error tail

Run:
  python -m scripts.ingest_watcher
"""
from __future__ import annotations
import json
import os
import time
from pathlib import Path
from typing import Dict, Optional, Any
import subprocess
from threading import Thread, Event

try:
    import importlib

    class _FallbackHandler:
        def __init__(self, *args, **kwargs):
            pass
        def on_created(self, event):
            pass
        def on_moved(self, event):
            pass

    def _load_watchdog():
        try:
            wd_obs = importlib.import_module("watchdog.observers")
            wd_evt = importlib.import_module("watchdog.events")
            return wd_obs.Observer, wd_evt.FileSystemEventHandler
        except Exception:
            return None, None

    ObserverClass: Any = None
    FileSystemEventHandlerClass: Any = None
    _obs, _evt = _load_watchdog()
    ObserverClass = _obs
    FileSystemEventHandlerClass = _evt
    BaseHandler = FileSystemEventHandlerClass or _FallbackHandler
except Exception:  # Provide stubs if watchdog isn't installed yet
    Observer = None  # type: ignore
    class FileSystemEventHandler:  # type: ignore
        pass

STATUS_DIR = Path.cwd() / "data" / "status"
SOURCES_DIR = Path.cwd() / "data" / "sources"
KINDS = ["short", "medium", "long"]


class IngestCore:
    def __init__(self, stop_event: Event):
        self.stop_event = stop_event
        STATUS_DIR.mkdir(parents=True, exist_ok=True)
        (Path.cwd() / "data" / "panels").mkdir(parents=True, exist_ok=True)
        self.queue_file = STATUS_DIR / "ingest_queue.json"
        if not self.queue_file.exists():
            self.queue_file.write_text(json.dumps({"queue": [], "history": []}, indent=2))

    def _load_queue(self) -> Dict:
        try:
            return json.loads(self.queue_file.read_text())
        except Exception:
            return {"queue": [], "history": []}

    def _save_queue(self, data: Dict):
        tmp = self.queue_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2))
        tmp.replace(self.queue_file)

    def _enqueue(self, story: str, kind: str, path: Path):
        q = self._load_queue()
        item = {
            "story": story,
            "kind": kind,
            "path": str(path),
            "ts": int(time.time()),
            "status": "pending",
        }
        q["queue"].append(item)
        self._save_queue(q)

    def handle_path(self, src_path: str):
        if self.stop_event.is_set():
            return
        p = Path(src_path)
        # Determine kind based on parent folder
        detected_kind: Optional[str] = None
        for k in KINDS:
            base = SOURCES_DIR / k
            try:
                p.relative_to(base)
                detected_kind = k
                break
            except Exception:
                continue
        if detected_kind is None:
            return
        if p.name.startswith("."):
            return
        if p.is_dir() or p.suffix.lower() in {".cbz", ".zip", ".pdf"}:
            story = p.stem if p.is_file() else p.name
            story = story.replace("_", " ")
            self._enqueue(story, detected_kind, p)

# Watchdog adapter handler, only if available
WDHandler = None
try:
    from watchdog.events import FileSystemEventHandler as _WDBase  # type: ignore
    class _WDHandler(_WDBase):  # type: ignore
        def __init__(self, core: IngestCore):
            super().__init__()
            self._core = core
        def on_created(self, event):
            self._core.handle_path(event.src_path)
        def on_moved(self, event):
            self._core.handle_path(getattr(event, 'dest_path', event.src_path))
    WDHandler = _WDHandler
except Exception:
    WDHandler = None


def worker(stop_event: Event, poll_interval: float = 1.0, max_attempts: int = 3):
    core = IngestCore(stop_event)
    while not stop_event.is_set():
        q = core._load_queue()
        changed = False
        new_q = []
        now = time.time()
        for item in q.get("queue", []):
            if stop_event.is_set():
                break
            # Only process when pending and ready (next_ts <= now)
            if item.get("status") != "pending" or float(item.get("next_ts", 0)) > now:
                new_q.append(item)
                continue
            # Run ingest
            story = item["story"]
            kind = item["kind"]
            raw_path = item.get("path")
            path = Path(raw_path) if (raw_path and isinstance(raw_path, str) and not raw_path.startswith("http")) else None
            cmd = ["python", "-m", "scripts.ingest_sources", "--story", story, "--kind", kind]
            if raw_path and isinstance(raw_path, str) and raw_path.startswith("http"):
                cmd += ["--url", raw_path]
            elif path:
                if path.is_dir():
                    cmd += ["--folder", str(path)]
                elif path.suffix.lower() in {".cbz", ".zip"}:
                    cmd += ["--cbz", str(path)]
                elif path.suffix.lower() == ".pdf":
                    cmd += ["--pdf", str(path)]
            # passthrough extra args if any (e.g., --split, --max)
            if isinstance(item.get("extra_args"), list):
                cmd += [str(x) for x in item["extra_args"]]
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, cwd=Path.cwd(), timeout=60*10)
                ok = res.returncode == 0
                item["status"] = "done" if ok else "error"
                item["stdout_tail"] = "\n".join(res.stdout.splitlines()[-40:])
                item["stderr_tail"] = "\n".join(res.stderr.splitlines()[-40:])
                item["attempts"] = int(item.get("attempts", 0)) + 1
            except subprocess.TimeoutExpired:
                item["status"] = "timeout"
                item["attempts"] = int(item.get("attempts", 0)) + 1
            except Exception as e:
                item["status"] = "error"
                item["stderr_tail"] = str(e)
                item["attempts"] = int(item.get("attempts", 0)) + 1
            # Decide requeue vs. archive
            if item["status"] in {"error", "timeout"} and int(item.get("attempts", 1)) < max_attempts:
                # backoff: 60s * 2^(attempts-1)
                delay = 60 * (2 ** (int(item["attempts"]) - 1))
                item["next_ts"] = now + delay
                item["status"] = "pending"
                new_q.append(item)
            else:
                q.setdefault("history", []).append(item)
                changed = True
        q["queue"] = new_q
        if changed:
            core._save_queue(q)
        time.sleep(poll_interval)


def start_background():
    stop_event = Event()
    # Ensure folders
    for k in KINDS:
        (SOURCES_DIR / k).mkdir(parents=True, exist_ok=True)
    if ObserverClass is None or WDHandler is None:
        raise SystemExit("watchdog is not installed. Please install dependencies from requirements.txt")
    observer = ObserverClass()
    core = IngestCore(stop_event)
    handler = WDHandler(core)  # type: ignore
    for k in KINDS:
        observer.schedule(handler, str(SOURCES_DIR / k), recursive=True)
    observer.start()

    t = Thread(target=worker, args=(stop_event,), daemon=True)
    t.start()

    return stop_event, observer, t


def main():
    stop_event, observer, t = start_background()
    print("Ingest watcher started. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        observer.stop()
        observer.join()


if __name__ == "__main__":
    main()
