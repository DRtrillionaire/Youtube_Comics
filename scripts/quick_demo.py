#!/usr/bin/env python3
"""
Quick demo driver: creates 1 short, 1 medium, 1 long-lite motion-comic video
with script, TTS, captions, rolling panels. Prints JSON evidence for each.

Usage:
  python -m scripts.quick_demo "Final Crisis"
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
from typing import Dict, Any, Optional
import subprocess

from scripts.script_generator import ScriptGenerator
from scripts.tts_local import synthesize_tts
from scripts.captions import save_srt
from scripts.video_assembler import WeeklyVideoAssembler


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


def run_one(story: str, kind: str) -> Dict[str, Any]:
    ws = Path.cwd()
    gen = ScriptGenerator(ws)
    beat = f"{story}: key beats and visual storytelling analysis"
    hook = f"{story} — the moment everything changes."
    cliff = "More in our next deep dive."
    script = gen.generate_commentary_script(beat_summary=beat, hook=hook, cliffhanger=cliff, content_type=kind)
    base_name = f"{story.replace(' ','_').lower()}_{kind}"
    script_json = gen.save_script(script, base_name)

    text = "\n\n".join(seg.text for seg in script.segments)
    audio_path = ws / "data" / "audio" / f"{base_name}.mp3"
    # Choose voice defaults based on tone
    v = None; rate = None; pitch = None; style = None
    low = story.lower()
    if any(k in low for k in ["crisis", "darkseid", "apokolips", "watchmen"]):
        v = "en-US-GuyNeural"; rate = "-10%"; pitch = "-2st"; style = "narration-professional"
    else:
        v = "en-US-AriaNeural"; rate = "-5%"; style = "narration-relaxed"
    tts = synthesize_tts(text, str(audio_path), voice=v, rate=rate, pitch=pitch, style=style)
    dur_hint = tts.get("seconds", script.total_duration)
    cap_path = ws / "data" / "captions" / f"{base_name}.srt"
    cap_file, cap_dur = save_srt(text, str(cap_path), float(dur_hint))

    asm = WeeklyVideoAssembler(ws)
    final_mp4, ffmpeg_tail = asm.render_one_demo(story, kind, script.title, beat, text, cap_file, audio_path if audio_path.exists() else None)

    evidence = {
        "story": story,
        "kind": kind,
        "script": {"path": str(script_json.resolve()), "preview_first5": "\n".join(text.splitlines()[:5])},
        "srt": {"path": str(cap_file.resolve()) if cap_file else None, "seconds": cap_dur},
        "mp3": {"path": str(audio_path.resolve()), **ffprobe_info(audio_path)},
        "mp4": {"path": str(final_mp4.resolve()) if final_mp4 else None, **(ffprobe_info(final_mp4) if final_mp4 else {"exists": False})},
        "ffmpeg_tail": ffmpeg_tail,
    }

    # Print mandatory proofs to stdout
    print("SCRIPT (first 5 lines):")
    print(evidence["script"]["preview_first5"])
    a = evidence["mp3"]
    if a.get("exists"):
        print(f"MP3: {evidence['mp3']['path']} size={a.get('size_bytes')} bytes")
        print(f"MP3 duration: {a.get('duration')} s")
    v = evidence["mp4"]
    if v.get("exists"):
        print(f"MP4: {evidence['mp4']['path']} size={v.get('size_bytes')} bytes")
        print(f"MP4 duration: {v.get('duration')} s  resolution: {v.get('width')}x{v.get('height')}")
        print("FFMPEG (last 20 lines):")
        print(evidence["ffmpeg_tail"])

    return evidence


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.quick_demo 'Final Crisis'")
        sys.exit(1)
    story = sys.argv[1]
    results = []
    for kind in ["short", "medium", "long"]:
        # Long-lite allowed, renderer uses 2 min default for long to keep it light
        results.append(run_one(story, kind))
    # Print only the three JSON evidence blocks
    for obj in results:
        print(json.dumps(obj, indent=2))

if __name__ == "__main__":
    main()
