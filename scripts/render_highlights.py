#!/usr/bin/env python3
"""
Render a bank of highlight shorts in multiple aspect variants (9:16, 1:1, 16:9).

Input: data/story/<Story>/highlights.json
Output per highlight id and variant under data/outputs/<Story>/highlights/<id>/
 - <variant>.mp4, <variant>.srt, <variant>.manifest.json, thumb.jpg

This is a scaffold: reuses WeeklyVideoAssembler with per-variant VideoSpec and
commentary-style narration.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Dict, Any, List, Optional

from scripts.video_assembler import WeeklyVideoAssembler, VideoSpec
from scripts.tts_local import synthesize_tts
from scripts.captions import save_srt


VARIANTS = {
    "9x16": VideoSpec(width=1080, height=1920, fps=30, format="vertical", bitrate="3M", audio_bitrate="128k"),
    "1x1":  VideoSpec(width=1080, height=1080, fps=30, format="horizontal", bitrate="3M", audio_bitrate="128k"),
    "16x9": VideoSpec(width=1920, height=1080, fps=30, format="horizontal", bitrate="5M", audio_bitrate="160k"),
}


def _read_json(p: Path) -> Dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def _narration_for_highlight(story: str, hid: str, start: int, end: int, score: float, characters: List[str]) -> str:
    cast = ", ".join(characters[:3]) if characters else "the core cast"
    tone = "intense" if score >= 0.7 else ("escalating" if score >= 0.5 else "quietly pivotal")
    opener = f"Let's take a look at one of the most {tone} moments in {story}."
    orient = f"From panel {start+1} to {end}, pressure turns and {cast} are at the center."
    return opener + " " + orient


def _select_panels(ws: Path, story: str, start: int, end: int) -> List[Path]:
    # Use short panel crops as default source
    root = ws / "data" / "panels" / story.replace(" ", "_") / "short"
    allp = sorted(root.glob("panel_*.png"))
    end = min(len(allp), max(start + 1, end))
    sel = allp[start:end]
    # Dedupe by perceptual hash and top-up from remainder
    try:
        unique = WeeklyVideoAssembler.dedupe_panels_by_hash(sel, distance_threshold=8)
    except Exception:
        unique = sel
    if len(unique) < len(sel):
        used = set(p.as_posix() for p in unique)
        for cand in allp[end:]:
            if cand.as_posix() in used:
                continue
            trial = unique + [cand]
            try:
                unique = WeeklyVideoAssembler.dedupe_panels_by_hash(trial, distance_threshold=8)
            except Exception:
                unique = trial
            used = set(p.as_posix() for p in unique)
            if len(unique) >= len(sel):
                break
    return unique


def render_one(ws: Path, story: str, item: Dict[str, Any], variant: str) -> Dict[str, Any]:
    hid = str(item.get("id") or "hl_unknown")
    start = int(item.get("start", 0))
    end = int(item.get("end", start+1))
    score = float(item.get("score", 0.0))
    characters = [str(c) for c in (item.get("characters") or [])]
    panels = _select_panels(ws, story, start, end)
    if not panels:
        return {"id": hid, "variant": variant, "ok": False, "reason": "no panels"}
    asm = WeeklyVideoAssembler(ws)
    spec = VARIANTS[variant]
    # Commentary narration
    nar = _narration_for_highlight(story, hid, start, end, score, characters)
    use_ssml = os.environ.get("YTC_TTS_SSML", "1") == "1"
    if use_ssml:
        parts = [f"<s>{s.strip()}</s>" for s in nar.split(".") if s.strip()]
        nar_ssml = "<speak>" + "<break time='220ms'/>".join(parts) + "</speak>"
    else:
        nar_ssml = nar
    base_dir = ws / "data" / "outputs" / story.replace(" ", "_") / "highlights" / hid
    base_dir.mkdir(parents=True, exist_ok=True)
    ssml_path = base_dir / f"{variant}.ssml"
    ssml_path.write_text(nar_ssml, encoding="utf-8")
    audio_path = base_dir / f"{variant}.mp3"
    tts = synthesize_tts(nar_ssml, str(audio_path), voice=os.environ.get("YTC_TTS_VOICE", "en-US-GuyNeural"), rate=os.environ.get("YTC_TTS_RATE", "-6%"))
    cap_path = base_dir / f"{variant}.srt"
    cap_file, _ = save_srt(nar, str(cap_path), float(tts.get("seconds", 12.0)))
    out_mp4 = base_dir / f"{variant}.mp4"
    # Render with readability normalization; duration ~12-18s depending on score
    base_sec = 12.0 + (6.0 * max(0.0, min(1.0, score)))
    # Hook overlay: show a bold opener in the first few seconds
    opener = nar.split(".")[0].strip() if nar else ""
    prev_hook = os.environ.get("YTC_HOOK_TEXT")
    prev_hook_sec = os.environ.get("YTC_HOOK_SEC")
    try:
        if opener:
            os.environ["YTC_HOOK_TEXT"] = opener
            os.environ["YTC_HOOK_SEC"] = os.environ.get("YTC_HOOK_SEC") or "3"
        ok, tail = asm.render_from_panels(panels, spec, base_sec, Path(cap_file) if cap_file else None, audio_path if audio_path.exists() else None, out_mp4, panel_durations=None, readability=True)
    finally:
        if prev_hook is None:
            os.environ.pop("YTC_HOOK_TEXT", None)
        else:
            os.environ["YTC_HOOK_TEXT"] = prev_hook
        if prev_hook_sec is None:
            os.environ.pop("YTC_HOOK_SEC", None)
        else:
            os.environ["YTC_HOOK_SEC"] = prev_hook_sec
    # Optional probe for video info (best-effort)
    vinfo = {}
    try:
        import subprocess, json as _json
        if out_mp4.exists():
            r = subprocess.run([
                "ffprobe","-v","error","-print_format","json","-show_streams","-show_format",str(out_mp4)
            ], capture_output=True, text=True, check=True)
            info = _json.loads(r.stdout)
            fmt = info.get("format", {})
            streams = info.get("streams", [])
            v = next((s for s in streams if s.get("codec_type")=="video"), {})
            if v:
                # compute fps if possible
                rnum = v.get("r_frame_rate") or v.get("avg_frame_rate") or "0/1"
                try:
                    a,b = rnum.split("/")
                    fps = float(a)/float(b) if float(b)!=0 else None
                except Exception:
                    fps = None
                vinfo = {
                    "width": v.get("width"),
                    "height": v.get("height"),
                    "fps": fps,
                    "duration": float(fmt.get("duration")) if fmt.get("duration") else None,
                    "size_bytes": int(fmt.get("size")) if fmt.get("size") else None,
                }
    except Exception:
        vinfo = {}
    # Manifest
    man = {
        "story": story,
        "id": hid,
        "variant": variant,
        "panels": [str(p) for p in panels],
        "narration": nar,
        "ssml": str(ssml_path),
        "audio": str(audio_path),
        "captions": str(cap_file) if cap_file else None,
        "duration_target": base_sec,
        "video": vinfo,
        "ok": ok,
        "ffmpeg_tail": tail,
    }
    (base_dir / f"{variant}.manifest.json").write_text(json.dumps(man, indent=2), encoding="utf-8")
    return {"id": hid, "variant": variant, "ok": ok, "mp4": str(out_mp4)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--limit", type=int, default=0, help="Render only first N highlights")
    ap.add_argument("--variants", nargs="*", default=["9x16"], choices=list(VARIANTS.keys()))
    args = ap.parse_args()
    ws = Path.cwd()
    hpath = ws / "data" / "story" / args.story.replace(" ", "_") / "highlights.json"
    if not hpath.exists():
        raise SystemExit(f"Missing highlights at {hpath}. Build highlights first.")
    data = _read_json(hpath)
    items = data.get("highlights", [])
    if args.limit and args.limit > 0:
        items = items[: args.limit]
    results: List[Dict[str, Any]] = []
    for it in items:
        for v in args.variants:
            results.append(render_one(ws, args.story, it, v))
    out_idx = ws / "data" / "outputs" / args.story.replace(" ", "_") / "highlights" / "index.json"
    out_idx.parent.mkdir(parents=True, exist_ok=True)
    out_idx.write_text(json.dumps({"story": args.story, "results": results}, indent=2), encoding="utf-8")
    print(f"Rendered {len(results)} highlight variants to {out_idx.parent}")


if __name__ == "__main__":
    main()
