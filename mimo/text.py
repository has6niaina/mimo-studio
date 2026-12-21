"""Text drawing: cached text images with an optional outline and a "writing" wipe reveal."""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw

from mimo import fonts
from mimo.pen import SS


@lru_cache(maxsize=256)
def text_layer(text: str, size: int, color, weight: int = 1, stroke=None, language: str | None = None):
    """RGBA image of ``text`` at supersampled scale. ``stroke`` = (width_px, colour) outline."""
    face = fonts.font_for(text, size * SS, weight, language)
    stroke_w = stroke[0] * SS if stroke else 0
    left, top, right, bottom = face.getbbox(text, stroke_width=stroke_w)
    img = Image.new("RGBA", (right - left + 8 * SS, bottom - top + 8 * SS), (0, 0, 0, 0))
    ImageDraw.Draw(img).text(
        (4 * SS - left, 4 * SS - top),
        text,
        font=face,
        fill=color,
        stroke_width=stroke_w,
        stroke_fill=stroke[1] if stroke else None,
    )
    return img


def paste_text(
    img,
    text: str,
    x: float,
    y: float,
    size: int,
    color,
    reveal: float = 1.0,
    anchor: str = "lt",
    weight: int = 1,
    scale: float = 1.0,
    angle: float = 0.0,
    stroke=None,
    language: str | None = None,
):
    """Paste text at output-pixel position (x, y).

    ``anchor`` is two letters like Pillow's: horizontal l/m/r, vertical t/m/b. ``reveal`` (0..1)
    wipes the text in the reading direction, so it looks written. Returns (x, y, w, h) or None.
    """
    if reveal <= 0:
        return None
    layer = text_layer(text, size, color, weight, stroke, language)
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))), Image.LANCZOS)
    if reveal < 1:
        # Hide the unwritten part but keep the full size, so the text does not slide while it appears.
        shown = max(1, int(layer.width * reveal))
        rtl = fonts.script_of(text, language) in fonts.RTL_SCRIPTS
        hidden = (0, 0, layer.width - shown, layer.height) if rtl else (shown, 0, layer.width, layer.height)
        layer = layer.copy()
        layer.paste((0, 0, 0, 0), hidden)
    if angle:
        layer = layer.rotate(angle, expand=True, resample=Image.BICUBIC)
    w, h = layer.size
    px, py = x * SS, y * SS
    if anchor[0] == "m":
        px -= w // 2
    elif anchor[0] == "r":
        px -= w
    if anchor[1] == "m":
        py -= h // 2
    elif anchor[1] == "b":
        py -= h
    img.paste(layer, (int(px), int(py)), layer)
    return (px / SS, py / SS, w / SS, h / SS)
