#!/usr/bin/env python3
"""
Quality Reviewer: Evaluate rendered episodes for human-viewer sanity and pass/fail.

- Inputs: Reads data/outputs/<Story>/<kind>/episodes/index.json and per-episode manifests
  to assess narration quality, basic timing, artifacts presence, and repetition.
- Optional LLM review: If AI is enabled (configs/ai.yaml or env) and an API/local model
  is configured, ask the model for a human-perspective sanity check. Falls back to
  deterministic heuristics when offline.
- Outputs: Writes review.json with per-episode results and prints a concise summary.

Usage:
  python -m scripts.quality_review --story "Infinite Crisis" --kind short --limit 2
  # Optional strict mode (non-zero exit on any fail):
  python -m scripts.quality_review --story "Infinite Crisis" --kind short --require-pass
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from services.utils.io import read_yaml
from services.nlp.llm_narration import AINarrator, AISettings


def _ffprobe_duration(path: Path) -> Optional[float]:
    if not path.exists():
        return None
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return float(res.stdout.strip())
    except Exception:
        return None


def _read_json(p: Path) -> Optional[Dict[str, Any]]:
    try:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def _load_banlist() -> List[str]:
    cfg = Path("configs/narration.yaml")
    if cfg.exists():
        try:
            data = read_yaml(cfg) or {}
            b = data.get("banned") or []
            return [str(x).strip().lower() for x in b if str(x).strip()]
        except Exception:
            return []
    return [
        "tension builds",
        "rising stakes",
        "we move through",
        "the camera",
    ]


def _text_stats(text: str) -> Dict[str, Any]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    words = re.findall(r"\b\w+\b", text.lower())
    wcount = len(words)
    # simple repetition: most common bigram count / unique
    bigrams = [" ".join(words[i:i+2]) for i in range(len(words)-1)]
    trigram = [" ".join(words[i:i+3]) for i in range(len(words)-2)]
    from collections import Counter
    bc = Counter(bigrams)
    tc = Counter(trigram)
    top_bi = bc.most_common(1)[0] if bc else ("", 0)
    top_tri = tc.most_common(1)[0] if tc else ("", 0)
    return {
        "lines": len(lines),
        "words": wcount,
        "top_bigram": top_bi,
        "top_trigram": top_tri,
    }


def _heuristic_review(kind: str, idx: int, arc: str, duration: Optional[float],
                      panel_count: int, narration: str, banned: List[str]) -> Dict[str, Any]:
    reasons: List[str] = []
    recs: List[str] = []
    passed = True
    # Duration sanity for shorts/mediums
    if kind == "short":
        # Aim 12–20s; allow 10–30 as soft window
        if duration is None:
            passed = False
            reasons.append("missing duration")
            recs.append("Verify ffmpeg/ffprobe available and mp4 rendered correctly.")
        else:
            if not (10.0 <= duration <= 30.0):
                passed = False
                reasons.append(f"duration {duration:.2f}s outside 10–30s for short")
                recs.append("Reduce or increase per-panel durations via OCR pacing or target seconds in planner.")
    else:
        # Medium: rough 45–120s target window
        if duration is None or not (30.0 <= duration <= 180.0):
            passed = False
            reasons.append("duration outside expected window for medium")
            recs.append("Adjust target seconds or chunking in planner for medium episodes.")

    # Panels must be >0
    if panel_count <= 0:
        passed = False
        reasons.append("no panels rendered")
        recs.append("Check manifests and panel paths; re-run segmentation or fix plan bounds.")

    # Ep 1 should not start with "Previously"
    norm = narration.strip().lower()
    if idx == 1 and norm.startswith("last time"):
        passed = False
        reasons.append("episode 1 starts with 'Previously' style opener")
        recs.append("Use opener/premise for ep1 via episodic_narrator. Avoid 'Previously'.")

    # Ep >1 may include a brief 'Previously'
    if idx > 1 and ("previously" not in norm and "last time" not in norm):
        # soft suggestion only; not fail
        recs.append("Consider a brief 'Previously...' line for continuity.")

    # Banlist checks
    hits = [b for b in banned if b and b in norm]
    if hits:
        passed = False
        reasons.append(f"banned phrasing found: {', '.join(sorted(set(hits)))}")
        recs.append("Revise narration; ensure banlist enforcement and diversify phrasing in narration.yaml.")

    # Repetition check
    stats = _text_stats(narration)
    if stats["top_bigram"][1] >= 4 or stats["top_trigram"][1] >= 3:
        passed = False
        reasons.append("repetitive phrasing detected")
        recs.append("Trim repeated clauses and vary beat lines; use synonym pools in narration.yaml.")
    elif stats["top_bigram"][1] >= 3 or stats["top_trigram"][1] >= 2:
        reasons.append("noticeable repeated phrasing")
        recs.append("Consider adjusting beat templates or narration pools to diversify wording.")

    severity = "pass" if passed else ("fail")
    return {
        "llm_used": False,
        "pass": passed,
        "severity": severity,
        "reasons": reasons,
        "recommendations": recs,
        "stats": stats,
    }


def _llm_review(story: str, kind: str, idx: int, arc: str, duration: Optional[float],
                panel_count: int, narration: str, banned: List[str], ai: AINarrator) -> Optional[Dict[str, Any]]:
    if not ai.enabled():
        return None
    d = duration if duration is not None else -1.0
    # Trim narration to keep prompt compact
    narr_trim = narration.strip()
    if len(narr_trim) > 1500:
        narr_trim = narr_trim[:1500] + "..."
    # Ask for a strict JSON output
    guidelines = (
        "Judge as a human viewer of a motion-comic short. Criteria: \n"
        "- Clear, natural voiceover that avoids clichés and camera talk\n"
        "- Brief 'Previously' only for episodes after ep1; opener/premise for ep1\n"
        "- Duration appropriate for kind (short≈12–20s; medium≈45–120s)\n"
        "- No obvious repetition; avoid banned phrases: " + ", ".join(banned) + "\n"
        "- Narration aligns with a coherent arc label\n"
        "Output strict JSON with keys: pass:boolean, severity:string, reasons:string[], recommendations:string[]"
    )
    prompt = (
        f"Story: {story}\nKind: {kind}\nEpisode: {idx}\nArc: {arc}\nDurationSeconds: {d:.2f}\n"
        f"PanelCount: {panel_count}\nNarration:\n---\n{narr_trim}\n---\n\n{guidelines}"
    )
    # Override system prompt to make the model a reviewer
    s = ai.settings
    custom = AISettings(
        enabled=s.enabled,
        provider=s.provider,
        model=s.model,
        temperature=0.3,
        max_tokens=220,
        system=(
            "You are a strict but fair quality reviewer for short-form motion-comic videos. "
            "Be concise, concrete, and only return JSON."
        ),
    )
    reviewer = AINarrator(custom)
    txt = reviewer.generate(prompt)
    if not txt:
        return None
    # Attempt to parse JSON from the model
    try:
        # Some models may wrap JSON; find first { ... }
        m = re.search(r"\{[\s\S]*\}", txt)
        obj = json.loads(m.group(0) if m else txt)
        obj["llm_used"] = True
        return obj
    except Exception:
        return None


def review_episode(item: Dict[str, Any], banned: List[str], ai: AINarrator) -> Dict[str, Any]:
    mp4 = Path(item.get("mp4") or "")
    duration = _ffprobe_duration(mp4)
    idx = int(item.get("idx", 0))
    # Pull rich context from manifest
    manifest: Dict[str, Any] | None = None
    ssml = item.get("ssml")
    manifest_path = mp4.with_suffix(".manifest.json")
    if manifest_path.exists():
        manifest = _read_json(manifest_path)
    if not manifest:
        manifest = {}
    story = manifest.get("story") if manifest else None
    kind = manifest.get("kind") if manifest else None
    ep = manifest.get("episode") if manifest else {}
    arc = str(ep.get("arc") or "Story")
    panels = manifest.get("panels") or []
    narration = manifest.get("narration") or ""
    if not narration and ssml:
        try:
            narration = Path(ssml).read_text(encoding="utf-8")
        except Exception:
            narration = ""
    # Run LLM review first (if enabled), else heuristics
    llm_res = _llm_review(story or "", kind or "short", idx, arc, duration, len(panels), narration, banned, ai)
    if llm_res:
        base = {
            "episode": idx,
            "mp4": str(mp4),
            "duration": duration,
            "arc": arc,
            "panels": len(panels),
        }
        return {**base, **llm_res}
    # Fallback
    h = _heuristic_review(kind or "short", idx, arc, duration, len(panels), narration, banned)
    return {
        "episode": idx,
        "mp4": str(mp4),
        "duration": duration,
        "arc": arc,
        "panels": len(panels),
        **h,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short", "medium"])  # matches renderer kinds
    ap.add_argument("--limit", type=int, default=0, help="Only review first N episodes")
    ap.add_argument("--require-pass", action="store_true", help="Exit non-zero if any episode fails")
    args = ap.parse_args()

    ws = Path.cwd()
    out_dir = ws / "data" / "outputs" / args.story.replace(" ", "_") / args.kind / "episodes"
    index_path = out_dir / "index.json"
    index = _read_json(index_path)
    if not index or not (index.get("items")):
        raise SystemExit(f"No episodes found at {index_path}. Render episodes before reviewing.")

    items: List[Dict[str, Any]] = index["items"]
    if args.limit and args.limit > 0:
        items = items[: args.limit]
    banned = _load_banlist()

    # Initialize AI reviewer (reuses provider/model and caching infra)
    ai = AINarrator(AISettings.from_config())

    results: List[Dict[str, Any]] = []
    for it in items:
        results.append(review_episode(it, banned, ai))

    # Aggregate
    failures = [r for r in results if not r.get("pass")]
    summary = {
        "story": args.story,
        "kind": args.kind,
        "reviewed": len(results),
        "passed": len(results) - len(failures),
        "failed": len(failures),
    }
    review_path = out_dir / "review.json"
    review_path.write_text(json.dumps({"summary": summary, "results": results}, indent=2), encoding="utf-8")

    # Print concise summary and most important reasons for any failures
    print(json.dumps(summary, indent=2))
    for r in failures:
        ep = r.get("episode")
        reasons = r.get("reasons") or []
        print(f"FAIL ep {ep}: " + ("; ".join(reasons[:3]) if reasons else "no reasons reported"))

    if args.require_pass and failures:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
