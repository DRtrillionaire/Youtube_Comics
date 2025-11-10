#!/usr/bin/env python3
"""
OCR + Topics CLI

Reads panel crops from a segmentation output folder and runs OCR per panel (if Tesseract is available),
then computes TF-IDF topics across all panel texts. Outputs per-page OCR JSON, a global OCR index, and topics.json.

Usage:
  python -m scripts.ocr_topics --panels data/panels/<Story> --out data/ocr/<Story> [--limit N] [--lang eng]

Safe behavior:
- Skips OCR if Tesseract binary is not found (writes minimal structures).
- CPU-only, small memory footprint, supports --limit.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import cv2
import numpy as np

from services.nlp.ocr_topics import has_tesseract, ocr_image_bgr, compute_topics
from services.utils.io import ensure_dir, write_json, list_images, load_image_cv


def _iter_panel_images(panels_root: Path) -> Dict[str, List[Path]]:
    """Return mapping: page_stem -> list of panel image paths (sorted)."""
    mapping: Dict[str, List[Path]] = {}
    # Each page is a subfolder with panel images
    for sub in sorted(panels_root.iterdir()):
        if not sub.is_dir():
            continue
        imgs = [p for p in sorted(sub.glob("*.png")) if p.is_file()]
        if imgs:
            mapping[sub.name] = imgs
    return mapping


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--panels", required=True, help="Panels root produced by scripts.segment")
    ap.add_argument("--out", required=True, help="Output root for OCR results")
    ap.add_argument("--limit", type=int, default=0, help="Limit number of pages processed")
    ap.add_argument("--lang", default="eng", help="OCR language (default: eng)")
    args = ap.parse_args()

    panels_root = Path(args.panels)
    out_root = Path(args.out)
    ensure_dir(out_root)

    pages = _iter_panel_images(panels_root)
    page_items = list(pages.items())
    if args.limit and args.limit > 0:
        page_items = page_items[: args.limit]

    have_ocr = has_tesseract()
    ocr_log = out_root / "ocr.log.jsonl"
    global_texts: List[str] = []
    page_summaries: List[Dict] = []
    with ocr_log.open("w", encoding="utf-8") as logf:
        for page_stem, panel_paths in page_items:
            rec = {"time": datetime.utcnow().isoformat() + "Z", "page": page_stem, "event": "start"}
            logf.write(json.dumps(rec) + "\n")
            per_page: Dict = {"page": page_stem, "panels": []}
            for idx, p in enumerate(panel_paths, start=1):
                try:
                    img = cv2.imdecode(np.fromfile(str(p), dtype=np.uint8), cv2.IMREAD_COLOR)
                    if img is None or not have_ocr:
                        text = ""
                    else:
                        text = ocr_image_bgr(img, lang=args.lang)
                    per_page["panels"].append({"id": p.stem, "order": idx, "text": text})
                    global_texts.append(text)
                except Exception as e:
                    per_page["panels"].append({"id": p.stem, "order": idx, "text": "", "error": str(e)})
            # write per-page ocr json
            page_dir = out_root / page_stem
            ensure_dir(page_dir)
            write_json(page_dir / "ocr.json", per_page)
            page_summaries.append({"page": page_stem, "num_panels": len(panel_paths), "num_chars": sum(len(x.get("text", "")) for x in per_page["panels"])})
            rec["event"] = "ok" if have_ocr else "skipped_no_tesseract"
            logf.write(json.dumps(rec) + "\n")

    # global index
    write_json(out_root / "ocr_index.json", {"generated_at": datetime.utcnow().isoformat() + "Z", "pages": page_summaries, "have_ocr": have_ocr})

    # topics
    global_terms, per_doc = compute_topics(global_texts, top_k=8)
    write_json(out_root / "topics.json", {"global": global_terms})


if __name__ == "__main__":
    main()
