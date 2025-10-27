#!/usr/bin/env python3
"""
Build a reviewer-friendly HTML kit for episodes or moments.
- Gathers mp4s, thumbnails, titles/descriptions/tags into data/review/<Story>/<kind>/<tag>
- Generates a self-contained index.html with embedded <video> players and a notes template (JSON)
Usage:
  python -m scripts.review_kit --story "Infinite Crisis" --kind short --source episodes --limit 2 --tag draft1
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from typing import Dict, Any, List


def load_index(ws: Path, story: str, kind: str, source: str) -> Dict[str, Any]:
    base = ws / "data" / "outputs" / story.replace(" ", "_") / kind / source
    idx = base / "index.json"
    if not idx.exists():
        raise SystemExit(f"Missing index at {idx}. Render {source} first.")
    return json.loads(idx.read_text())


def build_html(out_dir: Path, story: str, kind: str, items: List[Dict[str, Any]]) -> Path:
    html = [
        "<!doctype html>",
        "<html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>Review — {story} ({kind})</title>",
        "<style>body{font-family:-apple-system,system-ui,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:#0e0e14;color:#eee;padding:20px} .card{background:#161621;border:1px solid #24243a;border-radius:10px;margin:16px 0;padding:16px} .row{display:flex;gap:16px;flex-wrap:wrap} video{max-width:100%;height:auto;border-radius:8px} img.thumb{width:240px;border-radius:8px;border:1px solid #333} .meta{font-size:14px;opacity:.9} textarea{width:100%;min-height:90px;border-radius:8px;border:1px solid #333;background:#0f0f18;color:#eee;padding:8px} .title{font-size:18px;font-weight:600;margin:0 0 6px 0} .grid{display:grid;grid-template-columns: 260px 1fr; gap:16px} .badge{display:inline-block;background:#2b2b4a;padding:2px 8px;border-radius:6px;margin-right:8px} </style>",
        "</head><body>",
        f"<h1>Review — {story} <span class='badge'>{kind}</span></h1>",
        "<p>Notes: Use the text areas below; a JSON notes file is saved alongside this page.</p>",
    ]
    for it in items:
        title = it.get("title") or f"{story}"
        desc = it.get("description") or ""
        tags = it.get("tags") or []
        mp4 = it.get("mp4")
        thumb = it.get("thumbnail")
        idx = it.get("idx")
        html += [
            "<div class='card'>",
            f"<div class='title'>#{idx} — {title}</div>",
            "<div class='grid'>",
            f"<div>{f'<img class=\"thumb\" src=\"{thumb}\" />' if thumb else ''}</div>",
            "<div>",
            f"<video src='{mp4}' controls preload='metadata'></video>",
            f"<div class='meta'><strong>Tags:</strong> {', '.join(tags) if isinstance(tags,list) else tags}</div>",
            f"<div class='meta'><strong>Description:</strong><br>{desc}</div>",
            f"<div class='meta'><strong>File:</strong> {mp4}</div>",
            "<div><label>Reviewer notes:</label><textarea data-idx='{idx}' placeholder='What to tweak? pacing, narration tone, transitions, color, music...'></textarea></div>",
            "</div>",
            "</div>",
            "</div>",
        ]
    html += [
        "<script>\nconst btn = document.createElement('button');btn.textContent='Download Notes JSON';btn.style='margin-top:12px;padding:8px 12px;border-radius:8px;background:#2b2b4a;color:#fff;border:1px solid #3a3a66;cursor:pointer';document.body.appendChild(btn);btn.onclick=()=>{const notes=[...document.querySelectorAll('textarea')].map(t=>({idx:parseInt(t.dataset.idx),notes:t.value.trim()}));const blob=new Blob([JSON.stringify({notes},null,2)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='notes.json';a.click();};\n</script>",
        "</body></html>"
    ]
    out = out_dir / "index.html"
    out.write_text("\n".join(html))
    # Template notes file
    (out_dir / "notes.json").write_text(json.dumps({"notes": [{"idx": it.get("idx"), "notes": ""} for it in items]}, indent=2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--kind", required=True, choices=["short","medium"])
    ap.add_argument("--source", choices=["episodes","moments"], default="episodes")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag", default="draft")
    args = ap.parse_args()

    ws = Path.cwd()
    story = args.story
    kind = args.kind
    data = load_index(ws, story, kind, args.source)
    items = data.get("items", [])
    items = [it for it in items if it.get("ok") and it.get("mp4")]
    if args.limit and args.limit > 0:
        items = items[:args.limit]

    out_dir = ws / "data" / "review" / story.replace(" ", "_") / kind / args.tag
    out_dir.mkdir(parents=True, exist_ok=True)
    page = build_html(out_dir, story, kind, items)
    print(f"Review kit ready: {page}")


if __name__ == "__main__":
    main()
