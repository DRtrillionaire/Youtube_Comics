"""
LLM-backed narration helpers (optional).

Goals:
- Provide an optional AI path for panel/beat narration.
- Graceful dry-run when no API key is present (never blocks pipeline).
- Deterministic filesystem cache keyed by prompt to avoid repeat calls.

Provider: OpenAI (chat completions) via HTTP requests. No SDK required.
Env:
- OPENAI_API_KEY: required to actually call the API
- OPENAI_BASE: optional base URL (default https://api.openai.com/v1)
- YTC_AI_NARRATION: "1" to force-enable; otherwise use configs/ai.yaml
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from services.utils.io import ensure_dir, read_yaml


AI_CONFIG_PATH = Path("configs/ai.yaml")
CACHE_DIR = Path("data/cache/llm")


def _load_ai_config() -> Dict[str, Any]:
    if AI_CONFIG_PATH.exists():
        try:
            return read_yaml(AI_CONFIG_PATH) or {}
        except Exception:
            return {}
    return {}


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
class AISettings:
    enabled: bool = False
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    temperature: float = 0.6
    max_tokens: int = 180
    system: str = (
        "You are a concise, human-sounding narrator for motion comics. "
        "Use present tense, avoid clichés, do not mention cameras or panels. "
        "Keep lines short and readable for subtitles."
    )

    @staticmethod
    def from_config() -> "AISettings":
        cfg = _load_ai_config()
        env_on = os.environ.get("YTC_AI_NARRATION", "0") == "1"
        enabled = bool(cfg.get("enabled", False) or env_on)
        return AISettings(
            enabled=enabled,
            provider=str(cfg.get("provider", "openai")),
            model=str(cfg.get("model", "gpt-4o-mini")),
            temperature=float(cfg.get("temperature", 0.6)),
            max_tokens=int(cfg.get("max_tokens", 180)),
            system=str(cfg.get("system", AISettings.system)),
        )


class AINarrator:
    def __init__(self, settings: Optional[AISettings] = None) -> None:
        self.settings = settings or AISettings.from_config()

    def enabled(self) -> bool:
        return self.settings.enabled

    def _openai_chat(self, messages: List[Dict[str, str]]) -> Optional[str]:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            # Dry-run: no key -> return None, caller should fallback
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
            payload["seed"] = seed  # may be ignored by provider; still influences cache key
        key = _hash_key({"p": "openai", "m": self.settings.model, "messages": messages, "seed": seed})
        # Cache lookup
        cached = _cache_get(key)
        if cached and "text" in cached:
            return str(cached["text"]) or None
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=30)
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
            r = requests.post(url, json=payload, timeout=30)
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
        # Text-only simple generation; visual handled in vision module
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
            r = requests.post(url, json=payload, timeout=30)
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

    def generate(self, prompt: str) -> Optional[str]:
        """Lowest-level generate helper with system + user messages.
        Returns None if disabled or on error; caller should fallback.
        """
        if not self.enabled():
            return None
        sys = {"role": "system", "content": self.settings.system}
        seed = os.environ.get("YTC_SEED", "").strip()
        if seed:
            prompt = f"[seed:{seed}]\n" + prompt
        usr = {"role": "user", "content": prompt}
        provider = (self.settings.provider or "openai").lower()
        if provider == "openai":
            return self._openai_chat([sys, usr])
        if provider == "ollama":
            merged = f"System: {self.settings.system}\n\nUser: {prompt}"
            return self._ollama_generate(merged)
        if provider == "gemini":
            merged = f"{self.settings.system}\n\n{prompt}"
            return self._gemini_generate(merged)
        return None

    # Convenience wrappers -------------------------------------------------
    def describe_panels(self, story: str, kind: str, cues: Dict[str, Any]) -> Optional[str]:
        """Ask the LLM for 1–2 short lines describing visible mood and motion.
        cues: { "avg_s": float, "avg_v": float, "avg_c": float, "avg_e": float, "face": float }
        """
        prompt = (
            f"Story: {story}\n"
            f"Kind: {kind}\n"
            f"Cues: saturation={cues.get('avg_s', 0):.2f}, brightness={cues.get('avg_v', 0):.2f}, "
            f"contrast={cues.get('avg_c', 0):.2f}, edges={cues.get('avg_e', 0):.2f}, faces={cues.get('face', 0):.2f}\n\n"
            "Write 1–2 short present-tense lines that read well as voiceover and subtitles. "
            "Avoid camera words, keep concrete and visual."
        )
        return self.generate(prompt)

    def describe_beats(self, story: str, cues_per_panel: List[Dict[str, float]], limit: Optional[int] = None) -> Optional[List[str]]:
        use_n = len(cues_per_panel)
        if isinstance(limit, int) and limit > 0:
            use_n = min(use_n, limit)
        desc = "; ".join(
            [
                f"s={c.get('s',0):.2f},v={c.get('v',0):.2f},c={c.get('c',0):.2f},e={c.get('e',0):.2f},face={c.get('f',0):.2f}"
                for c in cues_per_panel[:use_n]
            ]
        )
        prompt = (
            f"Story: {story}\n"
            f"Panels (up to {use_n}): {desc}\n\n"
            "Write one short present-tense beat line per panel, as a list. "
            "Keep each line concise and readable for captions. Avoid camera language."
        )
        text = self.generate(prompt)
        if not text:
            return None
        # Split into lines, strip bullets
        raw = [ln.strip("- •* ").strip() for ln in text.splitlines() if ln.strip()]
        return [ln for ln in raw if ln]
