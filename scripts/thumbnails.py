#!/usr/bin/env python3
"""
Composite thumbnail generator from panels with clean title treatment (1280x720).
Falls back gracefully if panels are missing.
"""
from __future__ import annotations
from pathlib import Path
from typing import Optional, List, Tuple, Union
from PIL import Image, ImageDraw, ImageFont, ImageFilter


def _find_panels(ws: Path, story: str, kind: str) -> List[Path]:
    root = ws / "data" / "panels" / story.replace(" ", "_") / kind
    if not root.exists():
        return []
    return sorted(list(root.glob("panel_*.png")))[:5]


FontType = Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]

def _draw_text_with_outline(draw: ImageDraw.ImageDraw, text: str, pos: Tuple[int,int], font: FontType, fill=(255,255,255), outline=(0,0,0), w=3):
    x, y = pos
    for dx in range(-w, w+1):
        for dy in range(-w, w+1):
            if dx or dy:
                draw.text((x+dx, y+dy), text, font=font, fill=outline, anchor="mm")
    draw.text((x, y), text, font=font, fill=fill, anchor="mm")


def _pick_fonts() -> Tuple[FontType, FontType]:
    """Try a bold comic-friendly font, fallback to Arial/default."""
    # Prefer Impact or Arial Black for bold titles
    candidates = [
        "/Library/Fonts/Impact.ttf",
        "/Library/Fonts/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Arial.ttf",
    ]
    title_font: FontType
    subtitle_font: FontType
    title_font = ImageFont.load_default()
    subtitle_font = ImageFont.load_default()
    for path in candidates:
        try:
            title_font = ImageFont.truetype(path, 84)
            subtitle_font = ImageFont.truetype(path, 42)
            break
        except Exception:
            continue
    return title_font, subtitle_font


def _best_panel(panels: List[Path]) -> Optional[Image.Image]:
    """Choose a 'hero' panel by contrast; return PIL Image or None."""
    best_img = None
    best_score = -1.0
    for p in panels[:6]:
        try:
            im = Image.open(p).convert("RGB")
            # Quick contrast proxy: std dev of grayscale
            g = im.convert("L")
            stat = g.filter(ImageFilter.GaussianBlur(0.5)).histogram()
            # Compute spread (rough entropy proxy)
            total = sum(stat) or 1
            mean = sum(i * v for i, v in enumerate(stat)) / total
            var = sum(((i - mean) ** 2) * v for i, v in enumerate(stat)) / total
            score = var
            if score > best_score:
                best_score = score
                best_img = im
        except Exception:
            continue
    return best_img


