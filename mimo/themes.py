"""Visual themes: colours, backgrounds, ground, decor, figure costume and caption style.

* ``chalk``: white chalk lines on a black board, spoken word highlighted in yellow;
* ``ink``: minimal black ink on white paper with a red accent and a big expressive head;
* ``pop``: flat colour illustration with seven scene decors (the default);
* ``cave``: prehistoric cave with a campfire and a caveman;
* ``cinema``: painted, film-like sets with light, fog and grain (in :mod:`mimo.cinema`);
* ``stroll``: flat drawn places that scroll past the walking characters (in :mod:`mimo.stroll`).

The background is static and drawn in screen space. The ground and decor are drawn in world
space, so they follow the camera.
"""

from __future__ import annotations

import difflib
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from mimo.pen import SS, circle

W, H = 1080, 1920


class Theme:
    """Base theme (``chalk``). Subclasses override colours and drawing hooks."""

    name = "chalk"
    bg_color = (10, 10, 12)
    # Palette for drawn objects.
    stroke = dict(
        bg=(10, 10, 12),
        ink=(238, 238, 232),
        dim=(140, 140, 136),
        accent=(255, 205, 60),
        red=(236, 84, 72),
        green=(112, 212, 124),
        blue=(110, 170, 255),
    )
    # Palette for text placed in the scene.
    text = dict(
        ink=(238, 238, 232),
        dim=(140, 140, 136),
        accent=(255, 205, 60),
        red=(236, 84, 72),
        green=(112, 212, 124),
        blue=(130, 185, 255),
    )
    text_stroke = None  # (width_px, colour) outline around scene text
    caption = dict(color=(236, 236, 230), highlight=(255, 205, 60), stroke=None, weight=2)
    fig_color = (238, 238, 232)
    fig_width = 1.0
    head_fill = (10, 10, 12)
    look: dict = {}
    decors: tuple = ()
    scrolls = False  # True when the place moves past the characters ("travel", "light" and "shot" of a scene)

    def background(self):
        """Full-frame background image at supersampled size, or None for a plain colour."""
        return None

    def background_at(self, age: float):
        """The background ``age`` seconds after the scene started."""
        return self.background()

    def with_picture(self, path, move: str = ""):
        """This theme in front of a picture. Only ``cinema`` uses one."""
        return self

    def stage(self, img, scene, t: float):
        """A place that depends on the scene (its camera, its light, how far it has moved), under everything else."""

    def pass_by(self, img, scene, t: float):
        """What passes in front of the characters."""

    def behind(self, img, actors, camera):
        """Drawn just before the actors."""

    def layer(self):
        """A separate canvas for the actors, given to :meth:`outline` afterwards; None draws them directly."""
        return None

    def outline(self, img, layer):
        """Put the actors' canvas on the picture."""

    def finish(self, img, t: float):
        """Drawn over the finished scene, under the captions."""

    def variant(self, decor):
        """This theme adjusted for a scene decor. Only ``pop`` has decors; other themes ignore them,
        so one scene file renders in every theme."""
        return self

    def ground(self, pen, y, t):
        pen.line([(-400, y + 3), (1480, y + 3)], 4, self.stroke["dim"], amp=1.0, seed=1)

    def decor(self, pen, t, ground):
        """Animated scenery drawn after the ground (the cave campfire, for example)."""

    @property
    def shadow_color(self):
        """Colour of the flat shadow under characters that have one."""
        return tuple(int(0.45 * c) for c in self.stroke["dim"])

    def shadow(self, scene, t: float):
        return self.shadow_color

    @property
    def head_k(self):
        return self.look.get("head_k", 1.0)


class Ink(Theme):
    name = "ink"
    bg_color = (252, 252, 249)
    stroke = dict(
        bg=(252, 252, 249),
        ink=(24, 24, 24),
        dim=(125, 125, 122),
        accent=(214, 52, 42),
        red=(214, 52, 42),
        green=(56, 150, 80),
        blue=(40, 100, 200),
    )
    text = dict(
        ink=(24, 24, 24),
        dim=(120, 120, 118),
        accent=(214, 52, 42),
        red=(214, 52, 42),
        green=(56, 150, 80),
        blue=(40, 100, 200),
    )
    caption = dict(color=(95, 95, 95), highlight=None, stroke=None, weight=1)
    fig_color = (24, 24, 24)
    head_fill = (252, 252, 249)
    look = dict(head_k=1.45, brows=True)

    def ground(self, pen, y, t):
        pen.line([(-400, y + 2), (1480, y + 2)], 2.5, self.stroke["dim"], amp=1.2, seed=1)


