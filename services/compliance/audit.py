"""Compliance Audit Log

Write append-only audit entries for sensitive actions (publish, delete, override).
Each entry includes a ref to a manifest/ssml where applicable for auditability.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, Any, Optional

AUDIT_PATH = Path.cwd() / "data" / "audit" / "log.jsonl"
AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)

def write_action(action: str, subject: str, refs: Optional[Dict[str, Any]] = None, actor: str = "system") -> None:
    rec = {
        "ts": int(time.time()),
        "action": action,
        "subject": subject,
        "actor": actor,
        "refs": refs or {},
    }
    with AUDIT_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
