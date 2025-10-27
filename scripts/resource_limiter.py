#!/usr/bin/env python3
"""
Lightweight resource limiter to prevent laptop overload.

- Controls concurrent ffmpeg invocations via a threading.Semaphore
- Provides a safe default for ffmpeg -threads to keep CPU usage modest

Usage:
  from scripts.resource_limiter import limiter, safe_ffmpeg_threads
  with limiter.ffmpeg():
      subprocess.run(["ffmpeg", "-threads", safe_ffmpeg_threads(), ...])
"""
from __future__ import annotations
import os
import threading
from contextlib import contextmanager


class _Limiter:
    def __init__(self, max_ffmpeg: int | None = None):
        # Allow override via env; default to 1 to be extra safe on laptops
        val = max_ffmpeg
        if val is None:
            try:
                val = int(os.environ.get("YTC_MAX_FFMPEG", "1"))
            except Exception:
                val = 1
        self._sem = threading.Semaphore(max(1, int(val)))

    @contextmanager
    def ffmpeg(self):
        self._sem.acquire()
        try:
            yield
        finally:
            self._sem.release()


def safe_ffmpeg_threads() -> str:
    """Return a conservative thread count for ffmpeg -threads.
    Can be overridden via env YTC_FFMPEG_THREADS.
    """
    try:
        v = int(os.environ.get("YTC_FFMPEG_THREADS", "2"))
        return str(max(1, v))
    except Exception:
        return "2"


# Global limiter instance
limiter = _Limiter()
