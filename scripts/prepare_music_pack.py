#!/usr/bin/env python3
"""
Synthesize a small, royalty-free background music pack using ffmpeg filters.

Tracks (approx 3 minutes each):
  - heroic.mp3   (bright major pad + gentle arpeggio)
  - tense.mp3    (low drone + pulse)
  - mystery.mp3  (minor pad + tremolo)
  - calm.mp3     (soft warm pad)

Outputs written to assets/music and a metadata.json describing moods.
"""
from __future__ import annotations
import subprocess
from pathlib import Path
import json


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True)


def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def make_heroic(out: Path, dur: int = 120):
    # Bright pad with gentle movement
    af = (
        f"sine=frequency=220:duration={dur}:sample_rate=44100,"
        f"volume=0.5,chorus=0.5:0.9:55:0.4:0.25:2,treble=g=2,"
        f"tremolo=f=2.0:d=0.6,aecho=0.8:0.88:6:0.4[ao]"
    )
    run(["ffmpeg","-y",
         "-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=44100",
         "-filter_complex", af,
        "-map","[ao]","-c:a","aac","-b:a","192k",str(out)])


def make_tense(out: Path, dur: int = 120):
    # Low drone with subtle pulse
    af = (
        f"sine=frequency=65:duration={dur}:sample_rate=44100,"
        f"volume=0.6,lowpass=f=1500,tremolo=f=0.6:d=0.9,aecho=0.6:0.7:20:0.3[ao]"
    )
    run(["ffmpeg","-y",
         "-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=44100",
         "-filter_complex", af,
        "-map","[ao]","-c:a","aac","-b:a","192k",str(out)])


def make_mystery(out: Path, dur: int = 120):
    # Minor tone with phaser and tremolo
    af = (
        f"sine=frequency=196:duration={dur}:sample_rate=44100,"
        f"volume=0.5,tremolo=f=4.0:d=0.4,aphaser=in_gain=0.4:out_gain=0.74:delay=4:decay=0.6:speed=0.5:type=t,"
        f"aecho=0.5:0.7:12:0.2[ao]"
    )
    run(["ffmpeg","-y",
         "-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=44100",
         "-filter_complex", af,
        "-map","[ao]","-c:a","aac","-b:a","192k",str(out)])


def make_calm(out: Path, dur: int = 120):
    # Warm pad with chorus and lowpass
    af = (
        f"sine=frequency=174.61:duration={dur}:sample_rate=44100,"
        f"volume=0.5,lowpass=f=1800,chorus=0.6:0.8:40:0.4:0.25:2,aecho=0.4:0.6:8:0.3[ao]"
    )
    run(["ffmpeg","-y",
         "-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=44100",
         "-filter_complex", af,
        "-map","[ao]","-c:a","aac","-b:a","192k",str(out)])


def main():
    ws = Path.cwd()
    music_dir = ws / "assets" / "music"
    ensure_dir(music_dir)
    # Generate tracks
    tracks = {
        "heroic": music_dir / "heroic.m4a",
        "tense": music_dir / "tense.m4a",
        "mystery": music_dir / "mystery.m4a",
        "calm": music_dir / "calm.m4a",
    }
    makers = {
        "heroic": make_heroic,
        "tense": make_tense,
        "mystery": make_mystery,
        "calm": make_calm,
    }
    for name, path in tracks.items():
        if not path.exists():
            makers[name](path)
    meta = {
        "tracks": {
            name: {"path": str(path), "mood": name} for name, path in tracks.items()
        }
    }
    (music_dir / "metadata.json").write_text(json.dumps(meta, indent=2))
    print("Music pack ready:", music_dir)


if __name__ == "__main__":
    main()
