"""The ``stroll`` theme: flat drawn places that scroll past the characters while they walk.

A scene of this theme can have, besides its ``decor`` (:data:`SETS`):

* ``"travel"``: ``"walk"``, ``"run"`` or ``"still"``. The characters walk on the spot and the place moves,
  the far layers slower than the near ones;
* ``"light"``: ``"cool"``, ``"warm"`` or ``"night"``. ``{"who": "fx", "do": "light", "light": "warm"}``
  changes it on a word, like a wash of watercolour;
* ``"shot": "close"``: the first actor seen close up, in front of a plain background.

Every layer is a strip drawn once per light, which repeats after :data:`LOOP` pixels. Strips are pasted at the
final size; only the characters, drawn by :mod:`mimo.scene`, use the supersampled canvas.
"""

from __future__ import annotations

import math
import random
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from mimo.pen import SS, Pen
from mimo.themes import THEMES, H, Pop, W, unknown_decor

LOOP = 2400  # every strip repeats after this many pixels
TALL = 1290  # height of the strips
FLOOR = 1290  # where the feet are in the drawings
BACK = 1100  # where the floor starts
MARGIN = 2  # spare pixels around the visible part, for camera moves that stop between two pixels
SPEEDS = {"still": 0.0, "walk": 250.0, "run": 520.0}  # pixels per second
WASH = 1.6  # seconds for the light to change
VEHICLE_EVERY = 15.0  # seconds between two trams, trains or boats

NAVY = (27, 31, 54)
LIGHTS = {
    "cool": dict(
        sky=(184, 208, 198), sun=(205, 222, 210), far=(127, 165, 160), far2=(147, 181, 173), wall=(118, 158, 153),
        wall2=(101, 144, 143), wall3=(128, 166, 157), base=(87, 128, 130), glass=(184, 208, 198), shine=(250, 250, 247),
        cloth=(66, 128, 130), deep=(47, 58, 84), lamp=(250, 226, 160), leaf=(58, 104, 108), leaf2=(92, 142, 138),
        cart=(66, 128, 130), cart2=(52, 104, 110), stone=(143, 176, 168), seam=(101, 140, 137), shade=(120, 156, 152),
        hill=(147, 181, 173), paper=(160, 190, 182), paper2=(172, 200, 191), outside=(200, 220, 212), line=NAVY,
    ),
    "warm": dict(
        sky=(251, 223, 168), sun=(255, 236, 196), far=(238, 194, 134), far2=(247, 212, 156), wall=(228, 172, 112),
        wall2=(212, 152, 100), wall3=(236, 186, 126), base=(190, 128, 92), glass=(254, 230, 172), shine=(255, 250, 236),
        cloth=(200, 104, 76), deep=(78, 58, 78), lamp=(255, 246, 214), leaf=(70, 116, 108), leaf2=(112, 152, 126),
        cart=(196, 98, 72), cart2=(160, 78, 66), stone=(224, 194, 150), seam=(180, 144, 114), shade=(202, 166, 132),
        hill=(247, 212, 156), paper=(246, 212, 158), paper2=(251, 224, 178), outside=(255, 238, 196), line=NAVY,
    ),
    "night": dict(
        sky=(46, 60, 104), sun=(238, 234, 206), far=(60, 76, 122), far2=(118, 122, 142), wall=(74, 90, 134),
        wall2=(66, 80, 124), wall3=(82, 98, 142), base=(58, 70, 112), glass=(246, 208, 122), shine=(255, 236, 184),
        cloth=(86, 118, 160), deep=(36, 42, 72), lamp=(255, 232, 160), leaf=(40, 66, 90), leaf2=(64, 96, 116),
        cart=(62, 100, 134), cart2=(48, 78, 112), stone=(122, 138, 176), seam=(90, 104, 146), shade=(102, 118, 158),
        hill=(66, 82, 128), paper=(88, 102, 146), paper2=(98, 112, 156), outside=(40, 52, 94), line=(20, 23, 44),
    ),
}  # fmt: skip

# The decors of the other themes, and the closest place of this one.
FROM_POP = {
    "city": "street", "mountains": "forest", "beach": "seaside", "night": "street", "office": "hall",
    "bedroom": "hall", "studio": "hall",
}  # fmt: skip


