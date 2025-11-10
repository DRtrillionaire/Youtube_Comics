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
import hashlib
import re

from services.utils.io import read_yaml


def _load_style() -> Dict[str, Any]:
    cfg_path = Path("configs/narration.yaml")
    if cfg_path.exists():
        try:
            return read_yaml(cfg_path) or {}
        except Exception:
            return {}
    return {}


_STYLE = _load_style()

def _hash_pick(items: List[str], salt: str) -> str:
    if not items:
        return ""
    h = hashlib.sha256(salt.encode("utf-8")).digest()
    return items[h[0] % len(items)]

def _ban(line: str) -> str:
    banned = [s.lower() for s in _STYLE.get("banned", [])]
    low = line.lower()
    if any(b in low for b in banned):
        # Minimal neutral fallback
        return "This moment sets the tone."
    return line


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
    research_file = ws / "data" / "story" / story.replace(" ", "_") / "research.json"
    try:
        # Prefer AI research (premise) if available
        if research_file.exists():
            import json
            data = json.loads(research_file.read_text(encoding="utf-8"))
            premise = str(data.get("premise", "")).strip()
            if premise:
                return premise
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
    # Avoid overused 'tension' phrasing by default
    return (
        "A turning point draws powerful figures onto a collision course. Pressure mounts, secrets surface, "
        "and every choice carries weight."
    )


def episode_opening(analysis: Dict[str, Any]) -> str:
    story = analysis.get("story", "The Story")
    chars = analysis.get("characters", [])
    brief = (os.environ.get("YTC_EP_INTRO_BRIEF", "0") == "1")
    blurb = _load_story_blurb(analysis)
    featured = _list_chars(chars, 5)
    # Style-driven leads
    ep_leads = _STYLE.get("ep_leads", ["Welcome to", "We step into", "This is"]) 
    lead = _hash_pick(ep_leads, f"lead:{story}") or "Welcome to"
    if brief:
        # 1–2 concise lines, but with clearer premise and a broader cast
        line = f"{story}. {blurb} Lead players include {featured}."
        return _ban(line)
    # Fuller opener with premise, stakes, and cast — no panel/page talk
    line = (
        f"{lead} {story}. {blurb} "
        f"At the heart of it are {featured}, each facing impossible decisions with consequences that echo far beyond themselves."
    )
    return _ban(line)


def previously_on(prev_summary: str) -> str:
    if not prev_summary:
        return ""
    brief = (os.environ.get("YTC_EP_INTRO_BRIEF", "0") == "1")
    text = prev_summary.strip()
    prev_leads = _STYLE.get("previously_leads", ["Previously", "Before this moment", "Last time"]) 
    lead = _hash_pick(prev_leads, f"prev:{len(text)}") or "Previously"
    if brief:
        return _ban(f"{lead}: {text.split('—')[0]}...")
    return _ban(f"{lead}: {text}")


def episode_summary(story: str, arc: str, start: int, end: int) -> str:
    """High-level chapter summary — avoids mentioning panel counts.
    For deeper beat-calls we'd need OCR/script parsing.
    """
    arc_word = arc if arc else "the story"
    verbs = _STYLE.get("summary_verbs", ["moves further through", "drives forward in", "pushes deeper into"]) 
    stakes = _STYLE.get("stakes_terms", ["pressure and cost"]) 
    v = _hash_pick(verbs, f"sum:{story}:{arc}:{start}:{end}") or "moves further through"
    st = _hash_pick(stakes, f"stk:{story}:{arc}") or "pressure and cost"
    line = f"This chapter {v} {arc_word.lower()}, as options narrow. Every choice carries {st}."
    return _ban(line)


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
    # Avoid repeating essentially the same sentence twice between 'Previously' and current summary
    def _norm(t: str) -> List[str]:
        return re.findall(r"\w+", t.lower())
    if prev:
        a = set(_norm(prev))
        b = set(_norm(summ))
        sim = (len(a & b) / float(max(1, len(a | b)))) if (a or b) else 0.0
        core = prev if sim >= 0.6 else _join_sentences([prev, summ])
    else:
        core = summ
    return _join_sentences([core] + lines)
