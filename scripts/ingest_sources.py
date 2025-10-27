#!/usr/bin/env python3
"""
Ingest source comic pages into normalized panel images used by the pipeline.

Targets:
  data/panels/{story}/{kind}/panel_XX.png

Supported sources:
  - Folder of images (PNG/JPG/WEBP)
  - CBZ (ZIP) archives of images
  - PDF (optional; requires pdf2image + poppler)

Usage examples:
  python -m scripts.ingest_sources --folder /path/to/images --story "Final Crisis" --kind short
  python -m scripts.ingest_sources --cbz /path/to/comic.cbz --story "Watchmen" --kind medium --split none
  python -m scripts.ingest_sources --pdf /path/to/book.pdf --story "Year One" --kind long --max 60
  python -m scripts.ingest_sources --url https://example.com/my-comic.cbz --story "Planet Hulk" --kind short

Notes:
  - Never use this to ingest copyrighted material you don't own or have rights to use.
  - For vertical shorts, images are resized/padded to 1080x1920; for others 1920x1080.
  - You may optionally split pages into two panels (left/right via --split vertical or top/bottom via --split horizontal).
"""
from __future__ import annotations
import argparse
import io
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Tuple
from datetime import datetime
import zipfile

from PIL import Image, ImageOps

# Optional: PDF support (requires pdf2image + poppler)
try:
    from pdf2image import convert_from_path  # type: ignore
except Exception:
    convert_from_path = None  # type: ignore

# Optional: downloading a single URL to local file
try:
    import requests  # type: ignore
