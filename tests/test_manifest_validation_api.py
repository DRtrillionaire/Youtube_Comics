from fastapi.testclient import TestClient
from pathlib import Path
import json

from weekly_api import app


client = TestClient(app)


def _write_manifest(base: Path, variant: str, ok: bool = True, width: int = 1080, height: int = 1920, duration: float = 14.0):
    base.mkdir(parents=True, exist_ok=True)
    man = {
        "story": "Test Story",
        "id": "hl_t1",
        "variant": variant,
        "panels": ["/abs/p1.png", "/abs/p2.png", "/abs/p3.png"],
        "narration": "Test narration",
        "ssml": str(base / f"{variant}.ssml"),
        "audio": str(base / f"{variant}.mp3"),
        "captions": str(base / f"{variant}.srt"),
        "duration_target": duration,
        "video": {"width": width, "height": height, "duration": duration, "fps": 30.0},
        "ok": ok,
        "ffmpeg_tail": "",
    }
    (base / f"{variant}.manifest.json").write_text(json.dumps(man, indent=2), encoding="utf-8")
    # Create dummy mp4 so endpoint finds it (not a real video; validation doesn't probe it)
    (base / f"{variant}.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42mp41")


def test_enqueue_rejects_invalid_manifest(tmp_path, monkeypatch):
    # Prepare fake highlight output dir with bad resolution for 9x16
    ws = Path.cwd()
    base = ws / "data" / "outputs" / "Test_Story" / "highlights" / "hl_t1"
    # Wrong resolution for 9x16
    _write_manifest(base, "9x16", ok=True, width=1280, height=720, duration=12.0)
    res = client.post("/api/highlights/queue", json={"story": "Test Story", "id": "hl_t1", "variant": "9x16"})
    assert res.status_code == 422
    data = res.json()
    assert data["detail"]["message"] == "manifest validation failed"
    assert any("resolution" in p for p in data["detail"]["problems"]) 


def test_enqueue_accepts_valid_manifest(tmp_path, monkeypatch):
    ws = Path.cwd()
    base = ws / "data" / "outputs" / "Test_Story" / "highlights" / "hl_t2"
    _write_manifest(base, "9x16", ok=True, width=1080, height=1920, duration=14.0)
    res = client.post("/api/highlights/queue", json={"story": "Test Story", "id": "hl_t2", "variant": "9x16"})
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["data"]["id"] == "hl_t2"
