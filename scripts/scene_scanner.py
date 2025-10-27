#!/usr/bin/env python3
"""
Lightweight scene scanner to rank and select interesting comic panels.
Heuristics favor: high saturation, strong edges (detail/action), high contrast,
and red-emphasis (common in impacts/explosions). Optional face signal when OpenCV is available.
"""
from __future__ import annotations
from pathlib import Path
from typing import List, Tuple
from PIL import Image, ImageStat, ImageFilter

try:
    import cv2  # type: ignore
except Exception:
    cv2 = None  # type: ignore


def _panel_metrics(p: Path) -> Tuple[float, float, float, float, float]:
    """Return (sat, bright, contrast, edges, red_ratio) in 0..1 ranges when possible."""
    try:
        im = Image.open(p).convert("RGB")
        small = im.resize((128, 128))
        hsv = small.convert("HSV")
        st = ImageStat.Stat(hsv)
        s = float(st.mean[1]) / 255.0
        v = float(st.mean[2]) / 255.0
        # contrast: simple stddev of V channel
        std_v = float(st.stddev[2]) / 128.0  # normalize roughly to 0..2
        # edges: use FIND_EDGES then mean
        edges = small.convert("L").filter(ImageFilter.FIND_EDGES)
        e_mean = ImageStat.Stat(edges).mean[0] / 255.0
        # red ratio: proportion of pixels where R > G and R > B by margin
        px = small.load()
        red_cnt = 0
        if px is not None:
            for y in range(0, 128, 2):
                for x in range(0, 128, 2):
                    try:
                        r, g, b = px[x, y]
                        if r > g + 20 and r > b + 20:
                            red_cnt += 1
                    except Exception:
                        continue
        red_ratio = red_cnt / ((128 // 2) * (128 // 2))
        return (s, v, min(1.0, std_v), e_mean, min(1.0, red_ratio))
    except Exception:
        return (0.3, 0.5, 0.2, 0.2, 0.0)


def _face_score(p: Path) -> float:
    """Optional face score using OpenCV Haar cascade; returns 0..1."""
    if cv2 is None:
        return 0.0
    try:
        img = cv2.imread(str(p))
        if img is None:
            return 0.0
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        # Use built-in frontal face cascade
        cascade_path = None
        try:
            # type: ignore[attr-defined]
            cascade_path = getattr(cv2, 'data').haarcascades + 'haarcascade_frontalface_default.xml'  # type: ignore
        except Exception:
            cascade_path = None
        if not cascade_path:
            return 0.0
        cc = cv2.CascadeClassifier(cascade_path)
        faces = cc.detectMultiScale(gray, 1.2, 5)
        # normalize by approximate image area
        h, w = gray.shape
        area = float(h * w) or 1.0
        f_area = sum((fw * fh) for (_, _, fw, fh) in faces)
        # weight both count and total area
        return max(0.0, min(1.0, 0.2 * len(faces) + 0.6 * (f_area / area)))
    except Exception:
        return 0.0


def score_panels(panels: List[Path]) -> List[float]:
    scores: List[float] = []
    for p in panels:
        s, v, c, e, rr = _panel_metrics(p)
        f = _face_score(p)
        # Composite score: emphasize edges/contrast/action, include saturation; boost faces
        sc = 0.30 * e + 0.25 * c + 0.20 * s + 0.15 * rr + 0.10 * f
        scores.append(float(sc))
    return scores


def select_for_short(panels: List[Path], target_count: int = 5) -> List[Path]:
    """Select a contiguous sequence around action peaks to create compelling shorts.
    Strategy: sliding-window average over scores; pick best window, then adjust start to
    include a small lead-in if possible (to catch start-of-fight), and end on a strong frame.
    """
    n = len(panels)
    if n <= target_count:
        return panels
    scores = score_panels(panels)
    k = max(3, min(target_count, 7))
    # sliding mean
    best_avg = -1.0
    best_i = 0
    for i in range(0, n - k + 1):
        window = scores[i:i + k]
        avg = sum(window) / float(k)
        if avg > best_avg:
            best_avg = avg
            best_i = i
    # Nudge to include rise: look back up to 2 if earlier scores are rising
    start = max(0, best_i - 2)
    end = min(n, start + target_count)
    if end - start < target_count:
        start = max(0, end - target_count)
    return panels[start:end]