def _gradient(stops):
    """stops: [(y, rgb)] -> HxWx3 float array."""
    ys = np.arange(H)
    out = np.zeros((H, 3))
    for c in range(3):
        out[:, c] = np.interp(ys, [s[0] for s in stops], [s[1][c] for s in stops])
    return np.repeat(out[:, None, :], W, axis=1)


def _noise(scale, seed, blur):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, (H // scale, W // scale)).astype(np.float32)
    img = Image.fromarray(((n - n.min()) / (n.max() - n.min()) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
    img = img.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(img).astype(np.float32) / 255.0
    return (a - a.mean()) / (a.std() + 1e-6)


def _wavy(y0, amp, n, seed, x0=-20, x1=W + 20):
    pts = []
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        pts.append((x, y0 + amp * math.sin(i * 1.7 + seed) + amp * 0.5 * math.sin(i * 3.1 + seed * 2)))
    return pts


G = 1250  # reference ground line used by the static backdrops


def _soft(img, shapes, colour, blur):
    """Composite blurred ellipses (clouds, glows) of `colour` onto img."""
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    for cx, cy, rx, ry, a in shapes:
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=a)
    m = m.filter(ImageFilter.GaussianBlur(blur))
    return Image.composite(Image.new("RGB", (W, H), colour), img, m)


def _rays(img, sx, sy, colour, strength=40):
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    for k, ang in enumerate((-70, -52, -38, -22, -8, 8, 26, 44, 62)):
        a0, a1 = math.radians(90 + ang - 4), math.radians(90 + ang + 4)
        d.polygon(
            [
                (sx, sy),
                (sx + math.cos(a0) * 1800, sy + math.sin(a0) * 1800),
                (sx + math.cos(a1) * 1800, sy + math.sin(a1) * 1800),
            ],
            fill=strength + 12 * (k % 2),
        )
    m = m.filter(ImageFilter.GaussianBlur(25))
    return Image.composite(Image.new("RGB", (W, H), colour), img, m)


def _skyline(d, rng, y_top, y_var, colour, windows=None, wmin=70, wmax=150):
    x = -30
    while x < W + 30:
        w = int(rng.integers(wmin, wmax))
        top = int(y_top + rng.integers(0, y_var))
        d.rectangle((x, top, x + w, H), fill=colour)
        if windows:
            for wy in range(top + 24, G - 30, 46):
                for wx in range(x + 14, x + w - 20, 30):
                    lit = rng.random() < 0.35
                    d.rectangle((wx, wy, wx + 14, wy + 22), fill=windows[0] if lit else windows[1])
        x += w + int(rng.integers(4, 18))


def _bg_mountains():
    a = _gradient(
        [
            (0, (78, 112, 168)),
            (520, (150, 172, 205)),
            (980, (250, 218, 168)),
            (1250, (246, 206, 150)),
            (1920, (240, 196, 140)),
        ]
    )
    img = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    img = _rays(img, 560, 520, (255, 246, 214))
    img = _soft(
        img,
        [
            (150, 220, 260, 70, 150),
            (520, 140, 320, 80, 150),
            (900, 260, 280, 70, 150),
            (300, 420, 220, 50, 150),
            (820, 470, 240, 50, 150),
        ],
        (96, 100, 124),
        35,
    )
    d = ImageDraw.Draw(img)
    d.polygon(
        [
            (-20, 1150),
            (120, 1010),
            (260, 1090),
            (420, 960),
            (600, 1080),
            (760, 990),
            (930, 1070),
            (1100, 980),
            (1100, H),
            (-20, H),
        ],
        fill=(158, 162, 186),
    )
    d.polygon(
        [
            (-20, 1180),
            (180, 1080),
            (330, 1150),
            (520, 1060),
            (700, 1160),
            (880, 1090),
            (1100, 1150),
            (1100, H),
            (-20, H),
        ],
        fill=(112, 124, 132),
    )
    d.polygon([(-20, 1220), (1100, 1210), (1100, H), (-20, H)], fill=(96, 112, 104))
    return img


def _bg_city():
    a = _gradient([(0, (96, 140, 200)), (700, (176, 200, 232)), (1100, (246, 214, 182)), (1920, (240, 200, 160))])
    img = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    img = _soft(
        img, [(200, 260, 240, 55, 140), (760, 180, 300, 60, 140), (520, 470, 200, 40, 110)], (255, 255, 255), 30
    )
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(11)
    _skyline(d, rng, 640, 320, (170, 180, 206), wmin=60, wmax=130)
    _skyline(d, rng, 820, 260, (104, 116, 150), windows=((255, 222, 140), (86, 96, 128)))
    return img


def _bg_office():
    a = _gradient([(0, (232, 222, 200)), (1250, (242, 232, 212)), (1920, (230, 218, 196))])
    img = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    img = _soft(img, [(790, 760, 420, 380, 90)], (255, 250, 236), 80)
    d = ImageDraw.Draw(img)
    # Window with a city view.
    x0, y0, x1, y1 = 600, 500, 990, 1000
    glass = _gradient([(0, (140, 190, 236)), (y1, (214, 230, 244))])
    win = Image.fromarray(glass[y0:y1, x0:x1].clip(0, 255).astype(np.uint8))
    wd = ImageDraw.Draw(win)
    rng = np.random.default_rng(5)
    x = 0
    while x < x1 - x0:
        w = int(rng.integers(40, 90))
        top = int(rng.integers(230, 400))
        wd.rectangle((x, top, x + w, y1 - y0), fill=(150, 170, 200))
        x += w + 6
    img.paste(win, (x0, y0))
    d.rectangle((x0 - 14, y0 - 14, x1 + 14, y1 + 14), outline=(120, 92, 70), width=16)
    d.line(((x0 + x1) // 2, y0, (x0 + x1) // 2, y1), fill=(120, 92, 70), width=10)
    d.line((x0, (y0 + y1) // 2, x1, (y0 + y1) // 2), fill=(120, 92, 70), width=10)
    d.rectangle((x0 - 30, y1 + 14, x1 + 30, y1 + 34), fill=(244, 238, 226), outline=(150, 120, 96), width=4)
    # Framed picture.
    d.rectangle((110, 540, 330, 740), fill=(250, 244, 230), outline=(92, 72, 56), width=12)
    d.polygon([(140, 712), (200, 620), (250, 690), (280, 650), (302, 712)], fill=(112, 150, 120))
    d.ellipse((250, 570, 290, 610), fill=(246, 190, 80))
    # Shelf with books.
    d.rectangle((80, 900, 420, 916), fill=(140, 104, 76))
    bx = 96
    for w, h, c in (
        (26, 96, (196, 86, 70)),
        (22, 84, (82, 120, 170)),
        (30, 104, (230, 180, 70)),
        (20, 78, (100, 150, 110)),
        (34, 92, (150, 96, 140)),
        (24, 88, (210, 120, 60)),
    ):
        d.rectangle((bx, 900 - h, bx + w, 900), fill=c, outline=(70, 56, 46), width=2)
        bx += w + 4
    d.polygon(
        [(bx + 20, 900), (bx + 50, 812), (bx + 74, 818), (bx + 46, 900)], fill=(120, 150, 196), outline=(70, 56, 46)
    )
    return img


def _bg_bedroom():
    a = _gradient([(0, (186, 206, 228)), (1250, (204, 220, 236)), (1920, (190, 206, 224))])
    img = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for x in range(0, W, 90):
        d.line((x, 0, x, G), fill=(196, 214, 234), width=30)
    # Poster.
    d.rectangle((120, 520, 360, 840), fill=(250, 210, 90), outline=(70, 60, 60), width=6)
    star = [
        (
            240 + (60 if i % 2 == 0 else 26) * math.cos(-math.pi / 2 + i * math.pi / 5),
            670 + (60 if i % 2 == 0 else 26) * math.sin(-math.pi / 2 + i * math.pi / 5),
        )
        for i in range(10)
    ]
    d.polygon(star, fill=(232, 96, 70))
    # Small window.
    d.rectangle((640, 520, 940, 820), fill=(160, 200, 240), outline=(245, 245, 250), width=18)
    d.line((790, 520, 790, 820), fill=(245, 245, 250), width=10)
    d.ellipse((690, 560, 760, 600), fill=(255, 255, 255))
    # Bed on the right.
    d.rounded_rectangle((760, 960, 1120, 1250), radius=30, fill=(150, 108, 88), outline=(90, 64, 50), width=6)
    d.rounded_rectangle((740, 1110, 1120, 1250), radius=16, fill=(246, 246, 250), outline=(90, 64, 50), width=5)
    d.rounded_rectangle((780, 1076, 900, 1130), radius=20, fill=(250, 250, 252), outline=(90, 64, 50), width=4)
    d.polygon([(880, 1140), (1120, 1130), (1120, 1250), (850, 1250)], fill=(110, 140, 200))
    return img


def _bg_beach():
    a = _gradient([(0, (60, 150, 222)), (700, (140, 200, 238)), (1020, (210, 236, 248)), (1920, (210, 236, 248))])
    img = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    img = _soft(img, [(820, 420, 200, 200, 120)], (255, 244, 200), 60)
    img = _soft(img, [(220, 300, 220, 50, 170), (640, 200, 260, 55, 170)], (255, 255, 255), 25)
    d = ImageDraw.Draw(img)
    d.ellipse((740, 340, 900, 500), fill=(255, 226, 120))
    sea = _gradient([(1020, (40, 136, 196)), (G, (76, 178, 216))])
    img.paste(Image.fromarray(sea[1020:G].clip(0, 255).astype(np.uint8)), (0, 1020))
    d = ImageDraw.Draw(img)
    for k, yy in enumerate(range(1050, G, 45)):
        for x in range(-40 + (k % 2) * 60, W, 140):
            d.arc((x, yy - 10, x + 60, yy + 10), 200, 340, fill=(150, 210, 236), width=4)
    # Palm tree on the left.
    trunk = [(90 + 40 * math.sin(u * 1.4) + u * 70, G - u * 470) for u in [i / 12 for i in range(13)]]
    for p, q in zip(trunk, trunk[1:]):
        d.line((p, q), fill=(140, 96, 56), width=30)
    tx, ty = trunk[-1]
    for ang, ln in ((-160, 200), (-125, 220), (-80, 170), (-40, 220), (-5, 190), (170, 150)):
        a0 = math.radians(ang)
        tip = (tx + math.cos(a0) * ln, ty + math.sin(a0) * ln + 60)
        mid = (tx + math.cos(a0) * ln * 0.5, ty + math.sin(a0) * ln * 0.5 - 20)
        nx, ny = -math.sin(a0) * 26, math.cos(a0) * 26
        d.polygon([(tx, ty), (mid[0] + nx, mid[1] + ny), tip, (mid[0] - nx, mid[1] - ny)], fill=(60, 150, 80))
    return img


def _bg_night():
    a = _gradient([(0, (10, 16, 42)), (800, (30, 40, 90)), (G, (66, 60, 112)), (1920, (40, 40, 80))])
    img = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(21)
    for _ in range(170):
        x, y = rng.integers(0, W), rng.integers(0, 1100)
        r = rng.choice([1, 1, 2, 2, 3])
        b = int(rng.integers(150, 255))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(b, b, min(255, b + 20)))
    img = _soft(img, [(930, 560, 160, 160, 90)], (120, 120, 190), 50)
    d = ImageDraw.Draw(img)
    d.ellipse((860, 490, 1000, 630), fill=(250, 244, 214))
    m = _gradient([(0, (10, 16, 42)), (800, (30, 40, 90))])
    d.ellipse((895, 470, 1035, 610), fill=tuple(int(c) for c in m[540, 0]))
    d.polygon(
        [(-20, 1130), (200, 1040), (420, 1110), (640, 1020), (880, 1100), (1100, 1050), (1100, H), (-20, H)],
        fill=(34, 40, 78),
    )
    d.polygon(
        [(-20, 1190), (260, 1130), (560, 1180), (820, 1120), (1100, 1170), (1100, H), (-20, H)], fill=(24, 30, 60)
    )
    return img


def _bg_studio():
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - 540) / 700.0) ** 2 + ((yy - 900) / 1100.0) ** 2)
    c0, c1 = np.array((252, 240, 220)), np.array((236, 202, 168))
    a = c0 + (c1 - c0) * np.clip(r, 0, 1)[..., None]
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


BACKDROPS = {
    "mountains": _bg_mountains,
    "city": _bg_city,
    "office": _bg_office,
    "bedroom": _bg_bedroom,
    "beach": _bg_beach,
    "night": _bg_night,
    "studio": _bg_studio,
}


@lru_cache(maxsize=16)
def _backdrop(name):
    return BACKDROPS[name]().resize((W * SS, H * SS), Image.BICUBIC)


class Pop(Theme):
    name = "pop"
    decor_name = "mountains"
    bg_color = (120, 160, 205)
    stroke = dict(
        bg=(250, 246, 236),
        ink=(30, 30, 36),
        dim=(70, 76, 92),
        accent=(232, 92, 34),
        red=(205, 45, 40),
        green=(46, 140, 70),
        blue=(58, 128, 220),
    )
    text = dict(
        ink=(255, 255, 255),
        dim=(232, 232, 232),
        accent=(255, 205, 60),
        red=(255, 96, 80),
        green=(130, 230, 140),
        blue=(70, 140, 230),
    )
    text_stroke = (5, (28, 28, 34))
    caption = dict(color=(255, 255, 255), highlight=(255, 205, 60), stroke=(4, (20, 20, 26)), weight=2)
    fig_color = (28, 28, 34)
    head_fill = (255, 255, 255)
    look = dict(
        head_k=1.15, torso_k=0.88, neck_k=0.35, shoulder_w=0.2, hip_w=0.08, gloves=True, shine=True,
        hat=(214, 60, 50), shirt=(244, 190, 46), pants=(64, 98, 168), shoes=(44, 38, 40), blush=(250, 178, 168),
    )  # fmt: skip

    decors = tuple(BACKDROPS)
    _variants: dict = {}

    def variant(self, decor):
        decor = SCROLLING.get(decor, decor) or "mountains"
        if decor not in BACKDROPS:
            raise SystemExit(unknown_decor(decor))
        if decor not in Pop._variants:
            v = Pop()
            v.decor_name = decor
            if decor == "night":  # light lines on a dark sky
                v.stroke = dict(self.stroke, ink=(236, 232, 222), dim=(170, 176, 206), bg=(56, 66, 110))
                v.fig_color = (236, 232, 222)
                v.head_fill = (52, 62, 104)
            Pop._variants[decor] = v
        return Pop._variants[decor]

    def background(self):
        return _backdrop(self.decor_name)

    def ground(self, pen, y, t):
        getattr(self, "_ground_" + self.decor_name)(pen, y)

    @staticmethod
    def _band(pen, y, colour):
        pen.poly_fill([(-400, y), (1480, y), (1480, y + 1000), (-400, y + 1000)], colour)

    def _ground_mountains(self, pen, y):
        self._band(pen, y, (60, 64, 76))
        for i, (x, w) in enumerate(((60, 90), (310, 60), (560, 110), (840, 70), (1010, 80))):
            pen.line([(x, y + 40), (x + 18, y + 110), (x - 6, y + 190)], 4, (40, 42, 52), amp=1.0, seed=70 + i)
            pen.line([(x + w, y + 70), (x + w + 30, y + 150)], 3, (78, 84, 98), amp=1.0, seed=80 + i)
        pen.line([(-400, y + 4), (1480, y + 4)], 14, (98, 142, 74), amp=1.6, seed=2)
        pen.line([(-400, y - 2), (1480, y - 2)], 4, (30, 30, 36), amp=1.2, seed=3)

    def _ground_city(self, pen, y):
        self._band(pen, y, (190, 186, 176))
        pen.poly_fill([(-400, y + 46), (1480, y + 46), (1480, y + 1000), (-400, y + 1000)], (66, 68, 78))
        pen.line([(-400, y + 46), (1480, y + 46)], 8, (120, 118, 112), wob=False)
        for x in range(-380, 1480, 160):
            pen.line([(x, y + 330), (x + 80, y + 330)], 9, (236, 236, 230), wob=False)
        for x in range(-400, 1480, 120):
            pen.line([(x, y), (x, y + 46)], 2, (160, 156, 148), wob=False)
        pen.line([(-400, y - 2), (1480, y - 2)], 4, (30, 30, 36), amp=1.0, seed=3)

    def _ground_office(self, pen, y):
        pen.poly_fill([(-400, y - 30), (1480, y - 30), (1480, y), (-400, y)], (250, 246, 238))
        pen.line([(-400, y - 30), (1480, y - 30)], 3, (150, 124, 100), wob=False)
        self._band(pen, y, (176, 126, 86))
        for k, dy in enumerate((40, 95, 160, 240, 330)):
            pen.line([(-400, y + dy), (1480, y + dy)], 3, (148, 102, 66), wob=False)
            for x in range(-400 + (k % 2) * 110, 1480, 220):
                pen.line(
                    [(x, y + dy - (dy - (40, 95, 160, 240, 330)[k - 1] if k else dy)), (x, y + dy)],
                    3,
                    (148, 102, 66),
                    wob=False,
                )
        pen.line([(-400, y), (1480, y)], 4, (30, 30, 36), amp=1.0, seed=3)

    def _ground_bedroom(self, pen, y):
        self._band(pen, y, (196, 170, 156))
        pen.poly_fill(
            [
                (x, y + 70 + 46 * math.sin(a))
                for x, a in [(540 + 380 * math.cos(a), a) for a in [i * 2 * math.pi / 40 for i in range(40)]]
            ],
            (206, 128, 116),
        )
        pen.line(
            [(540 + 300 * math.cos(a), y + 70 + 34 * math.sin(a)) for a in [i * 2 * math.pi / 40 for i in range(41)]],
            4,
            (236, 200, 180),
            wob=False,
        )
        pen.line([(-400, y), (1480, y)], 4, (30, 30, 36), amp=1.0, seed=3)

    def _ground_beach(self, pen, y):
        self._band(pen, y, (242, 216, 166))
        pen.line([(-400, y + 6), (1480, y + 6)], 12, (224, 192, 140), amp=2.0, seed=5)
        for x, dy in (
            (80, 60),
            (240, 150),
            (400, 90),
            (590, 200),
            (760, 70),
            (930, 160),
            (330, 260),
            (690, 300),
            (1010, 280),
        ):
            pen.dot(x, y + dy, 4, (206, 176, 128))
        pen.line([(-400, y), (1480, y)], 3, (30, 30, 36), amp=1.0, seed=3)

    def _ground_night(self, pen, y):
        self._band(pen, y, (26, 42, 44))
        pen.line([(-400, y + 4), (1480, y + 4)], 10, (44, 76, 66), amp=1.6, seed=2)
        pen.line([(-400, y - 2), (1480, y - 2)], 3, (236, 232, 222), amp=1.0, seed=3)

    def _ground_studio(self, pen, y):
        pen.line([(-400, y + 2), (1480, y + 2)], 4, (150, 120, 96), amp=1.2, seed=3)
        pen.poly_fill(
            [
                (x, y + 10 + 14 * math.sin(a))
                for x, a in [(540 + 420 * math.cos(a), a) for a in [i * 2 * math.pi / 40 for i in range(40)]]
            ],
            (226, 192, 158),
        )


@lru_cache(maxsize=1)
def _cave_background():
    """Cave wall with rock strata, the cave mouth and stalactites (screen space)."""
    a = _gradient([(0, (84, 54, 34)), (500, (128, 88, 56)), (1100, (172, 124, 80)), (1920, (150, 106, 66))])
    n = _noise(6, 3, 2.0)[..., None] * 9 + _noise(40, 7, 18.0)[..., None] * 14
    img = Image.fromarray((a + n).clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for k, y0 in enumerate((330, 610, 860, 1060)):
        d.line(_wavy(y0, 18, 14, k), fill=(118, 80, 50), width=5, joint="curve")
    # Cave mouth on the right.
    d.ellipse((860, 880, 1340, 1700), fill=(62, 38, 24))
    d.ellipse((900, 940, 1320, 1700), fill=(40, 24, 15))
    # Stalactites.
    for x, h, w in (
        (40, 150, 70),
        (170, 90, 50),
        (330, 200, 80),
        (520, 120, 60),
        (700, 170, 70),
        (880, 100, 50),
        (1010, 190, 80),
    ):
        d.polygon([(x - w / 2, -5), (x + w / 2, -5), (x + 6, h)], fill=(70, 44, 28))
    return img.resize((W * SS, H * SS), Image.BICUBIC)


class Cave(Theme):
    name = "cave"
    bg_color = (150, 105, 65)
    stroke = dict(
        bg=(232, 210, 168),
        ink=(34, 24, 16),
        dim=(96, 64, 40),
        accent=(255, 206, 80),
        red=(196, 40, 30),
        green=(70, 130, 50),
        blue=(70, 130, 190),
    )
    text = dict(
        ink=(255, 248, 230),
        dim=(236, 220, 196),
        accent=(255, 206, 80),
        red=(255, 110, 80),
        green=(160, 230, 120),
        blue=(150, 200, 240),
    )
    text_stroke = (5, (40, 26, 16))
    caption = dict(color=(255, 248, 232), highlight=(255, 206, 80), stroke=(4, (36, 22, 12)), weight=2)
    fig_color = (34, 24, 16)
    head_fill = (248, 238, 216)
    look = dict(head_k=1.15, hair=True, tunic=(224, 152, 62), spots=(104, 60, 24), gloves=True, blush=(236, 170, 140))

    def background(self):
        return _cave_background()

    def ground(self, pen, y, t):
        pen.poly_fill([(-400, y), (1480, y), (1480, y + 1000), (-400, y + 1000)], (178, 140, 94))
        for i, (x, dy, r) in enumerate(
            (
                (90, 60, 12),
                (260, 140, 8),
                (430, 80, 14),
                (610, 170, 9),
                (780, 70, 11),
                (940, 150, 13),
                (180, 250, 10),
                (700, 280, 12),
            )
        ):
            pen.line(circle(x, y + dy, r * 1.6, n=14, ry=r), 3, (120, 86, 56), amp=0.5, seed=90 + i)
        pen.line([(-400, y + 2), (1480, y + 2)], 5, (110, 76, 48), amp=1.6, seed=4)

    def decor(self, pen, t, ground):
        """Campfire on the left, flickering."""
        x, y = 70, ground
        pen.line([(x - 45, y - 4), (x + 45, y - 18)], 12, (96, 60, 30), wob=False)
        pen.line([(x - 45, y - 18), (x + 45, y - 4)], 12, (110, 70, 36), wob=False)
        for k, (col, sc) in enumerate((((242, 120, 36), 1.0), ((255, 214, 80), 0.6))):
            hgt = 120 * sc * (1 + 0.12 * math.sin(t * 13 + k) + 0.06 * math.sin(t * 29))
            sway = 10 * sc * math.sin(t * 9 + k * 1.3)
            wd = 42 * sc
            flame = [
                (x - wd, y - 10),
                (x - wd * 0.8, y - hgt * 0.45),
                (x - wd * 0.3, y - hgt * 0.62),
                (x + sway, y - hgt),
                (x + wd * 0.35, y - hgt * 0.55),
                (x + wd * 0.75, y - hgt * 0.5),
                (x + wd, y - 10),
            ]
            pen.poly_fill(flame, col)


# The places of the stroll theme, and the closest decor of the other themes.
SCROLLING = {"street": "city", "station": "city", "forest": "mountains", "seaside": "beach", "hall": "office"}

THEMES = {"chalk": Theme(), "ink": Ink(), "pop": Pop(), "cave": Cave()}  # plus "cinema" and "stroll", see below

# Short codes used by earlier versions of Mimo Studio.
ALIASES = {"a1": "chalk", "b1": "ink", "a2": "pop", "a3": "cave"}

DECOR_ALIASES = {
    "montagne": "mountains",
    "ville": "city",
    "bureau": "office",
    "chambre": "bedroom",
    "plage": "beach",
    "nuit": "night",
    "rue": "street",
    "gare": "station",
    "foret": "forest",
    "bord_de_mer": "seaside",
    "couloir": "hall",
}


def decor_names() -> list[str]:
    """Every decor a scene can ask for: each theme draws the closest one it has."""
    return [*BACKDROPS, *SCROLLING]


def canonical(name):
    return ALIASES.get(name, name)


def unknown_decor(name):
    close = difflib.get_close_matches(name, decor_names(), n=1)
    hint = f" Did you mean {close[0]!r}?" if close else ""
    return f"unknown decor {name!r}.{hint} Decors: {', '.join(decor_names())}"


def get(name):
    """A theme by name (``chalk``, ``ink``, ``pop``, ``cave``) or old code (``a1`` ...)."""
    key = canonical(name)
    if key not in THEMES:
        close = difflib.get_close_matches(key, list(THEMES), n=1)
        hint = f" Did you mean {close[0]!r}?" if close else ""
        raise SystemExit(f"Unknown theme {name!r}.{hint} Themes: {', '.join(THEMES)}")
    return THEMES[key]


from mimo import cinema, stroll  # noqa: E402, F401 - they register the "cinema" and "stroll" themes
