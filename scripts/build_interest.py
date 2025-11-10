#!/usr/bin/env python3
"""
Build interest.json from OCR texts and optional research keywords.

Heuristic, spoiler-safe scoring:
- text density (non-space characters) → exposition interest
- keyword hits (from research keywords and OCR global topics) → story-relevance interest

Output: data/story/<Story>/interest.json
{
  "story": "...",
  "interest": [0..1 per panel],
  "keywords_used": ["..."],
  "count_panels": N,
  "source": "ocr+research" | "ocr-only"
}
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Set

from services.utils.io import ensure_dir


def _panel_texts(ocr_root: Path) -> List[str]:
    texts: List[str] = []
    if not ocr_root.exists():
        return texts
    pages = sorted([p for p in ocr_root.iterdir() if p.is_dir()])
    for page in pages:
        o = page / "ocr.json"
        if not o.exists():
            continue
        try:
            data = json.loads(o.read_text())
            panels = data.get("panels") or []
            panels = sorted(panels, key=lambda x: int(x.get("order", 0)))
            for it in panels:
                texts.append(str(it.get("text") or ""))
        except Exception:
            continue
    return texts


def _load_keywords(ws: Path, story: str) -> List[str]:
    # from research.json keywords + ocr topics global terms
    out: List[str] = []
    rj = ws / "data" / "story" / story.replace(" ", "_") / "research.json"
    if rj.exists():
        try:
            data = json.loads(rj.read_text())
            for k in data.get("keywords", []) or []:
                s = str(k).strip()
                if s:
                    out.append(s)
        except Exception:
            pass
    tj = ws / "data" / "ocr" / story.replace(" ", "_") / "topics.json"
    if tj.exists():
        try:
            data = json.loads(tj.read_text())
            for k in data.get("global", []) or []:
                s = str(k).strip()
                if s:
                    out.append(s)
        except Exception:
            pass
    # unique, lowercased
    uniq: List[str] = []
    seen: Set[str] = set()
    for w in out:
        lw = w.lower()
        if lw not in seen:
            uniq.append(w)
            seen.add(lw)
    return uniq[:20]


def _score(texts: List[str], keywords: List[str]) -> List[float]:
    if not texts:
        return []
    # Prepare
    kw = [k.lower() for k in keywords]
    # Character-based density
    lens = [sum(1 for ch in t if not ch.isspace()) for t in texts]
    max_len = max(1, max(lens))
    scores: List[float] = []
    for t, L in zip(texts, lens):
        dens = min(1.0, L / (0.5 * max_len + 1e-6))  # normalize vs max
        t_low = t.lower()
        hits = 0
        for k in kw[:10]:
            if k and k in t_low:
                hits += 1
        kw_score = min(1.0, hits / 2.0)
        s = 0.4 * dens + 0.6 * kw_score
        scores.append(round(float(min(1.0, max(0.0, s))), 3))
    return scores


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    args = ap.parse_args()
    ws = Path.cwd()
    ocr_root = ws / "data" / "ocr" / args.story.replace(" ", "_")
    texts = _panel_texts(ocr_root)
    kws = _load_keywords(ws, args.story)
    scores = _score(texts, kws)
    out = {
        "story": args.story,
        "interest": scores,
        "keywords_used": kws,
        "count_panels": len(scores),
        "source": "ocr+research" if kws else "ocr-only",
    }
    out_dir = ws / "data" / "story" / args.story.replace(" ", "_")
    ensure_dir(out_dir)
    (out_dir / "interest.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote interest: {out_dir / 'interest.json'} ({len(scores)} panels)")


if __name__ == "__main__":
    main()
