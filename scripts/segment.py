#!/usr/bin/env python3
"""
CLI for panel segmentation.
Usage:
    python -m scripts.segment --input data/pages/<Story> --out data/panels/<Story> --config configs/seg.yaml

- Deterministic and idempotent: hashes per page and panel.
- Writes:
    data/panels/<Story>/<page_id>/panel_XX.png
    data/panels/<Story>/panels_index.json
- Logs JSONL to logs/segment.jsonl
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from typing import Dict, Any, List
import time
import hashlib

import yaml  # type: ignore
from services.cv.panel_seg import segment_page, crop_panels
from services.utils.io import load_image_cv, sha256_file, ensure_dir, save_image


def _write_jsonl(path: Path, record: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _hash_cv_image(img) -> str:
    # Expect img as numpy array (BGR)
    return hashlib.sha256(img.tobytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', required=True, help='Folder of page images (PNG/JPG)')
    ap.add_argument('--out', required=True, help='Output panels root (data/panels/<Story>)')
    ap.add_argument('--config', default='configs/seg.yaml')
    ap.add_argument('--story', default=None, help='Optional story name to record in index')
    args = ap.parse_args()

    pages_dir = Path(args.input)
    out_root = Path(args.out)
    cfg = yaml.safe_load(Path(args.config).read_text()) if Path(args.config).exists() else {}

    index_path = out_root / 'panels_index.json'
    old_index = {}
    if index_path.exists():
        try:
            old_index = json.loads(index_path.read_text())
        except Exception:
            old_index = {}
    index: Dict[str, Any] = {'story': args.story or pages_dir.name, 'pages': []}

    caps = {
        'ffmpeg': bool(Path('/usr/local/bin/ffmpeg').exists() or Path('/opt/homebrew/bin/ffmpeg').exists()),
        'tesseract': bool(Path('/usr/local/bin/tesseract').exists() or Path('/opt/homebrew/bin/tesseract').exists()),
    }
    log_path = Path('logs') / 'segment.jsonl'

    img_paths = sorted([p for p in pages_dir.glob('**/*') if p.suffix.lower() in ('.png', '.jpg', '.jpeg')])
    for p in img_paths:
        t0 = time.time()
        try:
            page_sha = sha256_file(p)
            # skip unchanged
            prior = None
            if old_index:
                prior = next((pg for pg in old_index.get('pages', []) if pg.get('page_id') == p.stem and pg.get('sha256') == page_sha), None)
            if prior:
                index['pages'].append(prior)
                _write_jsonl(log_path, {'ts': time.time(), 'event': 'skip', 'page': p.name, 'sha256': page_sha})
                continue
            # Load and segment using array API
            img = load_image_cv(p)
            h, w = img.shape[:2]
            panels = segment_page(img, cfg)
            crops = crop_panels(img, panels)
            page_id = p.stem
            page_entry = {
                'page_id': page_id,
                'width': int(w), 'height': int(h),
                'sha256': page_sha,
                'panels': [],
            }
            for panel, crop in zip(panels, crops):
                pid = f"{page_id}_p{panel.order:02d}"
                bbox = [int(panel.x), int(panel.y), int(panel.w), int(panel.h)]
                crop_dir = out_root / page_id
                ensure_dir(crop_dir)
                crop_path = crop_dir / f"{pid}.png"
                save_image(crop_path, crop)
                chash = _hash_cv_image(crop)
                page_entry['panels'].append({
                    'id': pid, 'bbox': bbox, 'order': int(panel.order), 'sha256': chash, 'conf': float(panel.conf)
                })
            index['pages'].append(page_entry)
            _write_jsonl(log_path, {
                'ts': time.time(), 'event': 'segmented', 'page': p.name,
                'sha256': page_sha, 'panels': len(page_entry['panels']), 'duration_ms': int((time.time()-t0)*1000),
                'caps': caps
            })
        except Exception as e:
            _write_jsonl(log_path, {'ts': time.time(), 'event': 'error', 'page': p.name, 'error': str(e)})
    out_root.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(index, indent=2))
    print(f"Wrote panels index: {index_path}")


if __name__ == '__main__':
    main()
