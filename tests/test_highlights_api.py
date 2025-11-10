import json
from pathlib import Path
from fastapi.testclient import TestClient

# Import the existing app to exercise router wiring
from weekly_api import app


def setup_module(module):
    # Ensure a minimal highlights.json exists for a test story
    ws = Path.cwd()
    story = "Test_Story"
    out = ws / "data" / "story" / story
    out.mkdir(parents=True, exist_ok=True)
    (out / "highlights.json").write_text(json.dumps({
        "story": "Test Story",
        "seed": 123,
        "highlights": [
            {"id": "hl_0001", "start": 0, "end": 4, "score": 0.8, "keywords": ["battle"], "characters": ["Batman"]},
            {"id": "hl_0002", "start": 5, "end": 9, "score": 0.6, "keywords": ["reveal"], "characters": ["Superman"]},
        ]
    }, indent=2))


def test_list_highlights():
    client = TestClient(app)
    res = client.get("/api/highlights", params={"story": "Test Story"})
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 2
    assert any(it["id"] == "hl_0001" for it in data["items"]) 


def test_get_highlight():
    client = TestClient(app)
    res = client.get("/api/highlights/hl_0002", params={"story": "Test Story"})
    assert res.status_code == 200
    item = res.json()["item"]
    assert item["id"] == "hl_0002"
