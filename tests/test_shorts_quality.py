from pathlib import Path
import json
from services.quality.shorts_quality import evaluate_manifest, gate


def _write_manifest(base: Path, variant: str, panels: int, duration: float, width: int, height: int, ok: bool = True, audio: bool = True, captions: bool = True):
    base.mkdir(parents=True, exist_ok=True)
    man = {
        "story": "Quality Story",
        "id": "hl_q1",
        "variant": variant,
        "panels": [f"/x/p{i}.png" for i in range(panels)],
        "narration": "A moment",
        "audio": "/audio.mp3" if audio else None,
        "captions": "/caps.srt" if captions else None,
        "duration_target": duration,
        "video": {"width": width, "height": height, "duration": duration, "fps": 30.0},
        "ok": ok,
        "ffmpeg_tail": "",
    }
    (base / f"{variant}.manifest.json").write_text(json.dumps(man), encoding="utf-8")
    return base / f"{variant}.manifest.json"


def test_quality_pass(tmp_path):
    m = _write_manifest(tmp_path, "9x16", panels=5, duration=14.0, width=1080, height=1920)
    report = evaluate_manifest(m)
    assert report.overall_pass is True
    assert not report.problems
    allowed, rep = gate(m)
    assert allowed is True


def test_quality_fail_duration(tmp_path):
    m = _write_manifest(tmp_path, "9x16", panels=5, duration=3.0, width=1080, height=1920)
    report = evaluate_manifest(m)
    assert report.overall_pass is False
    assert any("duration" in p for p in report.problems)
    allowed, rep = gate(m)
    assert allowed is False


def test_quality_fail_panels(tmp_path):
    m = _write_manifest(tmp_path, "9x16", panels=1, duration=12.0, width=1080, height=1920)
    report = evaluate_manifest(m)
    assert report.overall_pass is False
    assert any("too few panels" in p for p in report.problems)
    allowed, rep = gate(m)
    assert allowed is False
