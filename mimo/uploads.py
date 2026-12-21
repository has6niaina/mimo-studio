"""Pictures the user gives to the studio: photos for the sets, and drawings that become characters."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from mimo import casting, characters

MINE = "my-"  # folder prefix of the user's own characters; git ignores them
LIMIT = 40_000_000  # pixels


def _read(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > LIMIT:
            raise ValueError("this picture is too large")
        return ImageOps.exif_transpose(image)
    except (OSError, Image.DecompressionBombError):
        raise ValueError("this file is not a picture Mimo can read (use JPG, PNG or WebP)") from None


def save_photo(data: bytes, folder: Path) -> str:
    """Keep a photo in ``folder`` and return its file name."""
    image = _read(data).convert("RGB")
    image.thumbnail((2400, 2400), Image.LANCZOS)
    folder.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(data).hexdigest()[:16] + ".jpg"
    image.save(folder / name, quality=92)
    return name


def cut_out(image: Image.Image, tolerance: int = 38) -> Image.Image:
    """The subject alone: a plain background, reached from the edges, becomes transparent."""
    image = image.convert("RGBA")
    if np.asarray(image.getchannel("A")).min() > 200:
        image.thumbnail((1400, 1400), Image.LANCZOS)
        flat = image.convert("RGB")
        w, h = flat.size
        marker = (255, 0, 254)
        spots = [(x, y) for x in (0, w // 2, w - 1) for y in (0, h // 2, h - 1) if (x, y) != (w // 2, h // 2)]
        for spot in spots[:3] + spots[-3:]:
            if flat.getpixel(spot) != marker:
                ImageDraw.floodfill(flat, spot, marker, thresh=tolerance * 2)
        kept = (np.asarray(flat) != marker).any(axis=2)
        if 0.02 < kept.mean() < 0.97:
            alpha = Image.fromarray((kept * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3))
            image.putalpha(alpha.filter(ImageFilter.GaussianBlur(0.8)))
    box = image.getchannel("A").point(lambda v: 255 * (v > 24)).getbbox()
    if not box:
        raise ValueError("nothing is left once the background is removed: try another picture")
    return image.crop(box)


def make_character(data: bytes, title: str, part: str = "whole", gender: str = "male", age: str = "adult") -> str:
    """A new character from a picture of its ``head`` or of its ``whole`` body; returns its name."""
    if part not in ("head", "whole") or gender not in casting.GENDERS or age not in casting.AGES:
        raise ValueError("unknown choice")
    title = re.sub(r"\s+", " ", title or "").strip()[:30]
    slug = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower())
    slug = slug.strip("-")
    if not slug:
        raise ValueError("give your character a name")
    name, folder = MINE + slug, characters.CHARACTERS_DIR / (MINE + slug)
    picture = cut_out(_read(data))
    picture.thumbnail((1000, 1000), Image.LANCZOS)
    folder.mkdir(parents=True, exist_ok=True)
    picture.save(folder / f"{part}.png")
    spec = {
        "name": title,
        "description": f"{age} {gender}, made from the user's picture.",
        "voice": {"gender": gender, "age": age},
        "images": {part: {"file": f"{part}.png", "scale": 1.35 if part == "head" else 1.0}},
    }
    if part == "head":
        spec["base"] = {"male": "max", "female": "lina"}[gender]
    (folder / "character.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return name


def forget_character(name: str) -> None:
    """Remove one of the user's own characters."""
    if not re.fullmatch(MINE + r"[a-z0-9\-]+", name or ""):
        raise ValueError("only your own characters can be removed")
    shutil.rmtree(characters.CHARACTERS_DIR / name, ignore_errors=True)
