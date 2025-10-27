#!/usr/bin/env python3
"""
Render multiple shorts/mediums from a story's moments index.
- Select top-N moments
- Generate scene-specific narration
- TTS + SRT
- Render with WeeklyVideoAssembler.render_from_panels
- Write a summary JSON/CSV
"""
from __future__ import annotations
import argparse
import csv
import json
import os
from pathlib import Path
from typing import List, Dict, Any
import re

from scripts.video_assembler import WeeklyVideoAssembler
from scripts.tts_local import synthesize_tts
from scripts.captions import save_srt
from scripts.scene_narrator import describe_panels
from scripts.thumbnails import generate_thumbnail_from_panels


def load_moments(ws: Path, story: str, kind: str) -> Dict[str, Any]:
    idx = ws / "data" / "moments" / story.replace(" ", "_") / kind / "index.json"
    if not idx.exists():
        raise SystemExit(f"No moments index found at {idx}; run moment_indexer first.")
    return json.loads(idx.read_text())


def panels_for_moment(ws: Path, story: str, kind: str, start: int, end: int) -> List[Path]:
    pdir = ws / "data" / "panels" / story.replace(" ", "_") / kind
    allp = sorted(pdir.glob("panel_*.png"))
    return allp[start:end]


def suggest_metadata(story: str, kind: str, idx: int, mood: str | None, narration: str) -> Dict[str, Any]:
    kind_name = "Short" if kind == "short" else "Medium"
    m = (mood or "")
    m_title = f"{m.title()} " if m else ""
    base_title = f"{story}: {m_title}Moment #{idx} | {kind_name}"
    # Description: concise scene-specific with hashtags
    nar = narration.strip()
    # sanitize excessive whitespace
    nar = re.sub(r"\s+", " ", nar)
    hashtags = [
        f"#{story.replace(' ', '')}",
        "#MotionComic",
        "#Comics",
        "#Shorts" if kind == "short" else "#Video",
        f"#{(m or 'Story').title()}",
    ]
    desc = (
        f"{story} — {kind_name} (Moment #{idx})\n"
        f"Mood: {m or 'story'}\n\n"
        f"Scene: {nar}\n\n"
        f"{ ' '.join(hashtags) }\n"
    )
    # Tags: story keywords + format + mood
    tags = []
    for w in story.split():
        tags.append(w)
    tags += ["motion comic", "comic panels", kind_name.lower()]
    if m:
        tags.append(m)
    # Character cues from narration for SEO
    hero_map = {
        "superman": ["superman", "kal-el", "clark"],
        "batman": ["batman", "bruce"],
        "wonder woman": ["wonder woman", "diana"],
        "flash": ["flash", "barry", "wally"],
        "green lantern": ["green lantern", "hal", "john stewart", "kyle"],
        "darkseid": ["darkseid"],
        "lex luthor": ["lex", "luthor"],
        "superboy": ["superboy", "kon"],
        "power girl": ["power girl"],
        "nightwing": ["nightwing", "dick"],
        "deathstroke": ["deathstroke", "slade"],
        "shazam": ["shazam", "billy"],
        "black adam": ["black adam"],
        "martian manhunter": ["martian manhunter", "j'onn"],
        "green arrow": ["green arrow", "oliver"],
    }
    nlow = nar.lower()
    featured = []
    for hero, keys in hero_map.items():
        if any(k in nlow for k in keys):
            tags.append(hero)
            hashtags.append(f"#{hero.title().replace(' ', '')}")
            featured.append(hero)
    if featured:
        base_title = f"{base_title} — Feat. {', '.join(h.title() for h in featured[:2])}"
    # de-duplicate, limit ~20
    seen = set()
    dedup = []
    for t in tags:
        k = t.lower()
        if k not in seen and len(dedup) < 20:
            seen.add(k)
            dedup.append(t)
    return {"title": base_title, "description": desc, "tags": dedup}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short","medium"])  # focus on shorts/mediums
    ap.add_argument("--top", type=int, default=6)
    ap.add_argument("--min_panels", type=int, default=5)
    args = ap.parse_args()

    ws = Path.cwd()
    story = args.story
    kind = args.kind
    top = max(1, args.top)
    min_panels = max(3, args.min_panels)

    asm = WeeklyVideoAssembler(ws)
    spec = asm.video_specs["short" if kind == "short" else "medium"]
    duration = 50.0 if kind == "short" else 6*60.0

    data = load_moments(ws, story, kind)
    moments = sorted(data.get("moments", []), key=lambda m: m.get("avg_score", 0.0), reverse=True)[:top]

    out_dir = ws / "data" / "outputs" / story.replace(" ", "_") / kind / "moments"
    out_dir.mkdir(parents=True, exist_ok=True)

    summary: List[Dict[str, Any]] = []

    for i, m in enumerate(moments, start=1):
        s = int(m.get("start", 0)); e = int(m.get("end", 0))
        panels = panels_for_moment(ws, story, kind, s, e)
        if len(panels) > min_panels:
            panels = panels[:min_panels]
        # Scene-specific narration
        script_text = describe_panels(panels, story, kind)
        base = f"{story.replace(' ','_').lower()}_{kind}_moment_{i:02d}"
        audio_path = ws / "data" / "audio" / f"{base}.mp3"
        cap_path = ws / "data" / "captions" / f"{base}.srt"
        tts_info = synthesize_tts(script_text, str(audio_path))
        cap_file, cap_dur = save_srt(script_text, str(cap_path), float(tts_info.get("seconds", duration)))
        # Render
        final_mp4 = out_dir / f"{base}.mp4"
        ok, ff_tail = asm.render_from_panels(panels, spec, duration, Path(cap_file) if cap_file else None, audio_path if audio_path.exists() else None, final_mp4)
        # Thumbnail for this moment
        thumb_dir = ws / "data" / "thumbnails"
        thumb = thumb_dir / f"{base}.jpg"
        thumb_path = None
        try:
            title = story
            subtitle = f"{kind.title()} — Moment {i:02d}"
            if generate_thumbnail_from_panels(panels, title, subtitle, thumb):
                thumb_path = str(thumb)
        except Exception:
            thumb_path = None
        # Metadata suggestions for upload
        meta = suggest_metadata(story, kind, i, m.get("mood"), script_text)
        summary.append({
            "idx": i,
            "start": s,
            "end": e,
            "count": len(panels),
            "mp4": str(final_mp4),
            "ok": ok,
            "ffmpeg_tail": ff_tail,
            "mood": m.get("mood"),
            "avg_score": m.get("avg_score"),
            "thumbnail": thumb_path,
            "title": meta.get("title"),
            "description": meta.get("description"),
            "tags": meta.get("tags"),
        })

    # Write JSON + CSV
    out_json = out_dir / "index.json"
    out_json.write_text(json.dumps({
        "story": story,
        "kind": kind,
        "items": summary
    }, indent=2))
    out_csv = out_dir / "index.csv"
    with out_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["idx","start","end","count","mp4","thumbnail","ok","mood","avg_score","title","description","tags"]) 
        w.writeheader()
        for r in summary:
            row = {k: r.get(k) for k in ["idx","start","end","count","mp4","thumbnail","ok","mood","avg_score","title","description"]}
            # join tags for CSV
            tags = r.get("tags") or []
            if isinstance(tags, list):
                row["tags"] = ", ".join(tags)
            else:
                row["tags"] = str(tags)
            w.writerow(row)

    print(f"Rendered {len(summary)} {kind} moments to {out_dir}")


if __name__ == "__main__":
    main()
