#!/usr/bin/env python3
"""
Simple captions helper: convert text to SRT with rough timing.
Splits on sentences; distributes total duration based on words and WPM.
"""
from __future__ import annotations
import re
from pathlib import Path
from typing import Tuple, List

DEFAULT_WPM = 140.0
MIN_SEG = 1.0
MAX_SEG = 6.0
MAX_CHARS_LINE = 34


def _smooth_durations(durs: List[float], total: float) -> List[float]:
    """Merge very short segments into neighbors and renormalize to total.
    Ensures each segment is at least MIN_SEG and at most MAX_SEG where possible.
    """
    if not durs:
        return durs
    # Merge segments below MIN_SEG into previous when possible otherwise next
    i = 0
    work = durs[:]
    while i < len(work):
        if work[i] < MIN_SEG and len(work) > 1:
            if i > 0:
                work[i-1] += work[i]
                work.pop(i)
                i = max(0, i-1)
                continue
            else:
                work[1] += work[0]
                work.pop(0)
                i = 0
                continue
        i += 1
    # Cap overly long segments and re-spread remainder
    over = [max(0.0, v - MAX_SEG) for v in work]
    surplus = sum(over)
    if surplus > 0:
        # clamp
        work = [min(MAX_SEG, v) for v in work]
        # re-distribute surplus proportionally to segments below MAX_SEG
        room = [MAX_SEG - v for v in work]
        cap = sum(room) or 1.0
        add = [surplus * (r / cap) for r in room]
        work = [v + a for v, a in zip(work, add)]
    # Normalize to total
    k = total / max(1e-6, sum(work))
    return [v * k for v in work]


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
    # initial durations proportional to words
    durs = [duration * (wc / total_words) for wc in sent_words]
    durs = _smooth_durations(durs, duration)

    srt_lines = []
    t = 0.0
    for idx, (s, seg) in enumerate(zip(sentences, durs), start=1):
        start = t
        end = t + seg
        # reflow long lines into max two lines with MAX_CHARS_LINE
        words = s.split()
        lines: List[str] = []
        cur = ""
        for w in words:
            trial = (cur + " " + w).strip()
            if len(trial) <= MAX_CHARS_LINE:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) > 2:
            lines = lines[:2]
            lines[-1] += "..."
        srt_lines.append(str(idx))
        srt_lines.append(f"{_format_ts(start)} --> { _format_ts(end)}")
        srt_lines.append("\n".join(lines))
        srt_lines.append("")
        t = end
    return "\n".join(srt_lines).strip(), float(duration)


def save_srt(text: str, out_path: str, duration: float | None = None) -> Tuple[Path, float]:
    srt_text, dur = text_to_srt(text, duration)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(srt_text, encoding="utf-8")
    return out, dur
