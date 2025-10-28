#!/usr/bin/env python3
"""
Local TTS synthesis with robust fallbacks aimed at production quality.
Order: edge-tts (neural, if available) -> pyttsx3 (system voices) -> ffmpeg 440Hz tone (duration guess).
Accepts optional prosody controls and voice selection.
Returns dict: {"path": out_path, "seconds": float} and always creates an MP3 when possible.
"""
from __future__ import annotations
import os
import math
import tempfile
import subprocess
from pathlib import Path
from typing import Dict, Optional

DEFAULT_WPM = 140.0


def _estimate_seconds(text: str, wpm: float = DEFAULT_WPM) -> float:
    words = max(1, len(text.strip().split()))
    return (words / wpm) * 60.0


def _ffmpeg_convert_to_mp3(src_path: Path, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-i", str(src_path),
        "-ar", "44100", "-ac", "2", "-b:a", "192k",
        str(out_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def _ffmpeg_tone(out_path: Path, seconds: float) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.5, float(seconds))
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}",
        "-ar", "44100", "-ac", "2", "-b:a", "192k",
        str(out_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def synthesize_tts(
    text: str,
    out_path: str,
    voice: Optional[str] = None,
    rate: Optional[str] = None,   # e.g., "+0%", "-10%", "+5%"
    pitch: Optional[str] = None,  # e.g., "+0st", "-2st"
    style: Optional[str] = None   # edge-tts speaking style if supported
) -> Dict[str, float | str]:
    out = Path(out_path)
    seconds = _estimate_seconds(text)

    # Prefer edge-tts (neural voices, SSML support)
    try:
        import edge_tts  # type: ignore
        import asyncio
        # Don't call asyncio.run() if we're already inside an event loop (e.g., FastAPI)
        running_loop = None
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None
        if running_loop is None:
            async def _edge_run():
                v = voice or "en-US-GuyNeural"
                kwargs = {}
                if rate:
                    kwargs["rate"] = rate
                if pitch:
                    kwargs["pitch"] = pitch
                communicate = edge_tts.Communicate(text, voice=v, **kwargs)
                with tempfile.TemporaryDirectory() as td:
                    tmp = Path(td) / "tts.mp3"
                    await communicate.save(str(tmp))
                    _ffmpeg_convert_to_mp3(tmp, out)
            asyncio.run(_edge_run())
            return {"path": str(out), "seconds": float(seconds)}
        # If already in an event loop, prefer CLI fallback to avoid nested loops
        else:
            raise RuntimeError("edge-tts async path inside running loop; use CLI fallback")
    except Exception:
        # CLI fallback for edge-tts (works in any context)
        try:
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td) / "tts.mp3"
                cmd = ["edge-tts"]
                if voice:
                    cmd += ["--voice", voice]
                if rate:
                    cmd += ["--rate", rate]
                if pitch:
                    cmd += ["--pitch", pitch]
                cmd += ["--text", text, "--write-media", str(tmp)]
                subprocess.run(cmd, check=True, capture_output=True)
                _ffmpeg_convert_to_mp3(tmp, out)
                return {"path": str(out), "seconds": float(seconds)}
        except Exception:
            pass

    # Fallback: pyttsx3 (offline, choose best available voice)
    try:
        import pyttsx3  # type: ignore
        engine = pyttsx3.init()
        # Try to select a human-like macOS voice when available
        try:
            desired = voice
            if not desired:
                # Prefer Alex (male) for serious tone; else Samantha (female)
                desired_list = ["Alex", "Samantha", "Victoria", "Moira", "Daniel"]
            else:
                desired_list = [desired]
            vprop = engine.getProperty('voices')
            try:
                voices = list(vprop) if isinstance(vprop, (list, tuple)) else []
            except Exception:
                voices = []
            chosen_id = None
            for cand in desired_list:
                for v in voices:
                    name = getattr(v, 'name', '') or ''
                    vid = getattr(v, 'id', '') or ''
                    if cand.lower() in name.lower() or cand.lower() in vid.lower():
                        chosen_id = v.id
                        break
                if chosen_id:
                    break
            if chosen_id:
                engine.setProperty('voice', chosen_id)
            # Adjust rate: pyttsx3 uses integer words per minute approx
            if rate:
                try:
                    # convert percentage like -10% to absolute delta
                    base_val = engine.getProperty('rate') or 200
                    try:
                        base = int(base_val) if isinstance(base_val, (int, float, str)) else 200
                    except Exception:
                        base = 200
                    if rate.endswith('%'):
                        pct = float(rate[:-1])
                        engine.setProperty('rate', int(base * (1.0 + pct/100.0)))
                    else:
                        engine.setProperty('rate', base)
                except Exception:
                    pass
            engine.setProperty('volume', 1.0)
        except Exception:
            pass
        # If text is SSML, strip tags for pyttsx3 which doesn't support SSML
        speak_text = text
        if speak_text.strip().startswith("<speak"):
            try:
                import re as _re
                speak_text = _re.sub(r"<[^>]+>", " ", speak_text)
            except Exception:
                speak_text = text
        with tempfile.TemporaryDirectory() as td:
            aiff = Path(td) / "tts.aiff"
            engine.save_to_file(speak_text, str(aiff))
            engine.runAndWait()
            _ffmpeg_convert_to_mp3(aiff, out)
        return {"path": str(out), "seconds": float(seconds)}
    except Exception:
        pass

    # Last resort: tone of estimated duration
    try:
        _ffmpeg_tone(out, seconds)
        return {"path": str(out), "seconds": float(seconds)}
    except Exception:
        # If ffmpeg missing, create an empty file to avoid stalling
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"")
        return {"path": str(out), "seconds": 0.0}
