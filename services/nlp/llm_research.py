"""
LLM-backed story research and synthesis (optional).

Produces a spoiler-safe "story bible" to guide planning and narration:
- premise, tone, themes
- key characters (roles, relationships)
- arcs and beats (early, spoiler-safe)
- content safety flags (violence, mature topics)
- pronunciation hints, proper nouns
- narration style cues, banned clichés

Safe by default:
- Disabled unless configs/research.yaml enabled or YTC_AI_RESEARCH=1
- No web requests unless allow_web=true (config or CLI) and whitelist matches
- Graceful dry-run when OPENAI_API_KEY missing
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from services.utils.io import ensure_dir, read_yaml


AI_CONFIG_PATH = Path("configs/research.yaml")
CACHE_DIR = Path("data/cache/llm_research")


def _hash_key(payload: Dict[str, Any]) -> str:
    s = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _cache_get(key: str) -> Optional[Dict[str, Any]]:
    p = CACHE_DIR / f"{key}.json"
    try:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def _cache_put(key: str, data: Dict[str, Any]) -> None:
    ensure_dir(CACHE_DIR)
    p = CACHE_DIR / f"{key}.json"
    try:
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


@dataclass
class ResearchSettings:
    enabled: bool = False
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    temperature: float = 0.4
    max_tokens: int = 900
    allow_web: bool = False
    whitelist: List[str] = None  # type: ignore
    system: str = (
        "You are a careful story analyst. Build a spoiler-safe story bible to guide motion comic videos. "
        "Do not copy text verbatim from sources. Avoid spoilers beyond early chapters."
    )

    @staticmethod
    def from_config() -> "ResearchSettings":
        cfg: Dict[str, Any] = {}
        if AI_CONFIG_PATH.exists():
            try:
                cfg = read_yaml(AI_CONFIG_PATH) or {}
            except Exception:
                cfg = {}
        env_on = os.environ.get("YTC_AI_RESEARCH", "0") == "1"
        enabled = bool(cfg.get("enabled", False) or env_on)
        wl = cfg.get("sources_whitelist", ["wikipedia.org", "dc.com", "marvel.com"]) or []
        return ResearchSettings(
            enabled=enabled,
            provider=str(cfg.get("provider", "openai")),
            model=str(cfg.get("model", "gpt-4o-mini")),
            temperature=float(cfg.get("temperature", 0.4)),
            max_tokens=int(cfg.get("max_tokens", 900)),
            allow_web=bool(cfg.get("allow_web", False)),
            whitelist=[str(x) for x in wl],
            system=str(cfg.get("system", ResearchSettings.system)),
        )


class StoryResearcher:
    def __init__(self, settings: Optional[ResearchSettings] = None) -> None:
        self.settings = settings or ResearchSettings.from_config()

    def enabled(self) -> bool:
        return self.settings.enabled

    def _openai_chat(self, messages: List[Dict[str, str]]) -> Optional[str]:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            return None
        base = os.environ.get("OPENAI_BASE", "https://api.openai.com/v1").rstrip("/")
        url = f"{base}/chat/completions"
        payload = {
            "model": self.settings.model,
            "temperature": self.settings.temperature,
            "max_tokens": self.settings.max_tokens,
            "messages": messages,
        }
        seed = os.environ.get("YTC_SEED", "").strip()
        if seed:
            payload["seed"] = seed
        key = _hash_key({"p": "openai", "m": self.settings.model, "messages": messages, "seed": seed})
        cached = _cache_get(key)
        if cached and "text" in cached:
            return str(cached["text"]) or None
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=45)
            if r.status_code != 200:
                return None
            data = r.json()
            text = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            if text:
                _cache_put(key, {"text": text, "ts": int(time.time())})
            return text or None
        except Exception:
            return None

    def _ollama_generate(self, prompt: str) -> Optional[str]:
        base = os.environ.get("OLLAMA_BASE", "http://localhost:11434").rstrip("/")
        model = os.environ.get("OLLAMA_MODEL", self.settings.model or "mistral")
        url = f"{base}/api/generate"
        payload = {"model": model, "prompt": prompt, "stream": False}
        seed = os.environ.get("YTC_SEED", "").strip()
        key = _hash_key({"p": "ollama", "m": model, "prompt": prompt, "seed": seed})
        cached = _cache_get(key)
        if cached and "text" in cached:
            return str(cached["text"]) or None
        try:
            r = requests.post(url, json=payload, timeout=45)
            if r.status_code != 200:
                return None
            data = r.json()
            text = (data.get("response") or "").strip()
            if text:
                _cache_put(key, {"text": text, "ts": int(time.time())})
            return text or None
        except Exception:
            return None

    def _gemini_generate(self, prompt: str) -> Optional[str]:
        api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
        if not api_key:
            return None
        model = self.settings.model or "gemini-1.5-pro"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        seed = os.environ.get("YTC_SEED", "").strip()
        key = _hash_key({"p": "gemini", "m": model, "prompt": prompt, "seed": seed})
        cached = _cache_get(key)
        if cached and "text" in cached:
            return str(cached["text"]) or None
        try:
            r = requests.post(url, json=payload, timeout=45)
            if r.status_code != 200:
                return None
            data = r.json()
            cands = data.get("candidates", [])
            if not cands:
                return None
            parts = cands[0].get("content", {}).get("parts", [])
            text = "".join([p.get("text", "") for p in parts]).strip()
            if text:
                _cache_put(key, {"text": text, "ts": int(time.time())})
            return text or None
        except Exception:
            return None

    def synthesize(self, story: str, local_context: Dict[str, Any], web_snippets: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
        if not self.enabled():
            return None
        parts = [
            f"Story: {story}",
            "Local context:",
            json.dumps(local_context, ensure_ascii=False)
        ]
        if web_snippets:
            parts.append("Web snippets (at most 3, paraphrase, no copying):")
            parts.extend([f"- {s[:800]}" for s in web_snippets[:3]])
        prompt = "\n".join(parts) + "\n\n" + (
            "Return a compact JSON with keys: premise, tone, themes, key_characters (name, role), "
            "alliances (pairs), early_beats (list of short phrases), spoiler_boundary (string), "
            "content_flags (list), pronunciation (name: hint), narration_style (banlist, cues), "
            "keywords (seo), taglines (list)."
        )
        sys = {"role": "system", "content": self.settings.system}
        seed = os.environ.get("YTC_SEED", "").strip()
        if seed:
            prompt = f"[seed:{seed}]\n" + prompt
        usr = {"role": "user", "content": prompt}
        provider = (self.settings.provider or "openai").lower()
        if provider == "openai":
            text = self._openai_chat([sys, usr])
        elif provider == "ollama":
            merged = f"System: {self.settings.system}\n\nUser: {prompt}"
            text = self._ollama_generate(merged)
        elif provider == "gemini":
            merged = f"{self.settings.system}\n\n{prompt}"
            text = self._gemini_generate(merged)
        else:
            text = None
        if not text:
            return None
        # Try to parse JSON content from model
        try:
            # If wrapped in code fence, strip
            t = text.strip()
            if t.startswith("```"):
                t = "\n".join([ln for ln in t.splitlines() if not ln.strip().startswith("```")])
            data = json.loads(t)
            return data
        except Exception:
            # Fallback: store raw text under a single key
            return {"raw": text}
