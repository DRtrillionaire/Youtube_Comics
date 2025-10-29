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
    ap.add_argument("--max_eps", type=int, default=0, help="Max episodes (0 = no cap)")
    args = ap.parse_args()
    ws = Path.cwd()
    analysis = load_analysis(ws, args.story, args.kind)
    # Planner selection order: beats > chunked-panels (shorts) > time-based
    beats_path = ws / "data" / "story" / args.story.replace(" ", "_") / "beats.json"
    if args.use_beats and beats_path.exists():
        beats = json.loads(beats_path.read_text())
        plan = build_episodes_by_beats(analysis, beats, args.target, None if args.max_eps == 0 else args.max_eps)
    else:
        # Prefer chunking by panels for shorts when specified or via env
        short_panels_env = int(os.environ.get("YTC_SHORT_PANELS", "0") or 0)
        use_chunks = (args.kind == "short") and (args.chunk_panels > 0 or short_panels_env > 0)
        if use_chunks:
            plan = build_episodes_by_panels(
                analysis,
                args.chunk_panels if args.chunk_panels > 0 else short_panels_env,
                None if args.max_eps == 0 else args.max_eps,
            )
        else:
            plan = build_episodes_by_time(analysis, args.target, None if args.max_eps == 0 else args.max_eps)
    out_dir = ws / "data" / "arc" / args.story.replace(" ", "_") / args.kind
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "plan.json"
    out.write_text(json.dumps(plan, indent=2))
    print(f"Wrote episode plan: {out}")


if __name__ == "__main__":
    main()
