# Panel Segmentation CLI

Segment comic page images into ordered panels using OpenCV. Outputs per-page crops, a per-page JSON, a global index, and a JSONL log. CPU-only, deterministic, and resume-safe.

## Prerequisites

- Python 3.10+
- Virtualenv recommended (`python3 -m venv .venv && source .venv/bin/activate`)
- Packages: installed via `pip install -r requirements.txt`

## Usage

```bash
# Segment pages in data/pages/Infinite_Crisis into data/panels/Infinite_Crisis
python -m scripts.segment \
  --input data/pages/Infinite_Crisis \
  --out data/panels/Infinite_Crisis \
  --config configs/seg.yaml
```

## Outputs

- Crops: `data/panels/<Story>/<page_stem>/<page_stem>_pXX.png`
- Page JSON: `data/panels/<Story>/<page_stem>/index.json`
- Global Index: `data/panels/<Story>/panels_index.json`
- Logs: `logs/segment.jsonl`

## Notes

- Safe for laptops/desktops: uses CPU-only OpenCV (no GPU load).
- Deterministic: unchanged pages are skipped using SHA-256 content hashes.
- You can adjust detection behavior via `configs/seg.yaml`.
