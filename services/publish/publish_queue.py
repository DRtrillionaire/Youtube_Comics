"""Publish Queue

Lightweight queue for highlight/episode assets prior to platform upload.
Persists to data/publish/queue.jsonl for auditability.

Each entry minimal schema:
{
  "id": "hl_0001",           # highlight or episode id
  "story": "Infinite Crisis",
  "kind": "highlight",       # highlight|episode|moment
  "variant": "9x16",         # optional for highlights
  "mp4": "absolute/path.mp4",
  "manifest": "absolute/path/to/manifest.json",
  "scheduled": null,          # ISO timestamp or null
  "status": "queued",        # queued|published|error
  "platform": null,           # youtube|instagram|tiktok after publish
  "created_ts": 1731139200    # unix epoch
}
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Optional, Dict, Any

QUEUE_PATH = Path.cwd() / "data" / "publish" / "queue.jsonl"
QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)

@dataclass
class PublishItem:
    id: str
    story: str
    kind: str
    mp4: str
    manifest: Optional[str] = None
    variant: Optional[str] = None
    scheduled: Optional[str] = None
    status: str = "queued"
    platform: Optional[str] = None
    created_ts: int = int(time.time())

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


def enqueue(item: PublishItem) -> None:
    with QUEUE_PATH.open("a", encoding="utf-8") as f:
        f.write(item.to_json() + "\n")


def iter_queue() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not QUEUE_PATH.exists():
        return out
    for line in QUEUE_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


def save_full(items: List[Dict[str, Any]]) -> None:
    tmp = QUEUE_PATH.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it) + "\n")
    tmp.replace(QUEUE_PATH)


def update_status(id: str, variant: Optional[str], platform: str, status: str) -> bool:
    items = iter_queue()
    changed = False
    for it in items:
        if it.get("id") == id and (variant is None or it.get("variant") == variant):
            it["platform"] = platform
            it["status"] = status
            changed = True
    if changed:
        save_full(items)
    return changed


def filter_items(kind: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
    items = iter_queue()
    if kind:
        items = [i for i in items if i.get("kind") == kind]
    if status:
        items = [i for i in items if i.get("status") == status]
    return items

if __name__ == "__main__":
    # Simple manual smoke test
    itm = PublishItem(id="hl_test", story="Demo", kind="highlight", mp4="/abs/path/demo.mp4")
    enqueue(itm)
    print("Queue size", len(iter_queue()))
