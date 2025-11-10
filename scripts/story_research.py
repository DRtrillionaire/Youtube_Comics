#!/usr/bin/env python3
"""
Story research CLI (optional).

Collects local signals (OCR topics, blurb) and optionally short web snippets,
then asks the LLM to synthesize a spoiler-safe story bible.

Outputs:
- data/story/<Story>/research.json
- data/story/<Story>/research.md (optional summary)

Safe defaults:
- No web by default; enable with --allow-web or configs/research.yaml
- Graceful when no API key is present (no LLM call, writes a stub)
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any, Dict, List

import requests

from services.utils.io import ensure_dir, read_yaml
from services.nlp.llm_research import StoryResearcher, ResearchSettings


def _story_dir(story: str) -> Path:
    return Path("data") / "story" / story.replace(" ", "_")


def _load_local_context(story: str) -> Dict[str, Any]:
    ctx: Dict[str, Any] = {"story": story}
    sdir = _story_dir(story)
    # Optional blurb
    blurb = (sdir / "blurb.txt")
    if blurb.exists():
        try:
            ctx["blurb"] = blurb.read_text(encoding="utf-8").strip()
        except Exception:
            pass
    # OCR topics
    ocr_dir = Path("data") / "ocr" / story.replace(" ", "_")
    topics = ocr_dir / "topics.json"
    if topics.exists():
        try:
            ctx["topics"] = json.loads(topics.read_text(encoding="utf-8"))
        except Exception:
            pass
    # Config story hints
    cfg = Path("configs/story.yaml")
    if cfg.exists():
        try:
            ctx["config_story"] = read_yaml(cfg)
        except Exception:
            pass
    return ctx


def _fetch_snippets(urls: List[str], whitelist: List[str]) -> List[str]:
    out: List[str] = []
    for u in urls:
        try:
            if not any(dom in u for dom in whitelist):
                continue
            r = requests.get(u, timeout=10)
            if r.status_code == 200:
                text = r.text
                # Trim to a size; LLM prompt asks to paraphrase
                out.append(text[:3000])
        except Exception:
            continue
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True, help="Story title, e.g., 'Infinite Crisis'")
    ap.add_argument("--urls", nargs="*", default=[], help="Optional URLs to include (whitelist enforced)")
    ap.add_argument("--allow-web", action="store_true", help="Allow fetching provided URLs if whitelisted")
    ap.add_argument("--write-md", action="store_true", help="Also write a markdown summary file")
    args = ap.parse_args()

    settings = ResearchSettings.from_config()
    if args.allow_web:
        settings.allow_web = True

    ctx = _load_local_context(args.story)
    snippets: List[str] = []
    if settings.allow_web and args.urls:
        snippets = _fetch_snippets(args.urls, settings.whitelist or [])

    researcher = StoryResearcher(settings)
    data: Dict[str, Any] = {}
    if researcher.enabled():
        res = researcher.synthesize(args.story, ctx, snippets)
        if isinstance(res, dict):
            data = res
    if not data:
        # Stub fallback with local-only signals
        data = {
            "premise": ctx.get("blurb", f"A high-stakes chapter in {args.story}."),
            "tone": ["heroic", "measured"],
            "themes": ["cost of power", "trust"],
            "key_characters": [],
            "alliances": [],
            "early_beats": [],
            "spoiler_boundary": "first episode only",
            "content_flags": [],
            "pronunciation": {},
            "narration_style": {"banlist": ["tension builds"], "cues": []},
            "keywords": [args.story, "motion comics", "shorts"],
            "taglines": [],
        }

    # Write outputs
    sdir = _story_dir(args.story)
    ensure_dir(sdir)
    (sdir / "research.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.write_md:
        md_lines = [f"# {args.story} — Story Bible (AI)", ""]
        for k in ["premise", "tone", "themes", "key_characters", "early_beats", "content_flags", "keywords", "taglines"]:
            v = data.get(k)
            md_lines.append(f"## {k}")
            if isinstance(v, list):
                for it in v:
                    md_lines.append(f"- {it}")
            else:
                md_lines.append(str(v))
            md_lines.append("")
        (sdir / "research.md").write_text("\n".join(md_lines), encoding="utf-8")

    print("OK")


if __name__ == "__main__":
    main()
