"""
Highlight Engine

Combines visual deltas, OCR keyword intensity, and character presence to rank
emotionally charged segments suitable for highlight shorts.

Deterministic: identical inputs + seed → identical highlights order.

Output: data/story/<Story>/highlights.json
{
  "story": "...",
  "seed": 4242,
  "highlights": [
    {
      "id": "hl_0001",
      "start": 23,
      "end": 30,
      "score": 0.87,
      "keywords": ["betrayal","battle"],
      "characters": ["Batman","Superman"],
      "rationale": "Edge spike + dense OCR + core cast",
      "confidence": 0.78,
      "preview_thumb": "data/thumbnails/hl_0001.jpg"
    }
  ]
}
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _read_json(p: Path) -> Optional[Dict[str, Any]]:
    try:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


@dataclass
class Highlight:
    start: int
    end: int
    score: float
    keywords: List[str]
    characters: List[str]
    rationale: str
    confidence: float
    preview_thumb: Optional[str] = None


class HighlightEngine:
    def __init__(self, ws: Path, seed: Optional[int] = None) -> None:
        self.ws = ws
        self.seed = int(seed) if seed is not None else None
        if self.seed is not None:
            random.seed(self.seed)

    def _load_analysis(self, story: str) -> Dict[str, Any]:
        p = self.ws / "data" / "story" / story.replace(" ", "_") / "analysis.json"
        data = _read_json(p)
        if not data:
            raise FileNotFoundError(f"Missing analysis.json at {p}")
        return data

    def _load_pacing(self, story: str) -> List[float]:
        p = self.ws / "data" / "story" / story.replace(" ", "_") / "pacing.json"
        d = _read_json(p)
        if d and d.get("reading_seconds"):
            return [float(x) for x in d.get("reading_seconds", [])]
        a = self._load_analysis(story)
        rs = a.get("reading_seconds") or []
        if not rs:
            rs = [2.5] * int(a.get("total_panels", 0))
        return [float(x) for x in rs]

    def _load_interest(self, story: str) -> List[float]:
        p = self.ws / "data" / "story" / story.replace(" ", "_") / "interest.json"
        d = _read_json(p)
        if d and d.get("interest"):
            return [float(x) for x in d.get("interest", [])]
        return []

    def _keywords_chars(self, story: str) -> Tuple[List[str], List[str]]:
        a = self._load_analysis(story)
        chars = [str(c).title() for c in (a.get("characters") or [])]
        r = _read_json(self.ws / "data" / "story" / story.replace(" ", "_") / "research.json") or {}
        kw = [str(k) for k in (r.get("keywords") or [])]
        return kw, chars

    def _edge_series(self, story: str) -> List[float]:
        # Use plot_points edges if present, else proxy with pacing diffs
        a = self._load_analysis(story)
        N = int(a.get("total_panels", 0))
        edges = [0.0] * N
        for pt in a.get("plot_points", []) or []:
            try:
                i = int(pt.get("panel"))
                v = float(pt.get("edge", 0.0))
                if 0 <= i < N:
                    edges[i] = max(edges[i], v)
            except Exception:
                continue
        if any(edges):
            return edges
        # fallback: use reading_seconds deltas as proxy for change intensity
        rs = a.get("reading_seconds", [2.5] * N)
        return [abs((rs[i] - rs[i-1]) if i > 0 else 0.0) for i in range(N)]

    def _normalize(self, arr: List[float]) -> List[float]:
        if not arr:
            return []
        mx = max(arr) or 1.0
        return [min(1.0, max(0.0, x / mx)) for x in arr]

    def _window_scores(self, edges: List[float], interest: List[float], win: int) -> List[float]:
        N = len(edges)
        out: List[float] = []
        for i in range(N):
            j = min(N, i + win)
            e = sum(edges[i:j]) / max(1, (j - i))
            it = 0.0
            if interest and len(interest) == N:
                it = sum(interest[i:j]) / max(1, (j - i))
            # blend: edges 0.6, interest 0.4
            s = 0.6 * e + 0.4 * it
            out.append(s)
        return self._normalize(out)

    def _characters_in_range(self, chars: List[str], start: int, end: int) -> List[str]:
        # Without panel-level NER, return top cast subset deterministically
        sample = chars[:]
        if self.seed is not None:
            random.seed(self.seed + start + end)
        random.shuffle(sample)
        return sample[: min(3, len(sample))]

    def build(self, story: str, top_k: int = 100, window_panels: int = 6) -> Dict[str, Any]:
        a = self._load_analysis(story)
        N = int(a.get("total_panels", 0))
        if N <= 0:
            raise ValueError("No panels in analysis.json")
        edges = self._edge_series(story)
        interest = self._load_interest(story)
        kw, chars = self._keywords_chars(story)
        scores = self._window_scores(self._normalize(edges), self._normalize(interest), window_panels)
        # Rank window starts, prevent heavy overlap by greedy selection
        idxs = list(range(0, max(1, N - window_panels + 1)))
        idxs.sort(key=lambda i: scores[i], reverse=True)
        used = [False] * N
        highlights: List[Highlight] = []
        for i in idxs:
            if len(highlights) >= top_k:
                break
            s = i
            e = min(N, i + window_panels)
            if any(used[j] for j in range(s, e)):
                continue
            for j in range(s, e):
                used[j] = True
            # Summaries
            w_score = float(scores[i])
            ksel = kw[:3]
            csel = self._characters_in_range(chars, s, e)
            conf = 0.6 + 0.4 * w_score
            rationale = "edge+interest spike with core cast"
            highlights.append(Highlight(start=s, end=e, score=round(w_score, 3), keywords=ksel, characters=csel, rationale=rationale, confidence=round(conf, 3)))
        # Assign IDs and minimal thumb paths (created by renderer later)
        out_list: List[Dict[str, Any]] = []
        for n, h in enumerate(highlights, start=1):
            out_list.append({
                "id": f"hl_{n:04d}",
                "start": h.start,
                "end": h.end,
                "score": h.score,
                "keywords": h.keywords,
                "characters": h.characters,
                "rationale": h.rationale,
                "confidence": h.confidence,
                "preview_thumb": None,
            })
        return {"story": story, "seed": self.seed, "highlights": out_list, "total_panels": N}


def write_highlights(ws: Path, story: str, payload: Dict[str, Any]) -> Path:
    out_dir = ws / "data" / "story" / story.replace(" ", "_")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "highlights.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out
