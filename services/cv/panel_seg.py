from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

import cv2
import numpy as np


@dataclass
class Panel:
    x: int
    y: int
    w: int
    h: int
    order: int
    conf: float

    @property
    def bbox(self) -> List[int]:
        return [self.x, self.y, self.w, self.h]


def _preprocess(gray: np.ndarray, cfg: Dict) -> np.ndarray:
    # Slight blur then adaptive threshold to capture gutters/edges
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    blk = int(cfg.get("adaptive_block", 25))
    blk = blk if blk % 2 == 1 else blk + 1
    C = float(cfg.get("adaptive_C", 10.0))
    th = cv2.adaptiveThreshold(
        blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, blk, C
    )
    # Morphology to close small gaps and open minor noise
    k_open = int(cfg.get("open_kernel", 3))
    k_close = int(cfg.get("close_kernel", 7))
    kernel_o = cv2.getStructuringElement(cv2.MORPH_RECT, (k_open, k_open))
    kernel_c = cv2.getStructuringElement(cv2.MORPH_RECT, (k_close, k_close))
    opened = cv2.morphologyEx(th, cv2.MORPH_OPEN, kernel_o)
    closed = cv2.morphologyEx(opened, cv2.MORPH_CLOSE, kernel_c)
    return closed


def _filter_boxes(boxes: List[Tuple[int, int, int, int]], area: int, cfg: Dict) -> List[Tuple[int, int, int, int]]:
    out = []
    min_frac = float(cfg.get("min_area_frac", 0.03))
    max_frac = float(cfg.get("max_area_frac", 0.95))
    min_a = max(1, int(min_frac * area))
    max_a = max(1, int(max_frac * area))
    min_aspect = float(cfg.get("min_aspect", 0.2))
    max_aspect = float(cfg.get("max_aspect", 5.0))
    for (x, y, w, h) in boxes:
        a = w * h
        if a < min_a or a > max_a:
            continue
        aspect = (w / max(h, 1))
        if aspect < min_aspect or aspect > max_aspect:
            continue
        out.append((x, y, w, h))
    return out


def _iou(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1 = max(ax, bx)
    y1 = max(ay, by)
    x2 = min(ax + aw, bx + bw)
    y2 = min(ay + ah, by + bh)
    iw = max(0, x2 - x1)
    ih = max(0, y2 - y1)
    inter = iw * ih
    if inter == 0:
        return 0.0
    union = aw * ah + bw * bh - inter
    return inter / max(union, 1)


def _merge_overlapping(boxes: List[Tuple[int, int, int, int]], iou_thresh: float = 0.3) -> List[Tuple[int, int, int, int]]:
    if not boxes:
        return []
    # Greedy NMS-style merge by area descending
    areas = [w * h for (_, _, w, h) in boxes]
    idxs = list(range(len(boxes)))
    idxs.sort(key=lambda i: areas[i], reverse=True)
    kept: List[Tuple[int, int, int, int]] = []
    while idxs:
        i = idxs.pop(0)
        a = boxes[i]
        merged = False
        for k, b in enumerate(kept):
            if _iou(a, b) >= iou_thresh:
                # merge to bounding union
                ax, ay, aw, ah = a
                bx, by, bw, bh = b
                x1 = min(ax, bx)
                y1 = min(ay, by)
                x2 = max(ax + aw, bx + bw)
                y2 = max(ay + ah, by + bh)
                kept[k] = (x1, y1, x2 - x1, y2 - y1)
                merged = True
                break
        if not merged:
            kept.append(a)
    return kept


def _reading_order(boxes: List[Tuple[int, int, int, int]], row_tol: int) -> List[Tuple[int, int, int, int]]:
    if not boxes:
        return []
    # sort by y then x
    boxes = sorted(boxes, key=lambda b: (b[1], b[0]))
    rows: List[List[Tuple[int, int, int, int]]] = []
    current: List[Tuple[int, int, int, int]] = []
    last_y: int | None = None
    for b in boxes:
        _, y, _, h = b
        cy = y + h // 2
        if last_y is None or abs(cy - last_y) <= row_tol:
            current.append(b)
            last_y = cy if last_y is None else (last_y + cy) // 2
        else:
            rows.append(sorted(current, key=lambda bb: bb[0]))
            current = [b]
            last_y = cy
    if current:
        rows.append(sorted(current, key=lambda bb: bb[0]))
    # flatten row-major (top-to-bottom, left-to-right)
    ordered: List[Tuple[int, int, int, int]] = []
    for row in rows:
        ordered.extend(row)
    return ordered


def segment_page(img_bgr: np.ndarray, cfg: Dict) -> List[Panel]:
    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    bin_img = _preprocess(gray, cfg)
    contours, _ = cv2.findContours(bin_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for c in contours:
        x, y, bw, bh = cv2.boundingRect(c)
        boxes.append((x, y, bw, bh))
    boxes = _filter_boxes(boxes, area=w * h, cfg=cfg)
    boxes = _merge_overlapping(boxes, iou_thresh=0.3)
    row_tol = int(cfg.get("row_tol", 28))
    boxes = _reading_order(boxes, row_tol=row_tol)
    panels: List[Panel] = []
    for i, (x, y, bw, bh) in enumerate(boxes):
        # Simple confidence: prefer boxes nearer to mid-size and more square-ish
        area = bw * bh
        a_frac = area / max(w * h, 1)
        aspect = bw / max(bh, 1)
        conf = float(max(0.05, min(1.0, 1.2 - abs(1 - aspect) - abs(0.25 - a_frac))))
        panels.append(Panel(x=x, y=y, w=bw, h=bh, order=i, conf=conf))
    return panels


def crop_panels(img_bgr: np.ndarray, panels: List[Panel]) -> List[np.ndarray]:
    crops: List[np.ndarray] = []
    h, w = img_bgr.shape[:2]
    for p in panels:
        x1 = max(0, p.x)
        y1 = max(0, p.y)
        x2 = min(w, p.x + p.w)
        y2 = min(h, p.y + p.h)
        if x2 <= x1 or y2 <= y1:
            crops.append(img_bgr[0:0, 0:0])
        else:
            crops.append(img_bgr[y1:y2, x1:x2].copy())
    return crops
#!/usr/bin/env python3
