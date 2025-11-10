from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

import cv2
import numpy as np
import pytesseract
from sklearn.feature_extraction.text import TfidfVectorizer
import shutil


def has_tesseract() -> bool:
    return shutil.which("tesseract") is not None


def ocr_image_bgr(img_bgr: np.ndarray, lang: str = "eng", psm: int = 3, oem: int = 1) -> str:
    """OCR an image in BGR (OpenCV) format. Returns text.
    Safe defaults; returns empty string if OCR fails.
    """
    try:
        rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        cfg = f"--psm {psm} --oem {oem}"
        text = pytesseract.image_to_string(rgb, lang=lang, config=cfg)
        return text.strip()
    except Exception:
        return ""


def compute_topics(docs: List[str], top_k: int = 8) -> Tuple[List[str], List[List[str]]]:
    """Compute TF-IDF topics for a set of documents.
    Returns (global_top_terms, per_doc_top_terms).
    """
    if not docs:
        return [], []
    # minimal sanitization
    norm_docs = [d if isinstance(d, str) else "" for d in docs]
    vect = TfidfVectorizer(stop_words="english", max_features=4096)
    X = vect.fit_transform(norm_docs)
    terms = np.array(vect.get_feature_names_out())

    # Global top terms by summed tf-idf
    sums = np.asarray(X.sum(axis=0)).ravel()
    top_idx = np.argsort(-sums)[: max(1, top_k)]
    global_terms = terms[top_idx].tolist()

    # Per doc top terms
    per_doc: List[List[str]] = []
    for i in range(X.shape[0]):
        row = X.getrow(i).toarray().ravel()
        if row.size == 0 or float(row.max()) <= 0:
            per_doc.append([])
            continue
        idx = np.argsort(-row)[: max(1, top_k)]
        per_doc.append(terms[idx].tolist())
    return global_terms, per_doc
