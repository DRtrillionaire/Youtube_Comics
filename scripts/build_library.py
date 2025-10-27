#!/usr/bin/env python3
"""
Build a library of completed videos with caching and an index.

Default plan:
  - 7 shorts
  - 3 mediums
  - 1 long-lite

Usage:
  python -m scripts.build_library --limit 3  # build first 3 items only
  python -m scripts.build_library --stories stories.txt  # one story per line

Writes:
  data/library/index.json with media info
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
from typing import List, Dict, Any, Tuple
import subprocess

from scripts.script_generator import ScriptGenerator
from scripts.tts_local import synthesize_tts
from scripts.captions import save_srt
from scripts.video_assembler import WeeklyVideoAssembler


DEFAULT_STORIES = [
    "Final Crisis",
    "Watchmen",
    "Darkseid War",
    "Court of Owls",
    "Year One",
    "The Killing Joke",
    "Kingdom Come",
    "Planet Hulk",
    "Age of Apocalypse",
]


def ffprobe_info(p: Path) -> Dict[str, Any]:
    if not p or not p.exists():
        return {"exists": False}
    try:
        res = subprocess.run([
            "ffprobe","-hide_banner","-v","error","-print_format","json","-show_streams","-show_format",str(p)
        ], capture_output=True, text=True, check=True)
        info = json.loads(res.stdout)
        fmt = info.get("format", {})
        streams = info.get("streams", [])
        v = next((s for s in streams if s.get("codec_type")=="video"), {})
        return {
            "exists": True,
            "duration": float(fmt.get("duration")) if fmt.get("duration") else None,
            "size_bytes": int(fmt.get("size")) if fmt.get("size") else p.stat().st_size,
            "width": v.get("width"),
            "height": v.get("height"),
        }
    except Exception as e:
        return {"exists": True, "error": str(e), "size_bytes": p.stat().st_size}


def pick_voice(story: str) -> Tuple[str, str | None, str | None, str | None]:
    s = story.lower()
    if any(k in s for k in ["crisis", "darkseid", "apokolips", "watchmen", "war", "killing"]):
        return ("en-US-GuyNeural", "-10%", "-2st", "narration-professional")
    return ("en-US-AriaNeural", "-5%", None, "narration-relaxed")


def ensure_one(ws: Path, asm: WeeklyVideoAssembler, story: str, kind: str, cache: bool=True) -> Dict[str, Any]:
    # Expected outputs for caching
    out_dir = ws / "data" / "outputs" / story.replace(" ", "_") / kind
    final_mp4 = out_dir / "final.mp4"
    audio_path = ws / "data" / "audio" / f"{story.replace(' ','_').lower()}_{kind}.mp3"

    if cache and final_mp4.exists() and audio_path.exists():
        return {
            "story": story,
            "kind": kind,
            "script": None,
            "mp3": {"path": str(audio_path), **ffprobe_info(audio_path)},
            "mp4": {"path": str(final_mp4), **ffprobe_info(final_mp4)},
            "skipped": True,
        }

    gen = ScriptGenerator(ws)
    beat = f"{story}: key beats and visual storytelling analysis"
    hook = f"{story} — the moment everything changes."
    cliff = "More in our next deep dive."
    script = gen.generate_commentary_script(beat_summary=beat, hook=hook, cliffhanger=cliff, content_type=kind)
    base_name = f"{story.replace(' ','_').lower()}_{kind}"
    script_json = gen.save_script(script, base_name)

    text = "\n\n".join(seg.text for seg in script.segments)
    v, rate, pitch, style = pick_voice(story)
    tts = synthesize_tts(text, str(audio_path), voice=v, rate=rate, pitch=pitch, style=style)
    dur_hint = tts.get("seconds", script.total_duration)
    cap_path = ws / "data" / "captions" / f"{base_name}.srt"
    cap_file, cap_dur = save_srt(text, str(cap_path), float(dur_hint))

    title = script.title
    final, tail = asm.render_one_demo(story, kind, title, beat, text, cap_file, audio_path if audio_path.exists() else None)

    return {
        "story": story,
        "kind": kind,
        "script": {"path": str(script_json)},
        "srt": {"path": str(cap_file) if cap_file else None, "seconds": cap_dur},
        "mp3": {"path": str(audio_path), **ffprobe_info(audio_path)},
        "mp4": {"path": str(final) if final else None, **(ffprobe_info(final) if final else {"exists": False})},
        "ffmpeg_tail": tail,
        "skipped": False,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--stories", help="Path to a text file with one story per line")
    p.add_argument("--limit", type=int, default=0, help="Limit number of items to build (0 = no limit)")
    p.add_argument("--no-cache", action="store_true")
    args = p.parse_args()

    ws = Path.cwd()
    # Enable fast mode to avoid heavy zoom effects and keep CPU low
    os.environ.setdefault("YTC_FAST", "1")
    asm = WeeklyVideoAssembler(ws)

    stories: List[str]
    if args.stories and Path(args.stories).exists():
        stories = [s.strip() for s in Path(args.stories).read_text().splitlines() if s.strip()]
    else:
        stories = DEFAULT_STORIES

    # Plan: 7 shorts, 3 mediums, 1 long-lite (first story gets long-lite)
    plan: List[Tuple[str, str]] = []
    for s in stories[:7]:
        plan.append((s, "short"))
    for s in stories[:3]:
        plan.append((s, "medium"))
    if stories:
        plan.append((stories[0], "long"))

    if args.limit and args.limit > 0:
        plan = plan[: args.limit]

    results: List[Dict[str, Any]] = []
    for story, kind in plan:
        results.append(ensure_one(ws, asm, story, kind, cache=(not args.no_cache)))

    # Write index
    lib_dir = ws / "data" / "library"
    lib_dir.mkdir(parents=True, exist_ok=True)
    index = {
        "generated": results,
    }
    idx_file = lib_dir / "index.json"
    idx_file.write_text(json.dumps(index, indent=2))
    print(f"Library index written: {idx_file}")


if __name__ == "__main__":
    main()
