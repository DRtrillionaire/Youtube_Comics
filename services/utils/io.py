import hashlib
import json
import os
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import cv2
import numpy as np
import yaml


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def read_yaml(path: Path) -> Dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def write_json(path: Path, data: Dict) -> None:
    ensure_dir(path.parent)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def read_json(path: Path) -> Dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def sha256_file(path: Path, block_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(block_size)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def list_images(root: Path, exts: Tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff")) -> List[Path]:
    root = Path(root)
    files: List[Path] = []
    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in exts:
            files.append(p)
    files.sort()
    return files


def load_image_cv(path: Path) -> np.ndarray:
    img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Failed to read image: {path}")
    return img


def save_image(path: Path, img: np.ndarray) -> None:
    ensure_dir(path.parent)
    # Use imencode to safely handle unicode paths on macOS/Windows
    ext = path.suffix.lower().lstrip(".") or "png"
    success, buf = cv2.imencode(f".{ext}", img)
    if not success:
        raise RuntimeError(f"Failed to encode image for {path}")
    path.write_bytes(buf.tobytes())
