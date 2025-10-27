#!/usr/bin/env python3
"""
Simple captions helper: convert text to SRT with rough timing.
Splits on sentences; distributes total duration based on words and WPM.
"""
from __future__ import annotations
import re
from pathlib import Path
from typing import Tuple

DEFAULT_WPM = 140.0


def _split_sentences(text: str) -> list[str]:
    # naive sentence split
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _format_ts(seconds: float) -> str:
    ms = int(round((seconds - int(seconds)) * 1000))
    s = int(seconds) % 60
    m = (int(seconds) // 60) % 60
    h = int(seconds) // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def text_to_srt(text: str, duration: float | None = None, wpm: float = DEFAULT_WPM) -> Tuple[str, float]:
    sentences = _split_sentences(text)
    if not sentences:
        return "", 0.0
    # total duration estimate if not provided
    if duration is None:
        words = max(1, len(text.split()))
        duration = (words / wpm) * 60.0
    # distribute time across sentences roughly by word count
    sent_words = [max(1, len(s.split())) for s in sentences]
    total_words = sum(sent_words)
    srt_lines = []
    t = 0.0
    for idx, (s, wc) in enumerate(zip(sentences, sent_words), start=1):
        seg = duration * (wc / total_words)
        start = t
        end = t + seg
        srt_lines.append(str(idx))
        srt_lines.append(f"{_format_ts(start)} --> { _format_ts(end)}")
        srt_lines.append(s)
        srt_lines.append("")
        t = end
    return "\n".join(srt_lines).strip(), float(duration)


def save_srt(text: str, out_path: str, duration: float | None = None) -> Tuple[Path, float]:
    srt_text, dur = text_to_srt(text, duration)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(srt_text, encoding="utf-8")
    return out, dur
