"""Structured logging setup (optional JSON logs).
Uses standard logging with a simple JSON formatter when JSON_LOGS=1.
"""
from __future__ import annotations
import json
import logging
import os
from typing import Any, Dict

from .settings import get_settings

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:  # type: ignore[override]
        base: Dict[str, Any] = {
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        if record.exc_info:
            base["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(base, ensure_ascii=False)

def configure_logging() -> None:
    cfg = get_settings()
    root = logging.getLogger()
    level = getattr(logging, (cfg.log_level or "INFO").upper(), logging.INFO)
    root.setLevel(level)
    for h in list(root.handlers):
        root.removeHandler(h)
    handler = logging.StreamHandler()
    if cfg.json_logs:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
    root.addHandler(handler)
