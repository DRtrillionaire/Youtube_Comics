"""
Optional multimodal visual + semantic understanding via LLMs.
Use cases: panel-level tags, mood cues, object/action hints.

Providers:
- OpenAI GPT-4o (images as base64) — requires OPENAI_API_KEY
- Gemini 1.5 Pro (images in generateContent) — requires GOOGLE_API_KEY

Disabled by default — controlled via configs/vision_ai.yaml or env YTC_AI_VISUAL=1.
Writes cache under data/cache/llm_visual.
"""
from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from services.utils.io import ensure_dir, read_yaml


CACHE_DIR = Path("data/cache/llm_visual")
CFG_PATH = Path("configs/vision_ai.yaml")


def _b64_image(path: Path) -> str:
    b = path.read_bytes()
    return base64.b64encode(b).decode("utf-8")


def _cache_key(payload: Dict[str, Any]) -> str:
    import hashlib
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
class VisualAISettings:
    enabled: bool = False
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    max_tokens: int = 300
    temperature: float = 0.2
    system: str = (
        "You analyze comic panels. Return concise JSON: tags (3-6 nouns/verbs), mood (1-2 words), "
        "actions (2-4 short phrases), legibility (0-1). Avoid spoilers, no character names."
    )

    @staticmethod
    def from_config() -> "VisualAISettings":
        cfg = {}
        if CFG_PATH.exists():
            try:
                cfg = read_yaml(CFG_PATH) or {}
            except Exception:
                cfg = {}
        env_on = os.environ.get("YTC_AI_VISUAL", "0") == "1"
        enabled = bool(cfg.get("enabled", False) or env_on)
        return VisualAISettings(
            enabled=enabled,
            provider=str(cfg.get("provider", "openai")),
            model=str(cfg.get("model", "gpt-4o-mini")),
            max_tokens=int(cfg.get("max_tokens", 300)),
            temperature=float(cfg.get("temperature", 0.2)),
            system=str(cfg.get("system", VisualAISettings.system)),
        )


class VisualAI:
    def __init__(self, settings: Optional[VisualAISettings] = None) -> None:
        self.settings = settings or VisualAISettings.from_config()

    def enabled(self) -> bool:
        return self.settings.enabled

    def analyze_panel(self, img_path: Path) -> Optional[Dict[str, Any]]:
        if not self.enabled():
            return None
        provider = (self.settings.provider or "openai").lower()
        if provider == "openai":
            return self._openai_vision(img_path)
        if provider == "gemini":
            return self._gemini_vision(img_path)
        return None

    def _openai_vision(self, img_path: Path) -> Optional[Dict[str, Any]]:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            return None
        base = os.environ.get("OPENAI_BASE", "https://api.openai.com/v1").rstrip("/")
        url = f"{base}/chat/completions"
        b64 = _b64_image(img_path)
        seed = os.environ.get("YTC_SEED", "").strip()
        messages = [
            {"role": "system", "content": self.settings.system},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": (f"[seed:{seed}] " if seed else "") + "Return compact JSON as specified."},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64}"}
                    }
                ],
            },
        ]
        payload = {
            "model": self.settings.model,
            "temperature": self.settings.temperature,
            "max_tokens": self.settings.max_tokens,
            "messages": messages,
        }
        key = _cache_key({"p": "openai", "m": self.settings.model, "img": str(img_path), "seed": seed})
        cached = _cache_get(key)
        if cached and "json" in cached:
            return cached["json"]
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=45)
            if r.status_code != 200:
                return None
            data = r.json()
            text = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            if not text:
                return None
            # Try JSON parse
            try:
                if text.startswith("```"):
                    text = "\n".join([ln for ln in text.splitlines() if not ln.strip().startswith("```")])
                obj = json.loads(text)
            except Exception:
                obj = {"raw": text}
            _cache_put(key, {"json": obj, "ts": int(time.time())})
            return obj
        except Exception:
            return None

    def _gemini_vision(self, img_path: Path) -> Optional[Dict[str, Any]]:
        api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
        if not api_key:
            return None
        model = self.settings.model or "gemini-1.5-pro"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        b64 = _b64_image(img_path)
        seed = os.environ.get("YTC_SEED", "").strip()
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": (f"[seed:{seed}] " if seed else "") + self.settings.system + "\nReturn compact JSON."},
                        {
                            "inline_data": {
                                "mime_type": "image/png",
                                "data": b64,
                            }
                        },
                    ]
                }
            ]
        }
        key = _cache_key({"p": "gemini", "m": model, "img": str(img_path), "seed": seed})
        cached = _cache_get(key)
        if cached and "json" in cached:
            return cached["json"]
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
            if not text:
                return None
            try:
                if text.startswith("```"):
                    text = "\n".join([ln for ln in text.splitlines() if not ln.strip().startswith("```")])
                obj = json.loads(text)
            except Exception:
                obj = {"raw": text}
            _cache_put(key, {"json": obj, "ts": int(time.time())})
            return obj
        except Exception:
            return None
