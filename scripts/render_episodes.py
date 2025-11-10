#!/usr/bin/env python3
"""
Render cohesive episodes from a story's analysis and arc plan.
- Reads data/story/<Story>/analysis.json and data/arc/<Story>/<kind>/plan.json
- For each episode, selects the panel slice, generates continuity narration,
  synthesizes TTS + SRT, and renders with readability-aware durations.
- Writes index.json/csv with outputs, thumbnails, and metadata suitable for publishing.
"""
from __future__ import annotations
import argparse
import csv
import json
import os
from pathlib import Path
from typing import Dict, Any, List, Optional

from scripts.video_assembler import WeeklyVideoAssembler
from scripts.tts_local import synthesize_tts
from scripts.captions import save_srt
from scripts.episodic_narrator import narrate_episode, episode_summary
from scripts.thumbnails import generate_thumbnail_from_panels
from services.utils.io import read_yaml


def load_analysis(ws: Path, story: str, kind: str) -> Dict[str, Any]:
    p = ws / "data" / "story" / story.replace(" ", "_") / "analysis.json"
    if not p.exists():
        raise SystemExit(f"No analysis found at {p}; run story_analyzer first.")
    return json.loads(p.read_text())


def load_plan(ws: Path, story: str, kind: str) -> Dict[str, Any]:
    p = ws / "data" / "arc" / story.replace(" ", "_") / kind / "plan.json"
    if not p.exists():
        raise SystemExit(f"No arc plan found at {p}; run arc_planner first.")
    return json.loads(p.read_text())


def load_pacing(ws: Path, story: str) -> Dict[str, Any] | None:
    p = ws / "data" / "story" / story.replace(" ", "_") / "pacing.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def panels_for_range(ws: Path, story: str, kind: str, start: int, end: int) -> List[Path]:
    pdir = ws / "data" / "panels" / story.replace(" ", "_") / kind
    allp = sorted(pdir.glob("panel_*.png"))
    end_clamped = min(len(allp), max(start + 1, end))
    return allp[start:end_clamped]


