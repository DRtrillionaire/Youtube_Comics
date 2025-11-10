#!/usr/bin/env python3
"""
Arc planner: converts a story analysis into sequential episodes with continuity.
- Uses reading-time estimates to pack contiguous panels into episodes near a target duration
- Aligns episode boundaries with coarse arcs when possible

Outputs plan: data/arc/<Story>/<kind>/plan.json
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Dict, Any, List, Tuple
import os


def load_analysis(ws: Path, story: str, kind: str) -> Dict[str, Any]:
    p = ws / "data" / "story" / story.replace(" ", "_") / "analysis.json"
    if not p.exists():
        raise SystemExit(f"Missing analysis at {p}; run scripts.story_analyzer first.")
    return json.loads(p.read_text())


def load_pacing(ws: Path, story: str) -> Dict[str, Any] | None:
    p = ws / "data" / "story" / story.replace(" ", "_") / "pacing.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def load_research(ws: Path, story: str) -> Dict[str, Any] | None:
    p = ws / "data" / "story" / story.replace(" ", "_") / "research.json"
    if not p.exists():
        return None


def load_interest(ws: Path, story: str) -> List[float] | None:
    p = ws / "data" / "story" / story.replace(" ", "_") / "interest.json"
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text())
        arr = data.get("interest") or []
        return [float(x) for x in arr]
    except Exception:
        return None
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def _chunk_from_tone(tone_list: List[str]) -> int:
    """Derive a suggested panels-per-short from research tone.
    Keep changes small and safe: 5–7 range.
    """
    tones = [t.lower() for t in (tone_list or [])]
    if any(t in tones for t in ["bold", "heroic", "fast", "action"]):
        return 5
    if any(t in tones for t in ["measured", "mysterious", "quiet"]):
        return 7
    return 6


def build_episodes_by_time(analysis: Dict[str, Any], target_sec: float, max_eps: int | None = None) -> Dict[str, Any]:
    N = int(analysis.get("total_panels", 0))
    read = analysis.get("reading_seconds", [])
    arcs = analysis.get("arcs", [])
    # Fallbacks
    if not read or len(read) != N:
        read = [2.5] * N

    episodes: List[Dict[str, Any]] = []
    i = 0
    ep_idx = 1
    while i < N and (max_eps is None or ep_idx <= max_eps):
        secs = 0.0
        start = i
        # Aim to end near an arc boundary when close
        next_arc_end = None
        for a in arcs:
            if a.get("end") and int(a["end"]) > i:
                next_arc_end = int(a["end"])
                break
        while i < N and secs + read[i] <= target_sec:
            secs += read[i]
            i += 1
            # If we crossed an arc boundary and are near target, break cleanly
            if next_arc_end and i >= next_arc_end and secs >= target_sec * 0.8:
                break
        end = max(start + 1, i)
        # Episode label
        arc_label = None
        for a in arcs:
            if start >= int(a.get("start", 0)) and end <= int(a.get("end", N)):
                arc_label = a.get("label")
                break
        episodes.append({
            "idx": ep_idx,
            "start": start,
            "end": end,
            "seconds": round(secs, 2),
            "arc": arc_label or "Story",
        })
        ep_idx += 1
    return {"episodes": episodes, "total_panels": N, "target_sec": target_sec}


def build_episodes_by_panels(analysis: Dict[str, Any], chunk_panels: int, max_eps: int | None = None) -> Dict[str, Any]:
    """Build sequential episodes from contiguous panel chunks for shorts.
    - chunk_panels: number of panels per short (e.g., 4–8). Defaults to 6 if invalid.
    - seconds is computed from reading_seconds sum over the chunk.
    """
    N = int(analysis.get("total_panels", 0))
    read = analysis.get("reading_seconds", [])
    arcs = analysis.get("arcs", [])
    if not read or len(read) != N:
        read = [2.5] * N
    k = max(1, int(chunk_panels or 6))
    episodes: List[Dict[str, Any]] = []
    start = 0
    idx = 1
    while start < N and (max_eps is None or idx <= max_eps):
        end = min(N, start + k)
        secs = round(sum(read[start:end]), 2)
        # Label with arc covering the majority of the range
        arc_label = "Story"
        for a in arcs:
            a_s = int(a.get("start", 0)); a_e = int(a.get("end", N))
            # overlap heuristic
            ov = max(0, min(end, a_e) - max(start, a_s))
            if ov > 0 and ov >= int(0.5 * (end - start)):
                arc_label = a.get("label") or arc_label
                break
        episodes.append({
            "idx": idx,
            "start": start,
            "end": end,
            "seconds": secs,
            "arc": arc_label,
        })
        idx += 1
        start = end
    return {"episodes": episodes, "total_panels": N, "chunk_panels": k}


def build_episodes_by_panels_interest(
    analysis: Dict[str, Any],
    chunk_panels: int,
    interest: List[float],
    max_eps: int | None = None,
) -> Dict[str, Any]:
    """Like build_episodes_by_panels, but for each chunk, allow sliding the window forward by up to +1
    panel if it increases the interest sum. Preserves sequential order and avoids overlap.
    Requires interest to align with reading_seconds order.
    """
    N = int(analysis.get("total_panels", 0))
    read = analysis.get("reading_seconds", [])
    arcs = analysis.get("arcs", [])
    if not read or len(read) != N:
        read = [2.5] * N
    k = max(1, int(chunk_panels or 6))
    episodes: List[Dict[str, Any]] = []
    start = 0
    idx = 1
    while start < N and (max_eps is None or idx <= max_eps):
        best_start = start
        base_sum = sum(interest[start:min(N, start + k)]) if interest and len(interest) >= N else 0.0
        # Candidate forward slide by +1 if valid
        cand = start + 1
        if cand + k <= N and interest and len(interest) >= N:
            cand_sum = sum(interest[cand:cand + k])
            if cand_sum > base_sum:
                best_start = cand
        end = min(N, best_start + k)
        secs = round(sum(read[best_start:end]), 2)
        # Label with arc covering majority of the range
        arc_label = "Story"
        for a in arcs:
            a_s = int(a.get("start", 0)); a_e = int(a.get("end", N))
            ov = max(0, min(end, a_e) - max(best_start, a_s))
            if ov > 0 and ov >= int(0.5 * (end - best_start)):
                arc_label = a.get("label") or arc_label
                break
        episodes.append({
            "idx": idx,
            "start": best_start,
            "end": end,
            "seconds": secs,
            "arc": arc_label,
        })
        idx += 1
        start = end
    return {"episodes": episodes, "total_panels": N, "chunk_panels": k, "by": "panels+interest"}


def build_episodes_by_beats(analysis: Dict[str, Any], beats: Dict[str, Any], target_sec: float, max_eps: int | None = None) -> Dict[str, Any]:
    """Pack episodes along beat boundaries, aiming for target_sec each.
    Falls back to time-based behavior when beats are missing.
    """
    b = beats.get("beats") or []
    if not b:
        return build_episodes_by_time(analysis, target_sec, max_eps)
    episodes: List[Dict[str, Any]] = []
    idx = 1
    i = 0
    total_panels = int(analysis.get("total_panels", 0))
    while i < len(b) and (max_eps is None or idx <= max_eps):
        start = int(b[i].get("start", 0))
        secs = 0.0
        arc_label = None
        j = i
        while j < len(b) and secs + float(b[j].get("seconds", 0.0)) <= target_sec:
            secs += float(b[j].get("seconds", 0.0))
            j += 1
        end = int(b[j-1].get("end", start+1)) if j > i else int(b[i].get("end", start+1))
        # Label with arc covering majority of the span
        for a in analysis.get("arcs", []):
            a_s = int(a.get("start", 0)); a_e = int(a.get("end", total_panels))
            ov = max(0, min(end, a_e) - max(start, a_s))
            if ov > 0 and ov >= int(0.5 * (end - start)):
                arc_label = a.get("label")
                break
        episodes.append({
            "idx": idx,
            "start": start,
            "end": end,
            "seconds": round(secs if secs > 0 else sum(analysis.get("reading_seconds", [2.5]*(end-start))[start:end]), 2),
            "arc": arc_label or "Story",
        })
        idx += 1
        i = j if j > i else i + 1
    return {"episodes": episodes, "total_panels": int(analysis.get("total_panels", 0)), "by": "beats", "target_sec": target_sec}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short", "medium"])  # same panel roots
    ap.add_argument("--target", type=float, default=90.0, help="Target seconds per episode (for time-based planning)")
    ap.add_argument("--chunk-panels", type=int, default=0, help="Panels per episode chunk (recommended for shorts)")
    ap.add_argument("--use-beats", action="store_true", help="Use beats.json to align episodes to semantic boundaries")
    ap.add_argument("--use-ocr", action="store_true", help="Prefer OCR-derived pacing.json if available")
    ap.add_argument("--use-interest", action="store_true", help="Use interest.json (if present) to slightly bias short chunks toward higher-interest windows")
    ap.add_argument("--use-research", action="store_true", help="Use research.json (if present) to annotate plan and tune short chunking")
    ap.add_argument("--max_eps", type=int, default=0, help="Max episodes (0 = no cap)")
    args = ap.parse_args()
    ws = Path.cwd()
    analysis = load_analysis(ws, args.story, args.kind)
    research = load_research(ws, args.story) if args.use_research else None
    interest = load_interest(ws, args.story) if args.use_interest else None
    # Optionally override reading_seconds from OCR pacing
    if args.use_ocr:
        pacing = load_pacing(ws, args.story)
        if pacing and pacing.get("reading_seconds"):
            rs = [float(x) for x in pacing.get("reading_seconds", [])]
            if rs:
                analysis = dict(analysis)
                analysis["reading_seconds"] = rs
    # Planner selection order: beats > chunked-panels (shorts) > time-based
    beats_path = ws / "data" / "story" / args.story.replace(" ", "_") / "beats.json"
    if args.use_beats and beats_path.exists():
        beats = json.loads(beats_path.read_text())
        plan = build_episodes_by_beats(analysis, beats, args.target, None if args.max_eps == 0 else args.max_eps)
        if args.use_ocr:
            plan["pacing"] = "ocr"
    else:
        # Prefer chunking by panels for shorts when specified or via env
        short_panels_env = int(os.environ.get("YTC_SHORT_PANELS", "0") or 0)
        # If research is enabled and kind==short, allow it to suggest chunk size when none specified
        suggested_chunks = 0
        if args.use_research and research and args.kind == "short" and args.chunk_panels == 0 and short_panels_env == 0:
            suggested_chunks = _chunk_from_tone(list(research.get("tone", [])))
        use_chunks = (args.kind == "short") and (args.chunk_panels > 0 or short_panels_env > 0 or suggested_chunks > 0)
        if use_chunks:
            k = (args.chunk_panels if args.chunk_panels > 0 else (short_panels_env if short_panels_env > 0 else suggested_chunks))
            if args.use_interest and interest and analysis.get("reading_seconds") and len(interest) == len(analysis.get("reading_seconds", [])):
                plan = build_episodes_by_panels_interest(
                    analysis,
                    k,
                    interest,
                    None if args.max_eps == 0 else args.max_eps,
                )
            else:
                plan = build_episodes_by_panels(
                    analysis,
                    k,
                    None if args.max_eps == 0 else args.max_eps,
                )
        else:
            plan = build_episodes_by_time(analysis, args.target, None if args.max_eps == 0 else args.max_eps)
        if args.use_ocr:
            plan["pacing"] = "ocr"
    # Annotate plan with research summary if available
    if args.use_research and research:
        plan.setdefault("metadata", {})
        plan["metadata"]["research"] = {
            "premise": research.get("premise", ""),
            "tone": research.get("tone", []),
            "themes": research.get("themes", []),
            "keywords": research.get("keywords", []),
        }
    out_dir = ws / "data" / "arc" / args.story.replace(" ", "_") / args.kind
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "plan.json"
    out.write_text(json.dumps(plan, indent=2))
    print(f"Wrote episode plan: {out}")


if __name__ == "__main__":
    main()