class Sheet:
    """A transparent strip drawn at twice its size, then reduced."""

    def __init__(self, width: int, height: int, light: str):
        self.width, self.colours = width, LIGHTS[light]
        self.image = Image.new("RGBA", (width * 2, height * 2), (0, 0, 0, 0))
        self.brush = ImageDraw.Draw(self.image)

    def done(self) -> Image.Image:
        return self.image.reduce(2)

    def _colour(self, name):
        return self.colours[name] if isinstance(name, str) else name

    def line(self, pts, width=4.0, colour="line", closed=False):
        pts = [(x * 2, y * 2) for x, y in (*pts, pts[0])[: len(pts) + closed]]
        self.brush.line(pts, fill=self._colour(colour), width=round(width * 2), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.brush.ellipse((x - width, y - width, x + width, y + width), fill=self._colour(colour))

    def shape(self, pts, fill, line=4.0):
        self.brush.polygon([(x * 2, y * 2) for x, y in pts], fill=self._colour(fill))
        if line:
            self.line(pts, line, closed=True)

    def box(self, x, y, w, h, fill, line=4.0, radius=0):
        self.brush.rounded_rectangle(
            (x * 2, y * 2, (x + w) * 2, (y + h) * 2), radius * 2, fill=self._colour(fill),
            outline=self.colours["line"] if line else None, width=round(line * 2),
        )  # fmt: skip

    def disc(self, x, y, r, fill, line=0.0, ry=None):
        ry = ry or r
        self.brush.ellipse(
            ((x - r) * 2, (y - ry) * 2, (x + r) * 2, (y + ry) * 2), fill=self._colour(fill),
            outline=self.colours["line"] if line else None, width=round(line * 2),
        )  # fmt: skip

    def glass(self, x, y, w, h, line=3.0, radius=4, fill="glass"):
        """A window with two slanted reflections."""
        self.box(x, y, w, h, fill, line, radius)
        for k in (0.3, 0.5):
            self.line([(x + w * k, y + h * 0.25), (x + w * (k - 0.16), y + h * 0.62)], 2.5, "shine")

    def crown(self, x, y, k=1.0, seed=3):
        """The leaves of a tree around (x, y): one outline for all the round parts, and small strokes."""
        parts = [(x - 90 * k, y, 120 * k), (x + 80 * k, y - 20 * k, 130 * k), (x - 10 * k, y - 130 * k, 140 * k)]
        for grow, colour in ((4, "line"), (0, "leaf")):
            for cx, cy, r in parts:
                self.disc(cx, cy, r + grow, colour)
        rng = random.Random(seed)
        for _ in range(round(46 * k)):
            a, b = x + rng.uniform(-190, 190) * k, y + rng.uniform(-240, 100) * k
            if any(math.dist((a, b), (cx, cy)) < r - 22 for cx, cy, r in parts):
                self.line([(a, b), (a + 12, b + 9)], 2.5, "leaf2")


# ----------------------------------------------------------------------------- strips shared by several places


def _towers(s: Sheet):
    rng, x = random.Random(4), 0
    while x < LOOP - 60:
        w, top = min(rng.randint(120, 230), LOOP - x), rng.randint(330, 640)
        s.box(x, top, w, TALL - top, "far", 0)
        if rng.random() < 0.5:
            s.box(x + w * 0.3, top - 50, w * 0.12, 50, "far", 0)
        for y in range(top + 40, 1000, 62):
            for a in range(int(x + 24), int(x + w - 30), 46):
                if rng.random() < 0.55:
                    s.box(a, y, 18, 28, "far2", 0)
        x += w


def _wave(base, high, turns, shift):
    """A hilly outline whose two ends meet, so that the strip repeats without a seam."""
    return [
        (x, base - high * (0.6 * math.sin(math.tau * turns * x / LOOP + shift)
                           + 0.4 * math.sin(math.tau * (turns + 2) * x / LOOP + shift * 2)))
        for x in range(0, LOOP + 1, 24)
    ]  # fmt: skip


def _hills(s: Sheet):
    for base, high, turns, colour in ((620, 90, 3, "hill"), (760, 80, 4, "far")):
        s.shape([*_wave(base, high, turns, base), (LOOP, TALL), (0, TALL)], colour, 0)


def _lamp(s: Sheet, x, y=1130):
    s.box(x - 13, 300, 26, y - 250, "deep")
    s.box(x - 30, y, 60, 60, "deep", radius=4)
    arm = [(x, 320), (x, 270), (x + 40, 240), (x + 120, 240)]
    s.line(arm, 13), s.line(arm, 6, "deep")
    s.shape([(x + 84, 252), (x + 156, 252), (x + 172, 292), (x + 68, 292)], "lamp")


def _bench(s: Sheet, x):
    for y, h in ((1070, 18), (1020, 22)):
        s.box(x - 130, y, 260, h, "deep", radius=4)
    for k in (-100, 100):
        s.box(x + k - 6, 1086, 12, 90, "line", 0)


# ----------------------------------------------------------------------------- the street


def _houses(s: Sheet):
    rng, x = random.Random(11), 0
    for i, w in enumerate((380, 330, 420, 360, 470, 440)):
        top = rng.choice((470, 540, 600, 505))
        s.box(x, top, w, 700, ("wall", "wall2", "wall3")[i % 3])
        s.box(max(0, x - 8), top - 18, w + 16, 26, "deep", 0)
        columns = 3 if w > 400 else 2
        for y in range(top + 55, 830, 150):
            for k in range(columns):
                a = x + w * (k + 0.5) / columns - 36
                s.glass(a, y, 72, 96)
                s.line([(a + 36, y), (a + 36, y + 96)], 2.5)
                s.box(a - 8, y + 98, 88, 10, "deep", 0)
        s.box(x + 26, 880, w - 52, 210, "base")  # the shop
        s.glass(x + 44, 925, w - 190, 130)
        s.box(x + w - 122, 915, 76, 175, "deep")
        s.glass(x + w - 110, 930, 52, 70, 2.5)
        left, step = x + 14, (w - 28) / 7  # its striped awning
        for k in range(7):
            a, b = left + step * k, left + step * (k + 1)
            s.shape([(a, 868), (b, 868), (b, 910), ((a + b) / 2, 922), (a, 910)], ("cloth", "shine")[k % 2], 3)
        for _ in range(9):  # a few bricks
            a, y = x + rng.randint(20, w - 50), rng.randint(top + 30, 850)
            s.line([(a, y), (a + rng.randint(10, 24), y)], 2, "deep")
        x += w


def _street_front(s: Sheet):
    _lamp(s, 420), _lamp(s, 1620)
    s.box(965, 620, 30, 560, "deep")
    s.crown(980, 560)
    s.box(890, 1120, 180, 74, "base", radius=6)
    _bench(s, 2010)


def _tram(s: Sheet):
    w = s.width
    body = [(16, 120), (60, 40), (w - 60, 40), (w - 16, 120), (w - 10, 372), (10, 372)]
    s.shape(body, "cart", 0), s.box(12, 296, w - 24, 76, "cart2", 0)
    s.line(body, 5, closed=True), s.line([(12, 296), (w - 12, 296)], 4)
    for a in (420, 980):
        s.box(a, 14, 190, 28, "cart2", radius=6)
    x = 96
    while x < w - 200:
        if (x // 170) % 3 == 1:
            for k in (0, 74):
                s.box(x + k, 92, 70, 262, "cart", radius=4)
                s.glass(x + k + 12, 110, 46, 140)
            x += 176
        else:
            s.glass(x, 104, 150, 130, 4, 10)
            x += 180
    s.glass(28, 118, 52, 118, 4, 8), s.glass(w - 80, 118, 52, 118, 4, 8)
    s.disc(w - 38, 326, 14, "lamp", 3.5)
    for a in range(120, w - 120, 330):
        s.box(a, 372, 170, 34, "line", 0, 8)
        for k in (34, 128):
            s.disc(a + k, 398, 26, "deep", 4.5)


# ----------------------------------------------------------------------------- the station


def _station_wall(s: Sheet):
    s.box(0, 330, LOOP, 770, "wall", 0)
    s.box(0, 330, LOOP, 26, "deep", 0), s.box(0, 1000, LOOP, 100, "base", 0)
    s.line([(0, 1000), (LOOP, 1000)], 4)
    for i, x in enumerate(range(0, LOOP, 400)):
        s.box(x + 6, 356, 54, 744, "wall2")
        arch = [(x + 230 + 130 * math.cos(a), 580 - 150 * math.sin(a)) for a in np.linspace(math.pi, 0, 24)]
        s.shape([(x + 100, 880), *arch, (x + 360, 880)], "glass")
        for a in (165, 230, 295):
            s.line([(x + a, 440 if a == 230 else 462), (x + a, 880)], 3)
        s.line([(x + 100, 640), (x + 360, 640)], 3)
        s.box(x + 88, 880, 284, 14, "deep", 0)
        for k in range(4):
            y = 400 + (k * 137 + i * 61) % 560
            s.line([(x + 72, y), (x + 90, y)], 2, "deep")


def _train(s: Sheet):
    w = s.width
    for k in range(3):  # three carriages
        x, width = 8 + k * (w // 3), w // 3 - 16
        s.box(x, 36, width, 336, "cart", 5, 26)
        s.box(x + 5, 268, width - 10, 34, "shine", 0)
        s.line([(x + 4, 268), (x + width - 4, 268)], 3), s.line([(x + 4, 302), (x + width - 4, 302)], 3)
        for a in range(x + 40, x + width - 130, 150):
            s.glass(a, 96, 112, 122, 4, 14)
        for a in (x + 60, x + width - 210):
            s.box(a, 372, 150, 30, "line", 0, 8)
            for c in (28, 116):
                s.disc(a + c, 396, 25, "deep", 4.5)
        if k:
            s.box(x - 22, 90, 26, 250, "deep")


def _station_front(s: Sheet):
    s.box(0, 236, LOOP, 44, "deep", 0), s.line([(0, 280), (LOOP, 280)], 5), s.line([(0, 236), (LOOP, 236)], 5)
    for x in (260, 1060, 1860):
        s.box(x - 26, 280, 52, 900, "cart2")
        s.box(x - 42, 1120, 84, 66, "deep", radius=4)
        s.shape([(x - 26, 390), (x - 110, 280), (x + 110, 280), (x + 26, 390)], "cart2")
    s.box(655, 280, 10, 70, "line", 0)  # the clock
    s.disc(660, 410, 66, "shine", 6)
    for angle in range(0, 360, 30):
        c, t = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        s.line([(660 + 50 * c, 410 + 50 * t), (660 + 56 * c, 410 + 56 * t)], 2.5)
    s.line([(660, 410), (660, 368)], 4), s.line([(660, 410), (690, 426)], 4)
    for x in (1380, 1540):
        s.box(x, 280, 8, 60, "line", 0)
    s.box(1350, 340, 230, 84, "deep", radius=8)  # a sign without words
    for k, width in enumerate((150, 100)):
        s.box(1376, 362 + 26 * k, width, 10, "lamp", 0, 5)
    _bench(s, 1480), _bench(s, 2180)
    s.box(560, 1040, 130, 150, "cloth", radius=12), s.box(600, 1012, 50, 30, "base")  # a suitcase
    for x in (590, 660):
        s.line([(x, 1044), (x, 1186)], 3)


# ----------------------------------------------------------------------------- the forest


def _firs(s: Sheet):
    rng = random.Random(8)
    for layer, (count, colour, base) in enumerate(((12, "wall3", 1080), (9, "wall", 1110))):
        for i in range(count):
            x, high = (i + rng.uniform(0.35, 0.65)) * LOOP / count, rng.uniform(430, 600) + 40 * layer
            half = high * 0.2
            s.box(x - 9, base - 60, 18, 90, "deep", 0)
            for k in range(3):
                top, low = base - high + high * 0.24 * k, base - 40 - high * 0.27 * (2 - k)
                wide = half * (0.55 + 0.22 * k)
                s.shape([(x, top), (x + wide, low), (x - wide, low)], colour, 3 * layer)
    s.shape([*_wave(1040, 22, 5, 1), (LOOP, TALL), (0, TALL)], "wall2", 0)


def _forest_front(s: Sheet):
    for x, k, seed in ((300, 1.15, 3), (1240, 0.95, 5), (1930, 1.25, 9)):
        s.shape([(x - 26 * k, 1180), (x - 16 * k, 700), (x + 16 * k, 700), (x + 26 * k, 1180)], "deep")
        s.line([(x, 860), (x + 70 * k, 770)], 9)
        s.crown(x, 620, k, seed)
    for x, r in ((620, 60), (700, 46), (1560, 66), (2210, 54)):  # bushes
        s.disc(x, 1160, r + 4, "line"), s.disc(x, 1160, r, "leaf")
        s.box(x - r - 6, 1176, 2 * r + 12, 60, (0, 0, 0, 0), 0)
        for k in range(3):
            s.line([(x - 24 + 20 * k, 1130 + 8 * k), (x - 14 + 20 * k, 1138 + 8 * k)], 2.5, "leaf2")
    for x, k in ((900, 1.0), (948, 0.7), (1700, 0.9)):  # mushrooms
        s.box(x - 9 * k, 1150, 18 * k, 34, "shine", 3, 6)
        cap = [(x + 34 * k * math.cos(a), 1156 - 36 * k * math.sin(a)) for a in np.linspace(math.pi, 0, 16)]
        s.shape(cap, (222, 74, 66), 3.5)
        for dx, dy in ((-14, 14), (4, 24), (16, 10)):
            s.disc(x + dx * k, 1156 - dy * k, 4 * k, "shine")
    for x in range(40, LOOP, 118):  # tufts of grass
        s.line([(x, 1182), (x - 9, 1160)], 2.5, "leaf"), s.line([(x + 5, 1182), (x + 13, 1156)], 2.5, "leaf")


# ----------------------------------------------------------------------------- the seaside


def _sea(s: Sheet):
    for x, w, high in ((300, 420, 90), (1500, 560, 130)):  # islands
        pts = [(x + w * u, 800 - high * math.sin(math.pi * u) * (1 + 0.25 * math.sin(9 * u))) for u in
               np.linspace(0, 1, 24)]  # fmt: skip
        s.shape(pts, "far", 0)
    s.box(0, 800, LOOP, TALL - 800, "wall", 0), s.box(0, 930, LOOP, TALL - 930, "wall2", 0)
    s.line([(0, 800), (LOOP, 800)], 3)
    rng = random.Random(6)
    for _ in range(90):
        x, y = rng.randint(20, LOOP - 90), rng.randint(816, 1070)
        w = 20 + (y - 800) * 0.16
        s.line([(x, y), (x + w / 2, y - 4), (x + w, y)], 2, "far2")


def _boat(s: Sheet):
    s.shape([(40, 330), (460, 330), (400, 400), (90, 400)], "cart", 5)
    s.box(66, 346, 350, 14, "shine", 0)
    s.line([(250, 330), (250, 30)], 6)
    s.shape([(262, 50), (430, 300), (262, 300)], "shine", 4), s.shape([(238, 80), (110, 300), (238, 300)], "lamp", 4)
    s.shape([(250, 30), (310, 44), (250, 60)], (222, 74, 66), 3)


def _seaside_front(s: Sheet):
    for y in (962, 1030):
        s.box(0, y, LOOP, 12, "deep", 0)
        s.line([(0, y), (LOOP, y)], 2.5), s.line([(0, y + 12), (LOOP, y + 12)], 2.5)
    for x in range(60, LOOP, 160):
        s.box(x - 9, 944, 18, 246, "deep", 3), s.disc(x, 938, 13, "deep", 3)
    _lamp(s, 420), _lamp(s, 1620)
    trunk = [(1000 + 46 * math.sin(1.5 * u), 1180 - 640 * u) for u in np.linspace(0, 1, 12)]
    s.line(trunk, 19), s.line(trunk, 14, "base")
    for x, y in trunk[1:-1:2]:
        s.line([(x - 12, y), (x + 12, y - 5)], 2)
    x, y = trunk[-1]
    for far, up in ((-235, 0), (235, 0), (-205, 95), (205, 95), (-95, 150), (100, 150)):  # leaves that hang
        curve = [(x + far * u, y - up * u - 190 * u * (1 - u) + 130 * u * u) for u in np.linspace(0, 1, 14)]
        under = [(a, b + 46 * math.sin(math.pi * u) ** 0.7) for (a, b), u in zip(curve, np.linspace(0, 1, 14))]
        s.shape([*curve, *reversed(under[1:-1])], "leaf", 3.5)
        s.line([(a, b + 14) for a, b in curve[2:-2]], 2, "leaf2")
    for dx, dy in ((-16, 16), (14, 20)):
        s.disc(x + dx, y + dy, 15, "base", 3)
    s.box(920, 1120, 200, 74, "base", radius=6)
    _bench(s, 2020)


# ----------------------------------------------------------------------------- the hall, indoors


def _hall_wall(s: Sheet):
    s.box(0, 0, LOOP, 1100, "paper", 0)
    for x in range(0, LOOP, 100):
        s.box(x, 0, 44, 860, "paper2", 0)
    s.box(0, 860, LOOP, 240, "wall3", 0), s.box(0, 850, LOOP, 16, "deep", 0), s.box(0, 1072, LOOP, 28, "deep", 0)
    for x in range(20, LOOP, 200):
        s.box(x, 896, 160, 150, "wall", 3)
    for x in (100, 1300):  # wide windows
        s.glass(x, 430, 400, 380, 6, fill="outside")
        s.line([(x + 200, 430), (x + 200, 810)], 4), s.line([(x, 600), (x + 400, 600)], 4)
        s.box(x - 16, 806, 432, 20, "deep", radius=4)
        for side in (x - 44, x + 372):
            s.shape([(side, 390), (side + 72, 390), (side + 60, 780), (side + 10, 780)], "cloth")
            for k in (20, 38, 54):
                s.line([(side + k, 400), (side + k - 3, 770)], 2)
        s.box(x - 60, 372, 520, 20, "deep", radius=8)
    for x, y, w, h in ((640, 480, 170, 210), (1840, 520, 220, 160)):  # pictures on the wall
        s.box(x, y, w, h, "deep"), s.box(x + 16, y + 16, w - 32, h - 32, "outside", 3)
        s.shape([(x + 22, y + h - 20), (x + w * 0.42, y + h * 0.45), (x + w - 22, y + h - 20)], "leaf2", 0)
    for x in (900, 2140):  # doors
        s.box(x - 14, 470, 218, 630, "deep"), s.box(x, 486, 190, 614, "base")
        for y, h in ((520, 220), (790, 240)):
            s.box(x + 30, y, 130, h, "wall2", 3)
        s.disc(x + 162, 770, 11, "lamp", 3)


def _hall_front(s: Sheet):
    for x in (560, 1760):  # plants
        for a, far in ((-150, 150), (-122, 210), (-95, 240), (-68, 215), (-36, 150)):
            r = math.radians(a)
            tip = (x + far * math.cos(r), 1050 + far * math.sin(r))
            side = (18 * math.sin(r), -18 * math.cos(r))
            mid = (x + far * 0.6 * math.cos(r), 1050 + far * 0.6 * math.sin(r))
            s.shape([(x, 1056), (mid[0] + side[0], mid[1] + side[1]), tip, (mid[0] - side[0], mid[1] - side[1])],
                    "leaf", 3.5)  # fmt: skip
        s.shape([(x - 62, 1050), (x + 62, 1050), (x + 46, 1190), (x - 46, 1190)], "cloth")
    s.box(1190, 640, 14, 540, "deep", 3), s.disc(1197, 1184, 52, "deep", 3, 12)  # a floor lamp
    s.shape([(1140, 560), (1254, 560), (1290, 680), (1104, 680)], "lamp")
    s.box(2170, 1070, 200, 20, "cloth", radius=8)  # a small bench
    for x in (2186, 2342):
        s.box(x, 1090, 12, 96, "line", 0)


# ----------------------------------------------------------------------------- floors


def _floor(light: str, decor: str, scroll: float, left: float, width: int, height: int) -> Image.Image:
    """The ground from :data:`BACK` down, in perspective; ``left`` is the first visible column."""
    c = LIGHTS[light]
    grass = decor == "forest"
    img = Image.new("RGB", (width * 2, height * 2), c["leaf2"] if grass else c["stone"])
    d = ImageDraw.Draw(img)

    def at(wx, y):  # the floor moves exactly with the feet at FLOOR, and slower behind them
        return ((540 + (wx - scroll) * (0.74 + (y - BACK) / (FLOOR - BACK) * 0.26) - left) * 2, (y - BACK) * 2)

    low, first = BACK + height, int((scroll - 1500) // 1200)
    if grass:
        d.polygon([(0, 160), (width * 2, 160), (width * 2, 1040), (0, 1040)], fill=c["stone"])  # the path
        for y in (160, 1040):
            d.line((0, y, width * 2, y), fill=c["leaf"], width=8)
    elif decor != "hall":
        for k in range(first, first + 5):  # shadows of the lampposts
            for off in (0, 560):
                x = k * 1200 + off
                d.polygon([at(x, BACK), at(x + 60, BACK), at(x - 330, low), at(x - 480, low)], fill=c["shade"])
    if decor == "station":
        d.rectangle((0, 56, width * 2, 100), fill=c["lamp"], outline=c["seam"], width=5)
    rows = (
        () if grass else (1168, 1262, 1400, 1610) if decor != "seaside" else (1140, 1186, 1240, 1310, 1400, 1520, 1690)
    )
    for y in rows:
        d.line((0, (y - BACK) * 2, width * 2, (y - BACK) * 2), fill=c["seam"], width=5)
    step = 260 if decor != "hall" else 190
    start = int((scroll - 1500) // step)
    for k in range(start, start + 3000 // step + 2):
        x, rng = k * step, random.Random(k)
        if not grass and decor != "seaside":
            d.line([at(x, BACK + 3), at(x, low)], fill=c["seam"], width=5)
        for _ in range(3):  # cracks, pebbles or tufts
            y = rng.uniform(1190, 1600) if grass else rng.uniform(1130, 1900)
            px, py = at(x + rng.uniform(20, step - 30), y)
            if grass:
                d.ellipse((px, py, px + 22, py + 12), fill=c["seam"])
            else:
                d.line((px, py, px + 36, py - 12), fill=c["seam"], width=5)
    d.line((0, 0, width * 2, 0), fill=c["line"] if not grass else c["leaf"], width=14)
    return img.reduce(2)


# ----------------------------------------------------------------------------- the places

# Back layers as (drawing, share of the walking speed), then what passes by as (drawing, width, top, own speed),
# then the front layer, which stands just behind the characters.
SETS = {
    "street": dict(back=((_towers, 0.12), (_houses, 0.38)), passing=(_tram, 1500, 664, 235), front=_street_front),
    "station": dict(back=((_towers, 0.1), (_station_wall, 0.42)), passing=(_train, 1800, 664, 290),
                    front=_station_front),
    "forest": dict(back=((_hills, 0.1), (_firs, 0.36)), passing=None, front=_forest_front),
    "seaside": dict(back=((_sea, 0.08),), passing=(_boat, 500, 500, 85), front=_seaside_front),
    "hall": dict(back=((_hall_wall, 0.55),), passing=None, front=_hall_front),
}  # fmt: skip
FRONT_SPEED = 0.86  # the speed of the floor under its feet


@lru_cache(maxsize=24)
def _strip(paint, light: str) -> Image.Image:
    sheet = Sheet(LOOP, TALL, light)
    paint(sheet)
    return sheet.done()


@lru_cache(maxsize=6)
def _vehicle(paint, width: int, light: str) -> Image.Image:
    sheet = Sheet(width, 460, light)
    paint(sheet)
    return sheet.done()


@lru_cache(maxsize=3)
def _sky(light: str) -> Image.Image:
    c = LIGHTS[light]
    img = Image.new("RGB", (W * 2, 1200 * 2), c["sky"])
    d = ImageDraw.Draw(img)
    if light == "night":
        rng = random.Random(2)
        for _ in range(90):
            x, y, r = rng.uniform(0, W * 2), rng.uniform(0, 1300), rng.choice((2, 2, 3, 4))
            d.ellipse((x - r, y - r, x + r, y + r), fill=c["sun"])
    d.ellipse((1430, 470, 1890, 930) if light != "night" else (1500, 520, 1780, 800), fill=c["sun"])
    if light == "night":
        d.ellipse((1440, 490, 1700, 750), fill=c["sky"])
    return img.reduce(2)


@lru_cache(maxsize=1)
def _paper() -> Image.Image:
    noise = np.random.default_rng(1).normal(250, 3, (H, W)).clip(0, 255).astype(np.uint8)
    return Image.merge("RGB", [Image.fromarray(noise).resize((W * SS, H * SS), Image.NEAREST)] * 3)


@lru_cache(maxsize=1)
def _blots() -> np.ndarray:
    """Soft noise from 0 to 1: where the new light arrives first."""
    noise = np.random.default_rng(2).random((14, 9)) * 255
    img = Image.fromarray(noise.astype(np.uint8)).resize((W // 4, H // 4), Image.BICUBIC)
    return np.asarray(img.filter(ImageFilter.GaussianBlur(4)), dtype=np.float32) / 255


def _wash(u: float) -> Image.Image:
    """The mask of a change of light: blots that grow from left to right."""
    field = _blots() * 0.55 + np.linspace(0.45, 0.0, W // 4)[None]
    mask = np.clip((field - 1.02 + u * 1.35) * 5, 0, 1) * 255
    return Image.fromarray(mask.astype(np.uint8))


@lru_cache(maxsize=6)
def _near_post(wide: bool, light: str) -> Image.Image:
    """Something dark and out of focus, very close to the camera."""
    width = 230 if wide else 170
    img = Image.new("RGBA", (width + 80, H), (*LIGHTS[light]["line"], 0))
    ImageDraw.Draw(img).rectangle((40, 0, 40 + width, H), fill=(*LIGHTS[light]["line"], 255))
    return img.filter(ImageFilter.GaussianBlur(9))


def _repeat(img: Image.Image, strip: Image.Image, x: float, y: int) -> None:
    x = math.floor(x) % LOOP - LOOP
    while x < img.width:
        if x + LOOP > 0:
            img.paste(strip, (x, y), strip)
        x += LOOP


def _place(decor: str, light: str, t: float, scroll: float, box, drop: int) -> Image.Image:
    """The set seen through ``box`` (left, top, width, height), at the final size."""
    left, top, width, height = box
    place, c = SETS[decor], LIGHTS[light]
    img = Image.new("RGB", (width, height), c["sky"])
    img.paste(_sky(light), (-left, -top))
    middle = 540 - left  # layers slide around the centre of the picture
    y = drop - top

    def shift(speed):
        return middle - 540 - scroll * speed

    for paint, speed in place["back"]:
        _repeat(img, _strip(paint, light), shift(speed), y)
    if place["passing"]:
        paint, length, high, speed = place["passing"]
        x = (t * speed + length * 0.45) % (VEHICLE_EVERY * speed + length) - length
        if x < W + 400:
            vehicle = _vehicle(paint, length, light)
            img.paste(vehicle, (int(x + middle - 540), int(y + high + 2 * math.sin(t * 9))), vehicle)
    floor = BACK + y
    if floor < height:
        img.paste(_floor(light, decor, scroll, left, width, height - floor), (0, floor))
    _repeat(img, _strip(place["front"], light), shift(FRONT_SPEED), y)
    return img


class Stroll(Pop):
    name = "stroll"
    scrolls = True
    decor_name = "street"
    bg_color = LIGHTS["cool"]["sky"]
    stroke = dict(
        bg=(250, 250, 247), ink=NAVY, dim=(86, 98, 122), accent=(240, 170, 60), red=(222, 74, 66),
        green=(62, 146, 112), blue=(66, 122, 176),
    )  # fmt: skip
    text = dict(
        ink=(255, 255, 255), dim=(226, 232, 230), accent=(255, 214, 102), red=(255, 116, 100), green=(150, 230, 180),
        blue=(150, 206, 246),
    )  # fmt: skip
    text_stroke = (5, NAVY)
    caption = dict(color=(255, 255, 255), highlight=(255, 214, 102), stroke=(5, NAVY), weight=2)
    fig_color = NAVY
    head_fill = (250, 250, 247)
    decors = tuple(SETS)

    def variant(self, decor):
        decor = FROM_POP.get(decor, decor) or "street"
        if decor not in SETS:
            raise SystemExit(unknown_decor(decor))
        theme = Stroll()
        theme.decor_name = decor
        return theme

    def background(self):
        return None

    def ground(self, pen, y, t):
        """The place has its own floor."""

    def stage(self, img, scene, t: float):
        """The place behind the characters, at time ``t`` of the video."""
        before, now, u = scene.light(t)
        if scene.close:
            self._plain(img, before, now, u, t)
            return
        cx, cy, zoom = scene.camera(t)
        width, height = W / zoom, H / zoom
        left, top = 540 - width / 2, cy - height / 2
        box = (
            math.floor(left) - MARGIN, math.floor(top) - MARGIN, math.ceil(width) + 2 * MARGIN + 1,
            math.ceil(height) + 2 * MARGIN + 1,
        )  # fmt: skip
        scroll = scene.scroll(t) + cx - 540
        drop = round((scene.ground or 1250) - FLOOR)
        view = _place(self.decor_name, now, t, scroll, box, drop)
        if u < 1:
            old = _place(self.decor_name, before, t, scroll, box, drop)
            view = Image.composite(view, old, _wash(u).resize(view.size, Image.BICUBIC))
        x, y = left - box[0], top - box[1]
        how = Image.NEAREST if zoom == 1 and x == int(x) and y == int(y) else Image.BILINEAR
        img.paste(view.resize(img.size, how, box=(x, y, x + width, y + height)))

    def shadow(self, scene, t: float):
        before, now, u = scene.light(t)
        a, b = (LIGHTS[name]["seam"] for name in (before, now))
        return tuple(round((p + (q - p) * u) * 0.85) for p, q in zip(a, b))

    def _plain(self, img, before: str, now: str, u: float, t: float):
        """Quiet slanted bands, for the close shots."""
        view = [LIGHTS[name]["stone"] for name in (before, now)]
        paper = tuple(round(a + (b - a) * u) for a, b in zip(*view))
        img.paste(paper, (0, 0, *img.size))
        pen = Pen(img)
        band = tuple(min(255, c + 8) for c in paper)
        for k in range(-1, 9):
            x = -500 + k * 260 - (t * 40) % 260
            pen.poly_fill([(x, 2000), (x + 90, 2000), (x + 700, -80), (x + 610, -80)], band)

    def finish(self, img, t: float):
        """A little grain, like paper. It never moves: a grain that changes makes the file five times heavier."""
        img.paste(ImageChops.multiply(img, _paper()))

    def pass_by(self, img, scene, t: float):
        """From time to time, something out of focus passes between the camera and the characters."""
        if scene.close or not scene.scroll(t):
            return
        every, reach = 4800.0, 2.5  # it moves 2.5 times faster than the feet
        x = 540 + (1700.0 - scene.scroll(t)) % every * reach - 300
        if x < W:
            post = _near_post(self.decor_name == "forest", scene.light(t)[1])
            big = post.resize((post.width * SS, post.height * SS), Image.BILINEAR)
            img.paste(big, (int(x * SS), 0), big)


THEMES["stroll"] = Stroll()
