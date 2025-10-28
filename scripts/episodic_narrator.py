#!/usr/bin/env python3
"""
Episodic narrator: generates cohesive narration across episodes.
- Episode 1: setup, premise, main characters, stakes
- Subsequent episodes: short "Previously..." then present-tense scene continuation

No external LLMs; uses templates with story analysis and arc/planner info.
"""
from __future__ import annotations
from typing import Dict, Any, List, Optional
from pathlib import Path
import os
from .scene_narrator import describe_beats


def _prioritized_chars(all_chars: List[str], limit: int = 5) -> List[str]:
    """Pick featured characters with optional override and sensible DC defaults.
    - Env override: YTC_FEATURED_CHARACTERS="name1,name2,..."
    - Otherwise prioritize DC core if present, then fill from analysis list.
    """
    override = os.environ.get("YTC_FEATURED_CHARACTERS", "").strip()
    if override:
        sel = [c.strip() for c in override.split(",") if c.strip()]
        return [c for c in sel][:limit]
    # DC core priority (covers Crisis-era mains)
    core = [
        "superman", "batman", "wonder woman", "flash", "green lantern",
        "nightwing", "power girl", "superboy", "martian manhunter",
        "green arrow", "lex luthor", "deathstroke"
    ]
    picked: List[str] = []
    # Add prioritized in order if found
    lc = [c.lower() for c in all_chars]
    for c in core:
        if c in lc and c not in picked:
            picked.append(c)
        if len(picked) >= limit:
            break
    # Fill remaining from provided list
    for c in all_chars:
        cl = c.lower()
        if cl not in picked:
            picked.append(cl)
        if len(picked) >= limit:
            break
    return [c.title() for c in picked[:limit]]


def _list_chars(chars: List[str], limit: int = 5) -> str:
    sel = _prioritized_chars(chars, limit)
    if not sel:
        return "key heroes"
    if len(sel) == 1:
        return sel[0]
    return ", ".join(c for c in sel[:-1]) + f" and {sel[-1]}"


def _load_story_blurb(analysis: Dict[str, Any]) -> str:
    """Load an optional story blurb from env or file; else return a safe generic.
    - Env: YTC_STORY_BLURB
    - File: data/story/<Story>/blurb.txt
    - Fallback: generic high-level premise language (no spoilers, no panel counts)
    """
    env_blurb = os.environ.get("YTC_STORY_BLURB", "").strip()
    if env_blurb:
        return env_blurb
    story = analysis.get("story", "The Story")
    ws = Path.cwd()
    blurb_file = ws / "data" / "story" / story.replace(" ", "_") / "blurb.txt"
    try:
        if blurb_file.exists():
            text = blurb_file.read_text(encoding="utf-8").strip()
            if text:
                return text
    except Exception:
        pass
    # Generic, story-aware fallback phrasing (keeps it universal and safe)
    s = story.lower()
    if "crisis" in s:
        return (
            "A universe-spanning catastrophe fractures alliances and forces heroes and villains alike to confront the cost of saving their world. "
            "Trust is fragile, motives clash, and every choice reshapes the fate of countless lives."
        )
    return (
        "A turning point draws powerful figures onto a collision course. Tensions rise, secrets surface, "
        "and the stakes grow with each hard choice."
    )


def episode_opening(analysis: Dict[str, Any]) -> str:
    story = analysis.get("story", "The Story")
    chars = analysis.get("characters", [])
    brief = (os.environ.get("YTC_EP_INTRO_BRIEF", "0") == "1")
    blurb = _load_story_blurb(analysis)
    featured = _list_chars(chars, 5)
    if brief:
        # 1–2 concise lines, but with clearer premise and a broader cast
        return (
            f"{story}. {blurb} Lead players include {featured}."
        )
    # Fuller opener with premise, stakes, and cast — no panel/page talk
    return (
        f"Welcome to {story}. {blurb} "
        f"At the heart of it are {featured}, each facing impossible decisions with consequences that echo far beyond themselves."
    )


def previously_on(prev_summary: str) -> str:
    if not prev_summary:
        return ""
    brief = (os.environ.get("YTC_EP_INTRO_BRIEF", "0") == "1")
    text = prev_summary.strip()
    if brief:
        return f"Previously: {text.split('—')[0]}..."
    return f"Previously: {text}"


def episode_summary(story: str, arc: str, start: int, end: int) -> str:
    """High-level chapter summary — avoids mentioning panel counts.
    For deeper beat-calls we'd need OCR/script parsing.
    """
    arc_word = arc if arc else "the story"
    return (
        f"This chapter pushes deeper into {arc_word.lower()}, as tensions escalate and options close. "
        f"All paths carry a price."
    )


def _join_sentences(parts: List[str]) -> str:
    return " ".join([p.strip().rstrip(" .") + "." for p in parts if p and p.strip()])


def narrate_episode(
    analysis: Dict[str, Any],
    episode: Dict[str, Any],
    prev_ep_summary: str,
    panels: Optional[List[Path]] = None,
    kind: Optional[str] = None,
) -> str:
    story = analysis.get("story", "The Story")
    idx = int(episode.get("idx", 1))
    arc = str(episode.get("arc") or "Story")
    start = int(episode.get("start", 0))
    end = int(episode.get("end", 0))
    # Generate concise beat lines tied to visible panels (favor shorts)
    beat_limit = None
    if kind == "short":
        beat_limit = 3  # keep narration lean for shorts
    lines = describe_beats(panels or [], limit=beat_limit) if panels else []

    if idx == 1:
        # Opening establishes premise and cast, then orients this episode, followed by 1–3 visual beat lines
        lead = episode_opening(analysis)
        orient = (
            "This first moment eases us in — trust is tested and motives show at the edges."
        )
        return _join_sentences([lead, orient] + lines)
    # Subsequent episodes: a human, not robotic, callback plus forward-looking summary, then beat lines
    prev = previously_on(prev_ep_summary)
    summ = episode_summary(story, arc, start, end)
    core = _join_sentences([prev, summ]) if prev else summ
    return _join_sentences([core] + lines)