def _apply_background(hero: Optional[Image.Image], width: int, height: int) -> Image.Image:
    """Create stylized background: blurred hero full-bleed with dark vignette."""
    if hero is None:
        base = Image.new("RGB", (width, height), (20, 20, 28))
    else:
        # Scale-crop to cover
        hw, hh = hero.size
        scale = max(width / hw, height / hh)
        resized = hero.resize(
            (int(hw * scale), int(hh * scale)),
            resample=getattr(Image, "LANCZOS", getattr(Image, "BICUBIC", 1))
        )
        # Center crop
        rw, rh = resized.size
        x0 = max(0, (rw - width) // 2)
        y0 = max(0, (rh - height) // 2)
        base = resized.crop((x0, y0, x0 + width, y0 + height))
    # Stylize
    base = base.filter(ImageFilter.GaussianBlur(6))
    # Dark vignette overlay
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.rectangle([(0, 0), (width, height)], fill=(0, 0, 0, 90))
    base = base.convert("RGBA")
    base.alpha_composite(overlay)
    return base.convert("RGB")


def _frame_border(img: Image.Image, color=(255, 225, 0), thickness=8) -> None:
    draw = ImageDraw.Draw(img)
    w, h = img.size
    for t in range(thickness):
        draw.rectangle([(0 + t, 0 + t), (w - 1 - t, h - 1 - t)], outline=color)


def _angled_banner(img: Image.Image, text: str, font: FontType) -> None:
    w, h = img.size
    banner = Image.new("RGBA", (w, 160), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(banner)
    # Diagonal shape
    bdraw.polygon([(0, 0), (w, 0), (w, 120), (0, 160)], fill=(255, 50, 50, 220))
    # Text centered on the polygon upper area
    _draw_text_with_outline(bdraw, text, (w // 2, 64), font, (255, 255, 255), (0, 0, 0), 3)
    img.alpha_composite(banner)


def generate_composite_thumbnail(ws: Path, story: str, kind: str, title: str, out_path: Path) -> Optional[Path]:
    width, height = 1280, 720
    panels = _find_panels(ws, story, kind)
    if not panels:
        return None
    hero = _best_panel(panels)
    bg = _apply_background(hero, width, height).convert("RGBA")
    img = bg.copy()
    # Place 2-3 panels as tilted cards
    slots = [
        (80, 80, 520, 340, -4),
        (740, 100, 1180, 360, 3),
        (410, 340, 870, 680, 1),
    ]
    for i, p in enumerate(panels[:3]):
        try:
            im = Image.open(p).convert("RGB")
            x0, y0, x1, y1, rot = slots[i]
            tw, th = x1 - x0, y1 - y0
            im.thumbnail((tw, th))
            try:
                from PIL import Image as _PILImage
                Resampling = getattr(_PILImage, "Resampling")
                im = im.rotate(rot, expand=True, resample=Resampling.BICUBIC)
            except Exception:
                im = im.rotate(rot, expand=True)
            iw, ih = im.size
            cx = x0 + (tw - iw) // 2
            cy = y0 + (th - ih) // 2
            img.paste(im, (cx, cy))
        except Exception:
            continue
    # Typography and banner
    title_font, subtitle_font = _pick_fonts()
    _angled_banner(img, f"{story} — {kind.title()}", subtitle_font)
    draw = ImageDraw.Draw(img)
    main = (title[:38] + "…") if len(title) > 38 else title
    _draw_text_with_outline(draw, main, (width // 2, height - 80), title_font, (255, 255, 255), (0, 0, 0), 4)
    # Border
    _frame_border(img, (255, 230, 0), 6)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, "JPEG", quality=95)
    return out_path


def generate_thumbnail_from_panels(panels: List[Path], title: str, subtitle: str, out_path: Path) -> Optional[Path]:
    """Create a composite thumbnail (1280x720) from a specific list of panels.
    Uses up to the first 3 images. Returns out_path or None on failure.
    """
    width, height = 1280, 720
    if not panels:
        return None
    hero = _best_panel(panels)
    img = _apply_background(hero, width, height).convert("RGBA")
    slots = [
        (80, 80, 520, 340, -4),
        (740, 100, 1180, 360, 3),
        (410, 340, 870, 680, 1),
    ]
    for i, p in enumerate(panels[:3]):
        try:
            im = Image.open(p).convert("RGB")
            x0, y0, x1, y1, rot = slots[i]
            tw, th = x1 - x0, y1 - y0
            im.thumbnail((tw, th))
            try:
                from PIL import Image as _PILImage
                Resampling = getattr(_PILImage, "Resampling")
                im = im.rotate(rot, expand=True, resample=Resampling.BICUBIC)
            except Exception:
                im = im.rotate(rot, expand=True)
            iw, ih = im.size
            cx = x0 + (tw - iw) // 2
            cy = y0 + (th - ih) // 2
            img.paste(im, (cx, cy))
        except Exception:
            continue
    title_font, subtitle_font = _pick_fonts()
    _angled_banner(img, subtitle, subtitle_font)
    draw = ImageDraw.Draw(img)
    main = (title[:38] + "…") if len(title) > 38 else title
    _draw_text_with_outline(draw, main, (width // 2, height - 80), title_font, (255, 255, 255), (0, 0, 0), 4)
    _frame_border(img, (255, 230, 0), 6)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, "JPEG", quality=95)
    return out_path
