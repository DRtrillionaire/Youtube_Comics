# 🎬 Motion Comic Studio

Production-grade pipeline to turn comic storylines into episodic motion-comics (shorts and medium videos) with human-sounding narration, beat-aware planning, OpenCV panel segmentation, optional OCR-driven pacing, TTS + captions, and ffmpeg assembly.

Key goals:

- Never stall: deterministic, resume-safe, idempotent
- Watchable: legible captions, cinematic polish, music ducking (scaffolded)
- Legal: commentary mode, no DRM circumvention, complete logs

## Quick start

```bash
# 1) Create venv and install deps
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2) Segment panels (CPU-only, safe)
python -m scripts.segment \
  --input data/pages/Infinite_Crisis \
  --out data/panels/Infinite_Crisis \
  --config configs/seg.yaml \
  --limit 3

# 3) (Optional) OCR + topics, then build pacing
python -m scripts.ocr_topics \
  --panels data/panels/Infinite_Crisis \
  --out data/ocr/Infinite_Crisis \
  --limit 3 \
  --lang eng
python -m scripts.build_pacing --story "Infinite Crisis"   # writes pacing.json

# (Optional) Visual semantics with GPT-4o/Gemini (sample first N panels)
python -m scripts.visual_semantics --story "Infinite Crisis" --kind short --limit 12

# (Optional) Build interest scores from OCR + research keywords
python -m scripts.build_interest --story "Infinite Crisis"

# 4) Beats + plan (shorts ~15s)
python -m scripts.story_understanding --story "Infinite Crisis" --kind short
python -m scripts.arc_planner \
  --story "Infinite Crisis" \
  --kind short \
  --target 15 \
  --use-beats \
  --use-ocr \
  --use-research \
  --use-interest \
  --max_eps 6

# 5) Render a couple episodes (writes SSML + manifest per episode)
python -m scripts.render_episodes --story "Infinite Crisis" --kind short --limit 2
```

Tip: To disable OCR pacing during render, set `YTC_USE_PACING=0`.

## Multi‑model setup (safe & modular)

- Visual + semantic understanding (optional):
  - Config: `configs/vision_ai.yaml` (disabled by default)
  - Providers: OpenAI GPT‑4o / Gemini 1.5 Pro
  - Env: `YTC_AI_VISUAL=1`, plus `OPENAI_API_KEY` or `GOOGLE_API_KEY`
  - CLI: `scripts.visual_semantics` → writes `data/story/<Story>/visual.json`

- Narration/commentary shaping:
  - Config: `configs/ai.yaml` (disabled by default)
  - Provider options: `openai` (cloud), `gemini` (cloud), `ollama` (local Mistral/Gemma)
  - Env toggles: `YTC_AI_NARRATION=1`, `OPENAI_API_KEY` or `GOOGLE_API_KEY`; for local fallback: `OLLAMA_MODEL`, `OLLAMA_BASE`
  - Determinism: optional `YTC_SEED` influences caching keys and prompts

- Story research (spoiler‑safe): see `configs/research.yaml` and `scripts.story_research`

- TTS kept separate:
  - Default Edge‑TTS via `scripts/tts_local.py` (SSML optional via `YTC_TTS_SSML=1`)
  - Optional ElevenLabs provider can be added alongside without changing narration logic

## Deterministic artifacts and SSML

- Per‑episode files (under `data/outputs/.../episodes`):
  - `<base>.ssml` — the exact SSML or raw text sent to TTS
  - `<base>.manifest.json` — panels, durations, narration text, SSML path, TTS settings, and relevant env (seed/pacing)
- Caching:
  - All LLM calls cached by hashed payloads in `data/cache/llm*` directories
  - Set `YTC_SEED` to stabilize prompt variants and cache keys when re‑prompting

## Core structure

- `scripts/`
  - `segment.py` — OpenCV panel segmentation CLI (CPU-only)
  - `ocr_topics.py` — OCR panels (pytesseract if installed), compute TF‑IDF topics
  - `build_pacing.py` — Convert OCR text to per-panel `pacing.json`
  - `build_interest.py` — Compute per-panel interest from OCR texts and research keywords
  - `visual_semantics.py` — Multimodal visual semantics via GPT‑4o/Gemini (optional)
  - `build_highlights.py` — Rank cinematic highlight windows (edge + interest + cast)
  - `render_highlights.py` — Render multi-aspect highlight variants (9:16, 16:9, 1:1)
  - `story_understanding.py` — Derive `beats.json` (visual+text deltas)
  - `arc_planner.py` — Build `plan.json` (beats/panels/time), supports `--use-ocr`, `--use-research`, `--use-interest`
  - `render_episodes.py` — Assemble episodes (ffmpeg), TTS, captions, thumbs; writes SSML + manifest
  - `episodic_narrator.py` and `scene_narrator.py` — Humanized narration with style config
  - `cleanup.py` — Safe, dry-run cleanup of generated artifacts
  - `story_research.py` — Optional AI story bible synthesis (spoiler-safe)
- `services/` — cv, nlp, vision, audio, utils modules
- `configs/` — seg.yaml, pacing.yaml, narration.yaml, research.yaml, vision_ai.yaml, presets, youtube configs
- `data/` — generated outputs (heavier subfolders are gitignored)
- `docs/` — extra docs; legacy README preserved as `README_LEGACY.md`

## Notable configs

- `configs/seg.yaml` — panel segmentation params
- `configs/pacing.yaml` — OCR-to-seconds tuning
- `configs/narration.yaml` — banlist + synonym pools for non-repetitive narration
- `configs/research.yaml` — AI research settings, web whitelist, system prompt
- `configs/vision_ai.yaml` — visual AI provider/config

## Optional AI story research & interest

## Highlights engine (new)

Create a ranked bank of cinematic highlight windows and render platform variants.

1) Build highlights (deterministic with optional seed)

```bash
python -m scripts.build_highlights --story "Infinite Crisis" --top-k 100 --seed 4242
```

This writes `data/story/<Story>/highlights.json` with items like:

```json
{
  "id": "hl_0001",
  "start": 23,
  "end": 29,
  "score": 0.81,
  "keywords": ["betrayal","battle"],
  "characters": ["Batman","Wonder Woman"],
  "rationale": "edge+interest spike with core cast",
  "confidence": 0.76
}
```

2) Render variants (vertical + horizontal):

```bash
python -m scripts.render_highlights --story "Infinite Crisis" --limit 6 --variants 9x16 16x9
```

Outputs per highlight id under `data/outputs/<Story>/highlights/<id>/`:

- `<variant>.mp4`, `<variant>.srt`, `<variant>.ssml`, `<variant>.manifest.json`
- Index written at `data/outputs/<Story>/highlights/index.json`

Notes:

- Narration uses a consistent commentary tone and SSML pacing.
- Audio is LUFS-normalized; video includes Ken Burns motion and gentle color EQ.

- Research: `scripts.story_research` → `data/story/<Story>/research.json`
- Interest: `scripts.build_interest` → `data/story/<Story>/interest.json`
- Planner flags: `--use-research`, `--use-interest`

## Notes

- CPU-only segmentation and OCR runners; ffmpeg used for final assembly
- Deterministic hashing and skip-unchanged to protect hardware and time
- Add Homebrew tesseract to enable OCR on macOS (optional)

For details on segmentation, see `docs/README_SEGMENT.md`.