except Exception:
    requests = None  # type: ignore

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def fit_and_pad(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    # Preserve aspect; letterbox/pillarbox with black background
    img = ImageOps.exif_transpose(img)
    img = img.convert("RGB")
    src_w, src_h = img.size
    scale = min(target_w / src_w, target_h / src_h)
    new_w, new_h = max(1, int(src_w * scale)), max(1, int(src_h * scale))
    try:
        resample = Image.Resampling.LANCZOS  # Pillow >= 10
    except Exception:
        resample = Image.LANCZOS  # type: ignore
    resized = img.resize((new_w, new_h), resample=resample)
    canvas = Image.new("RGB", (target_w, target_h), (0, 0, 0))
    off_x = (target_w - new_w) // 2
    off_y = (target_h - new_h) // 2
    canvas.paste(resized, (off_x, off_y))
    return canvas


def split_image(img: Image.Image, mode: str) -> List[Image.Image]:
    if mode == "none":
        return [img]
    w, h = img.size
    if mode == "vertical":  # left/right halves
        left = img.crop((0, 0, w // 2, h))
        right = img.crop((w // 2, 0, w, h))
        return [left, right]
    if mode == "horizontal":  # top/bottom halves
        top = img.crop((0, 0, w, h // 2))
        bottom = img.crop((0, h // 2, w, h))
        return [top, bottom]
    return [img]


def iter_folder_images(folder: Path) -> Iterable[Image.Image]:
    files = sorted([p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXTS], key=lambda p: natural_key(p.name))
    for p in files:
        try:
            with Image.open(p) as im:
                yield im.copy()
        except Exception:
            continue


def iter_cbz_images(cbz_path: Path) -> Iterable[Image.Image]:
    with zipfile.ZipFile(cbz_path, "r") as zf:
        names = sorted([n for n in zf.namelist() if Path(n).suffix.lower() in IMAGE_EXTS], key=natural_key)
        for name in names:
            try:
                with zf.open(name) as f:
                    b = f.read()
                im = Image.open(io.BytesIO(b))
                yield im
            except Exception:
                continue


def iter_pdf_images(pdf_path: Path, dpi: int = 200) -> Iterable[Image.Image]:
    if convert_from_path is None:
        raise RuntimeError("pdf2image is not installed. Install pdf2image and poppler to ingest PDFs.")
    pages = convert_from_path(str(pdf_path), dpi=dpi)
    for im in pages:
        yield im


def download_to_temp(url: str, out_dir: Path) -> Path:
    if requests is None:
        raise RuntimeError("requests not installed. Install requests to use --url.")
    out_dir.mkdir(parents=True, exist_ok=True)
    local = out_dir / Path(url).name
    with requests.get(url, stream=True, timeout=60) as r:  # type: ignore
        r.raise_for_status()
        with open(local, "wb") as f:
            shutil.copyfileobj(r.raw, f)
    return local


def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--folder", type=str, help="Folder containing page images")
    src.add_argument("--cbz", type=str, help="CBZ (zip) archive of images")
    src.add_argument("--pdf", type=str, help="PDF file (requires pdf2image + poppler)")
    src.add_argument("--url", type=str, help="Download a single CBZ/PDF/ZIP URL to ingest")
    ap.add_argument("--story", required=True, help="Story name (used for folder naming)")
    ap.add_argument("--kind", required=True, choices=["short","medium","long"], help="Content kind to target panel aspect")
    ap.add_argument("--max", type=int, default=0, help="Max number of panels to keep (0 = all)")
    ap.add_argument("--split", choices=["none","vertical","horizontal"], default="none", help="Optionally split each page into two panels")
    ap.add_argument("--start", type=int, default=1, help="Start page (1-based)")
    ap.add_argument("--end", type=int, default=0, help="End page (0 = last)")
    args = ap.parse_args()

    ws = Path.cwd()
    story_dir = ws / "data" / "panels" / args.story.replace(" ", "_") / args.kind
    story_dir.mkdir(parents=True, exist_ok=True)

    target_w, target_h = (1080, 1920) if args.kind == "short" else (1920, 1080)

    # Build iterator based on source
    images: Iterable[Image.Image]
    temp_dir = ws / "temp" / "ingest"
    temp_dir.mkdir(parents=True, exist_ok=True)

    source_type = ""
    source_path: Optional[Path] = None

    if args.folder:
        source_type = "folder"
        source_path = Path(args.folder)
        images = iter_folder_images(source_path)
    elif args.cbz:
        source_type = "cbz"
        source_path = Path(args.cbz)
        images = iter_cbz_images(source_path)
    elif args.pdf:
        source_type = "pdf"
        source_path = Path(args.pdf)
        images = iter_pdf_images(source_path)
    elif args.url:
        # Download and infer type from extension
        url_path = download_to_temp(args.url, temp_dir)
        source_path = url_path
        ext = url_path.suffix.lower()
        if ext == ".cbz" or ext == ".zip":
            source_type = "cbz-url"
            images = iter_cbz_images(url_path)
        elif ext == ".pdf":
            source_type = "pdf-url"
            images = iter_pdf_images(url_path)
        else:
            raise SystemExit(f"Unsupported URL extension: {ext} (expected .cbz/.zip or .pdf)")
    else:
        raise SystemExit("No source provided")

    # Page range
    start = max(1, int(args.start))
    end = int(args.end)

    saved = []
    panels_count = 0
    page_idx = 0

    for i, page in enumerate(images, start=1):
        if i < start:
            continue
        page_idx += 1
        if end and i > end:
            break
        # Split if requested
        parts = split_image(page, args.split)
        for part in parts:
            # Fit and pad to target
            final = fit_and_pad(part, target_w, target_h)
            panels_count += 1
            out = story_dir / f"panel_{panels_count:02d}.png"
            final.save(out, "PNG")
            saved.append(str(out))
            if args.max and panels_count >= args.max:
                break
        if args.max and panels_count >= args.max:
            break

    # Write provenance
    meta = {
        "created_at": datetime.utcnow().isoformat() + "Z",
        "source_type": source_type,
        "source_path": str(source_path) if source_path else None,
        "story": args.story,
        "kind": args.kind,
        "panels_saved": panels_count,
        "panel_dir": str(story_dir),
        "range": {"start": start, "end": end},
        "split": args.split,
        "target": {"width": target_w, "height": target_h},
        "samples": saved[:5],
    }
    (story_dir / "source.json").write_text(json.dumps(meta, indent=2))

    print(f"Ingested {panels_count} panels into {story_dir}")

    # Auto-index moments for this story/kind to enable smart selection during rendering
    try:
        from scripts.moment_indexer import build_moment_index  # type: ignore
        build_moment_index(Path.cwd(), args.story, args.kind, window=5 if args.kind=="short" else 7, top_k=12)
        print("Indexed key moments for rendering.")
    except Exception as e:
        print(f"Warning: moment indexing skipped: {e}")

    # Analyze story and build episode plan for cohesive arcs
    try:
        from scripts.story_analyzer import analyze_story  # type: ignore
        analysis = analyze_story(Path.cwd(), args.story, args.kind)
        print("Analyzed story panels (arcs, plot points, readability).")
        from scripts.arc_planner import build_episodes  # type: ignore
        target = 90.0 if args.kind == "short" else (6 * 60.0 if args.kind == "medium" else 10 * 60.0)
        plan = build_episodes(analysis, target)
        out_dir = Path.cwd() / "data" / "arc" / args.story.replace(" ", "_") / args.kind
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "plan.json").write_text(json.dumps(plan, indent=2))
        print("Planned episodic arcs for rendering.")
    except Exception as e:
        print(f"Warning: story analysis/arc planning skipped: {e}")


if __name__ == "__main__":
    main()