def choose_panels_for_episode(ws: Path, story: str, kind: str, idx: int, start: int, end: int) -> List[Path]:
    """Episode-aware selection.
    - Ep1 (intro): cover + first few pages (2-3), to set tone without flashing many pages.
    - Others: default chunk.
    """
    base = panels_for_range(ws, story, kind, start, end)
    if idx == 1 and kind == "short" and base:
        # Heuristic: treat first image as cover; then pick next up to 3 pages
        keep_next = 3
        return base[:1 + min(keep_next, max(0, len(base) - 1))]
    return base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short", "medium"])  # episodes target format
    ap.add_argument("--limit", type=int, default=0, help="Render only first N episodes")
    args = ap.parse_args()

    ws = Path.cwd()
    story = args.story
    kind = args.kind

    analysis = load_analysis(ws, story, kind)
    plan = load_plan(ws, story, kind)

    asm = WeeklyVideoAssembler(ws)
    spec = asm.video_specs["short" if kind == "short" else "medium"]

    episodes = plan.get("episodes", [])
    if args.limit and args.limit > 0:
        episodes = episodes[:args.limit]

    out_dir = ws / "data" / "outputs" / story.replace(" ", "_") / kind / "episodes"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Prefer OCR pacing if available (can toggle off by env YTC_USE_PACING=0)
    use_pacing = os.environ.get("YTC_USE_PACING", "1") != "0"
    read_secs = []
    pacing = load_pacing(ws, story) if use_pacing else None
    if pacing and pacing.get("reading_seconds"):
        read_secs = [float(x) for x in pacing.get("reading_seconds", [])]
    else:
        read_secs = analysis.get("reading_seconds", [])
    items: List[Dict[str, Any]] = []

    prev_summary_text: str = ""
    for ep in episodes:
        idx = int(ep.get("idx", 1))
        start = int(ep.get("start", 0))
        end = int(ep.get("end", start + 1))
        panels = choose_panels_for_episode(ws, story, kind, idx, start, end)
        if not panels:
            continue
        # Use analysis reading times for readability-aware pacing
        pdurs: Optional[List[float]] = None
        if read_secs and len(read_secs) >= end:
            pdurs = [float(max(1.8, read_secs[i])) for i in range(start, end)]
        # If we selected a trimmed subset of panels (e.g., ep1 intro), align durations length
        if pdurs is not None and len(pdurs) != len(panels):
            pdurs = pdurs[:len(panels)]
        # Narration with continuity and visual beat alignment
        script_text = narrate_episode(analysis, ep, prev_summary_text, panels=panels, kind=kind)
        prev_summary_text = episode_summary(analysis.get("story", story), str(ep.get("arc") or "Story"), start, end)
        base = f"{story.replace(' ','_').lower()}_{kind}_ep_{idx:02d}"
        audio_path = ws / "data" / "audio" / f"{base}.mp3"
        cap_path = ws / "data" / "captions" / f"{base}.srt"
        # Optional SSML conversion for edge-tts (gentle pauses between sentences)
        use_ssml = os.environ.get("YTC_TTS_SSML", "0") == "1"
        if use_ssml:
            import re
            parts = re.split(r"(?<=[.!?])\s+", script_text.strip())
            sents = [p.strip() for p in parts if p.strip()]
            inner = "".join([f"<s>{s}</s><break time='250ms'/>" for s in sents])
            script_for_tts = f"<speak>{inner}</speak>"
        else:
            script_for_tts = script_text
        # Prosody and voice tuning via env (fallbacks chosen for human tone)
        tts_voice = os.environ.get("YTC_TTS_VOICE", "en-US-GuyNeural")
        tts_rate = os.environ.get("YTC_TTS_RATE", "-5%")
        # Slightly slower default for short episode 1 openers for readability
        if kind == "short" and idx == 1 and tts_rate == "-5%":
            tts_rate = "-10%"
        tts_pitch = os.environ.get("YTC_TTS_PITCH", None)
        # Persist SSML and manifest deterministically
        manifest_dir = out_dir
        ssml_path = manifest_dir / f"{base}.ssml"
        try:
            ssml_path.write_text(script_for_tts, encoding="utf-8")
        except Exception:
            pass
        tts_info = synthesize_tts(script_for_tts, str(audio_path), voice=tts_voice, rate=tts_rate, pitch=tts_pitch)
        # For intro with fewer pages, allow a slightly shorter or equal target; readability scaling will stretch per-panel
        total_target = float(ep.get("seconds", sum(pdurs) if pdurs else (90.0 if kind == 'short' else 6*60.0)))
        # Enforce a minimum short duration to avoid too-snappy intros after panel trims
        if kind == "short":
            min_short = float(os.environ.get("YTC_MIN_SHORT_SEC", "12.0"))
            if total_target < min_short:
                total_target = min_short
        # If explicit per-panel durations are provided, scale them to hit total_target
        if pdurs is not None and len(pdurs) == len(panels):
            s_pd = sum(pdurs) or 1.0
            if abs(total_target - s_pd) / s_pd > 0.02:  # allow small drift
                k = total_target / s_pd
                pdurs = [max(1.0, d * k) for d in pdurs]
        cap_file, _ = save_srt(script_text, str(cap_path), float(tts_info.get("seconds", total_target)))
        # Render with readability-aware durations
        final_mp4 = out_dir / f"{base}.mp4"
        ok, ff_tail = asm.render_from_panels(panels, spec, total_target, Path(cap_file) if cap_file else None, audio_path if audio_path.exists() else None, final_mp4, panel_durations=pdurs, readability=True)
        # Thumbnail
        thumb_dir = ws / "data" / "thumbnails"
        thumb = thumb_dir / f"{base}.jpg"
        thumb_path = None
        try:
            title = f"{story}: Episode {idx}"
            subtitle = f"{kind.title()} — {str(ep.get('arc') or 'Story')}"
            if generate_thumbnail_from_panels(panels, title, subtitle, thumb):
                thumb_path = str(thumb)
        except Exception:
            thumb_path = None
        # Metadata
        title_meta = f"{story}: Episode {idx} — {str(ep.get('arc') or 'Story')}"
        desc_meta = prev_summary_text + "\n\n" + script_text
        tags_meta = [story, "motion comic", "episodic", kind]
        item = {
            "idx": idx,
            "start": start,
            "end": end,
            "count": len(panels),
            "mp4": str(final_mp4),
            "ok": ok,
            "ffmpeg_tail": ff_tail,
            "thumbnail": thumb_path,
            "title": title_meta,
            "description": desc_meta,
            "tags": tags_meta,
            "audio": str(audio_path),
            "captions": str(cap_file) if cap_file else None,
            "ssml": str(ssml_path),
            "tts": {"voice": tts_voice, "rate": tts_rate, "pitch": tts_pitch},
        }
        items.append(item)
        # Write per-episode manifest JSON for determinism and audit
        try:
            man_path = manifest_dir / f"{base}.manifest.json"
            man = {
                "story": story,
                "kind": kind,
                "episode": ep,
                "panels": [str(p) for p in panels],
                "durations": pdurs,
                "narration": script_text,
                "ssml_file": str(ssml_path),
                "tts": item["tts"],
                "env": {
                    "YTC_USE_PACING": os.environ.get("YTC_USE_PACING", "1"),
                    "YTC_TTS_SSML": os.environ.get("YTC_TTS_SSML", "0"),
                    "YTC_TTS_VOICE": tts_voice,
                    "YTC_SEED": os.environ.get("YTC_SEED", ""),
                },
            }
            (man_path).write_text(json.dumps(man, indent=2), encoding="utf-8")
        except Exception:
            pass

    # Save index json/csv
    out_json = out_dir / "index.json"
    out_json.write_text(json.dumps({
        "story": story,
        "kind": kind,
        "items": items
    }, indent=2))

    out_csv = out_dir / "index.csv"
    with out_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["idx","start","end","count","mp4","thumbnail","ok","title","description","tags"]) 
        w.writeheader()
        for r in items:
            row = {k: r.get(k) for k in ["idx","start","end","count","mp4","thumbnail","ok","title","description"]}
            tags = r.get("tags") or []
            if isinstance(tags, list):
                row["tags"] = ", ".join(tags)
            else:
                row["tags"] = str(tags)
            w.writerow(row)

    print(f"Rendered {len(items)} episodes to {out_dir}")


if __name__ == "__main__":
    main()
