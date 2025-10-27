#!/usr/bin/env python3
"""
Optional forced alignment for captions using aeneas if available.
Falls back gracefully when aeneas is not installed.

API:
  align_srt(text: str, audio_path: str, out_srt: str, lang: str='eng') -> tuple[str|None, float]
Returns (srt_path_or_none, seconds_estimate)
"""
from __future__ import annotations
from pathlib import Path
from typing import Tuple, Optional
import tempfile


def align_srt(text: str, audio_path: str, out_srt: str, lang: str = 'eng') -> Tuple[Optional[str], float]:
    ap = Path(audio_path)
    if not ap.exists():
        return None, 0.0
    try:
        # Try to import aeneas
        from aeneas.executetask import ExecuteTask  # type: ignore
        from aeneas.task import Task  # type: ignore
    except Exception:
        return None, 0.0

    # Write text to a temp file
    with tempfile.TemporaryDirectory() as td:
        txt = Path(td) / "script.txt"
        txt.write_text(text)
        cfg = f"task_language={lang}|is_text_type=plain|os_task_file_format=srt"
        task = Task(config_string=cfg)
        task.audio_file_path = str(ap)
        task.text_file_path = str(txt)
        outp = Path(out_srt)
        outp.parent.mkdir(parents=True, exist_ok=True)
        task.sync_map_file_path = str(outp)
        try:
            ExecuteTask(task).execute()
            return str(outp), 0.0
        except Exception:
            return None, 0.0
