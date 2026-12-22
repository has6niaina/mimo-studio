"""The ``cinema`` theme: a simple stickman in a painted, film-like set.

Each scene can describe its set in words with ``"backdrop"`` (see :mod:`mimo.backdrops`). Without a
picture, the ``decor`` of the pop theme is regraded into a moody version, so it also works offline.
On top of either, every frame gets a slow camera push, a pool of light on the actors, drifting fog,
floating dust, a vignette and film grain.
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

from mimo.pen import SS
from mimo.themes import BACKDROPS, SCROLLING, THEMES, H, Pop, W, unknown_decor

SIZE = (W * SS, H * SS)
KEY = (255, 0, 255)  # empty parts of the actors' canvas
PUSH = 0.05  # how far the camera moves towards the set during a scene
PUSH_SECONDS = 9.0
# (zoom from and to, then where the frame starts and ends: 0 to 1 across and down)
MOVES = {
    "in": ((1.0, 1.22), (0.5, 0.45), (0.5, 0.45)),
    "right": ((1.18, 1.18), (0.0, 0.5), (1.0, 0.4)),
    "out": ((1.24, 1.02), (0.5, 0.4), (0.5, 0.5)),
    "up": ((1.2, 1.2), (0.5, 1.0), (0.5, 0.0)),
    "left": ((1.18, 1.18), (1.0, 0.4), (0.0, 0.5)),
}


def _clouds(w: int, h: int, cell: int, seed: int) -> np.ndarray:
    """Soft noise between 0 and 1 that tiles from left to right."""
    rng, out, amp, total = np.random.default_rng(seed), np.zeros((h, w)), 1.0, 0.0
    while cell >= 6:
        small = rng.random((h // cell + 2, max(1, w // cell)))
        wrapped = np.concatenate([small[:, -2:], small, small[:, :2]], axis=1)
        scale = w / small.shape[1]
        img = Image.fromarray(wrapped.astype(np.float32))
        size = (round(wrapped.shape[1] * scale), h)
        out += np.asarray(img.resize(size, Image.BICUBIC))[:, round(2 * scale) :][:, :w].clip(0, 1) * amp
        total, amp, cell = total + amp, amp * 0.55, cell // 2
    return out / total


@lru_cache(maxsize=1)
def _fog() -> Image.Image:
    """An alpha mask two screens wide, dense near the ground and empty above."""
    w, h = 1080, 420
    noise = np.clip((_clouds(w, h, 150, 4) - 0.36) * 2.4, 0, 1)
    fade = np.sin(np.linspace(0, math.pi, h)) ** 1.4
    tile = Image.fromarray((noise * fade[:, None] * 62).astype(np.uint8)).resize((SIZE[0], h * SS), Image.BICUBIC)
    wide = Image.new("L", (SIZE[0] * 2, tile.height))
    wide.paste(tile, (0, 0))
    wide.paste(tile, (SIZE[0], 0))
    return wide


@lru_cache(maxsize=1)
def _grain() -> tuple:
    rng = np.random.default_rng(1)
    frames = []
    for _ in range(4):
        noise = np.clip(rng.normal(244, 7, (H, W)), 0, 255).astype(np.uint8)
        frames.append(Image.merge("RGB", [Image.fromarray(noise).resize(SIZE, Image.NEAREST)] * 3))
    return tuple(frames)


@lru_cache(maxsize=8)
def _halo(radius: int) -> Image.Image:
    """A round soft mask."""
    y, x = np.mgrid[-1:1:160j, -1:1:160j]
    fall = np.clip(1 - np.hypot(x, y), 0, 1) ** 1.7
    return Image.fromarray((fall * 255).astype(np.uint8)).resize((radius * 2, radius * 2), Image.BICUBIC)


def _moody(decor: str) -> Image.Image:
    """The pop decor at night: blurred, cold and dark, with a beam of light."""
    img = BACKDROPS[decor]().convert("RGB").resize((W, H)).filter(ImageFilter.GaussianBlur(3))
    img = ImageEnhance.Color(img).enhance(0.45)
    a = np.asarray(img, dtype=float) / 255
    a = a**1.5 * np.array([0.36, 0.5, 0.66])
    a *= (0.55 + 0.75 * _clouds(W, H, 300, 9))[..., None]
    y, x = np.mgrid[0:H, 0:W]
    beam = np.exp(-(((x - 760 + (y - 0) * 0.32) / (120 + y * 0.16)) ** 2)) * np.clip(1 - y / 1500, 0, 1)
    a += beam[..., None] * np.array([0.2, 0.3, 0.36])
    a[1250:] *= np.linspace(1, 0.45, H - 1250)[:, None, None]
    return Image.fromarray((a.clip(0, 1) * 255).astype(np.uint8))


@lru_cache(maxsize=12)
def _picture(source: str) -> tuple:
    """(set, light multiplier, glow colour) for a decor name or an image file."""
    if source in BACKDROPS:
        img = _moody(source)
    else:
        img = Image.open(source).convert("RGB")
        k = max(W / img.width, H / img.height)
        img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
        left, top = (img.width - W) // 2, (img.height - H) // 2
        img = img.crop((left, top, left + W, top + H))
    a = np.asarray(img.resize((54, 96)), dtype=float) / 255
    luma = a.mean(axis=2)
    bright = a[luma >= np.quantile(luma, 0.93)].mean(axis=0)
    glow = bright / max(bright.max(), 0.05) * 0.5 + 0.5  # tint of the brightest part of the set
    dark = float(np.clip(1.15 - luma.mean() * 1.7, 0.25, 1))  # night scenes get stronger shadows
    y, x = np.mgrid[0:96, 0:54]
    pool = np.exp(-(((x / 54 - 0.5) / 0.55) ** 2) - ((y / 96 - 0.52) / 0.3) ** 2)
    level = 1 - dark * 0.42 * (1 - pool)
    edge = np.clip(np.hypot((x / 54 - 0.5) / 0.75, (y / 96 - 0.5) / 0.72) - 0.55, 0, 1)
    level = level * (1 - 0.75 * edge)
    tint = 1 - dark * 0.22 * (1 - glow)
    light = Image.fromarray(((level[..., None] * tint).clip(0, 1) * 255).astype(np.uint8))
    colour = tuple(int(c * 255) for c in glow)
    return img.resize(SIZE, Image.LANCZOS), light.resize(SIZE, Image.BICUBIC), colour, dark


class Cinema(Pop):
    name = "cinema"
    bg_color = (12, 16, 22)
    stroke = dict(
        bg=(24, 30, 40), ink=(240, 236, 224), dim=(150, 164, 180), accent=(255, 176, 66), red=(232, 78, 62),
        green=(104, 196, 124), blue=(104, 170, 232),
    )  # fmt: skip
    text = dict(stroke, accent=(255, 194, 92))
    text_stroke = (5, (8, 10, 14))
    caption = dict(color=(250, 247, 238), highlight=(255, 194, 92), stroke=(4, (6, 8, 12)), weight=2)
    fig_color = (20, 20, 26)
    head_fill = (240, 237, 228)
    decor_name = "city"
    source = "city"
    move = ""

    def variant(self, decor):
        decor = SCROLLING.get(decor, decor) or "city"
        if decor not in BACKDROPS:
            raise SystemExit(unknown_decor(decor))
        theme = Cinema()
        theme.decor_name = theme.source = decor
        return theme

    def with_picture(self, path, move: str = "in"):
        """This theme in front of a painted picture; ``move`` is one of :data:`MOVES`."""
        theme = Cinema()
        theme.move = move
        theme.decor_name, theme.source = self.decor_name, str(Path(path).resolve())
        return theme

    @property
    def shadow_color(self):
        return (8, 10, 14)

    def background(self):
        return _picture(self.source)[0]

    def background_at(self, age: float):
        """The set ``age`` seconds after the scene started: the camera slowly moves in."""
        if self.move:
            return self._travel(min(1.0, max(0.0, age) / (PUSH_SECONDS * 0.8)))
        k = 1 + PUSH * min(1.0, max(0.0, age) / PUSH_SECONDS)
        if k == 1:
            return self.background()
        w, h = SIZE
        left, top = w / 2 * (1 - 1 / k), h * 0.55 * (1 - 1 / k)
        return self.background().resize(SIZE, Image.BILINEAR, box=(left, top, left + w / k, top + h / k))

    def _travel(self, u: float):
        """A film-like move over a picture that has no actors in front of it."""
        zoom, (x0, y0), (x1, y1) = MOVES[self.move]
        k = zoom[0] + (zoom[1] - zoom[0]) * u
        (w, h), x, y = SIZE, x0 + (x1 - x0) * u, y0 + (y1 - y0) * u
        left, top = (w - w / k) * x, (h - h / k) * y
        return self.background().resize(SIZE, Image.BILINEAR, box=(left, top, left + w / k, top + h / k))

    def ground(self, pen, y, t):
        """The set has its own floor."""

    def behind(self, img, actors, camera):
        """A soft light behind every actor, so that black limbs stand out from a dark set."""
        _, _, colour, dark = _picture(self.source)
        cx, cy, zoom = camera
        for st in actors:
            r = int(st["S"] * 2.1 * zoom * SS)
            x = ((st["x"] + st["dx"] - cx) * zoom + W / 2) * SS
            y = ((st["ground"] - st["lift"] - st["S"] * 1.25 - cy) * zoom + H / 2) * SS
            mask = _halo(max(20, r // 8 * 8)).point(lambda v, a=0.2 + 0.26 * dark: int(v * a))
            img.paste(colour, (int(x - mask.width / 2), int(y - mask.height / 2)), mask)

    def layer(self):
        return Image.new("RGB", SIZE, KEY)

    def outline(self, img, layer):
        """The actors, with a thin rim of light that separates dark hair and limbs from a dark set."""
        _, _, colour, dark = _picture(self.source)
        r, g, b = layer.split()
        empty = ImageChops.multiply(
            ImageChops.multiply(r.point(lambda v: 255 * (v == 255)), g.point(lambda v: 255 * (v == 0))),
            b.point(lambda v: 255 * (v == 255)),
        )
        mask = ImageChops.invert(empty)
        box = mask.getbbox()
        if not box:
            return
        pad = 12 * SS
        box = (max(0, box[0] - pad), max(0, box[1] - pad), min(SIZE[0], box[2] + pad), min(SIZE[1], box[3] + pad))
        mask = mask.crop(box)
        small = mask.resize((max(1, mask.width // 4), max(1, mask.height // 4)), Image.BILINEAR)
        rim = small.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.6))
        rim = rim.resize(mask.size, Image.BILINEAR).point(lambda v, a=0.35 + 0.4 * dark: int(v * a))
        img.paste(colour, box[:2], rim)
        img.paste(layer.crop(box), box[:2], mask)

    def finish(self, img, t: float):
        """Light, fog, dust and grain over the finished drawing."""
        _, light, colour, dark = _picture(self.source)
        if self.move:  # the picture is the subject: nothing may hide it
            img.paste(ImageChops.multiply(img, _grain()[int(t * 24) % 4]))
            return
        img.paste(ImageChops.multiply(img, light))
        fog, w = _fog(), SIZE[0]
        for y, speed, side in ((1080, 46, 1), (1230, 80, -1)):
            shift = int(t * speed * SS * side) % w
            img.paste(colour, (0, y * SS), fog.crop((shift, 0, shift + w, fog.height)))
        d = ImageDraw.Draw(img)
        for i in range(34):
            x = (i * 397 + t * (6 + i % 7 * 3)) % (W + 40) - 20
            y = (i * 613 - t * (9 + i % 5 * 5)) % 1500 + 120
            a = 0.35 + 0.65 * abs(math.sin(t * 0.9 + i))
            under = img.getpixel((min(SIZE[0] - 1, max(0, int(x * SS))), min(SIZE[1] - 1, int(y * SS))))
            r = (0.8 + i % 3 * 0.7) * SS
            fill = tuple(int(u + (c - u) * a * 0.6) for u, c in zip(under, colour))
            d.ellipse((x * SS - r, y * SS - r, x * SS + r, y * SS + r), fill=fill)
        img.paste(ImageChops.multiply(img, _grain()[int(t * 24) % 4]))


THEMES["cinema"] = Cinema()
