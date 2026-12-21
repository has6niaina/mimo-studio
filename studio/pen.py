"""Hand-drawn line rendering: wobbly ink, line 'boil', progressive reveal, text layers."""
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SS = 2  # supersampling factor while drawing

# Font: a free font placed in polices/ wins; otherwise macOS Chalkboard SE (system font, never copied
# into this repo); otherwise Comic Neue (SIL OFL), which install.sh downloads into polices/.
# Weights: 0 = light, 1 = regular, 2 = bold.

_POLICES = Path(__file__).resolve().parents[1] / "polices"
_CHALK = Path("/System/Library/Fonts/Supplemental/ChalkboardSE.ttc")
_WEIGHTS = ("Light", "Regular", "Bold")


def _font_source(index):
    """(file, ttc index) for weight `index`: polices/MaPolice-*.ttf, then Chalkboard SE, then Comic Neue."""
    mine = _POLICES / f"MaPolice-{_WEIGHTS[index]}.ttf"
    if mine.exists():
        return str(mine), 0
    if _CHALK.exists():
        return str(_CHALK), index
    neue = _POLICES / f"ComicNeue-{_WEIGHTS[index]}.ttf"
    if neue.exists():
        return str(neue), 0
    raise SystemExit("Aucune police trouvée : lance ./install.sh (télécharge Comic Neue, licence libre OFL).")


def ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def ease_out(u):
    u = max(0.0, min(1.0, u))
    return 1 - (1 - u) ** 3


def ease_in(u):
    u = max(0.0, min(1.0, u))
    return u ** 3


def lerp(a, b, u):
    return a + (b - a) * u


def lerp_pt(p, q, u):
    return (lerp(p[0], q[0], u), lerp(p[1], q[1], u))


def seg(t, t0, t1):
    """Progress 0..1 of t inside [t0, t1]."""
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return max(0.0, min(1.0, (t - t0) / (t1 - t0)))


def resample(pts, step=6.0):
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        n = max(1, int(d / step))
        for i in range(1, n + 1):
            out.append(lerp_pt(a, b, i / n))
    return out


def wobble(pts, amp=1.6, seed=0.0, step=6.0):
    """Offset a polyline along its normal with smooth pseudo-noise (ink hand feel)."""
    pts = resample(pts, step)
    if len(pts) < 2:
        return pts
    out = []
    s = 0.0
    n = len(pts)
    for i, p in enumerate(pts):
        if i:
            s += math.dist(pts[i - 1], p)
        a = pts[max(0, i - 1)]
        b = pts[min(n - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        env = min(1.0, i / 3.0, (n - 1 - i) / 3.0)  # pin the ends
        off = amp * env * (0.6 * math.sin(s * 0.045 + seed * 1.3) + 0.4 * math.sin(s * 0.11 + seed * 2.7))
        out.append((p[0] + nx * off, p[1] + ny * off))
    return out


def partial(pts, u):
    """Prefix of a polyline covering fraction u of its arc length."""
    if u >= 1:
        return pts
    if u <= 0 or len(pts) < 2:
        return pts[:1]
    lens = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    remain = sum(lens) * u
    out = [pts[0]]
    for (a, b), L in zip(zip(pts, pts[1:]), lens):
        if remain <= L:
            out.append(lerp_pt(a, b, remain / L if L else 1))
            return out
        out.append(b)
        remain -= L
    return out


def circle(cx, cy, r, start=-100, sweep=375, n=40, ry=None):
    ry = r if ry is None else ry
    return [(cx + math.cos(math.radians(start + sweep * i / n)) * r,
             cy + math.sin(math.radians(start + sweep * i / n)) * ry) for i in range(n + 1)]


def rect(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y - 2)]


def rotate(pts, cx, cy, ang):
    c, s = math.cos(ang), math.sin(ang)
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in pts]


class Pen:
    """Draws on a supersampled RGB canvas in output pixel coordinates."""

    def __init__(self, img, boil_seed=0.0, cam=None):
        self.img = img
        self.d = ImageDraw.Draw(img)
        self.boil = boil_seed
        self.set_cam(cam)

    def set_cam(self, cam):
        """cam = (center_x, center_y, zoom) in world px; None = identity."""
        self.cam = cam
        self.k = cam[2] if cam else 1.0

    def xf(self, x, y):
        if not self.cam:
            return x, y
        cx, cy, z = self.cam
        return (x - cx) * z + 540, (y - cy) * z + 960

    def line(self, pts, width=6, color=(20, 20, 20), amp=1.6, seed=0, reveal=1.0, wob=True):
        if reveal <= 0 or len(pts) < 2:
            return
        if self.cam:
            pts = [self.xf(*q) for q in pts]
            width, amp = width * self.k, amp * self.k
        p = wobble(pts, amp, seed + self.boil) if wob else resample(pts)
        p = partial(p, reveal)
        if len(p) < 2:
            return
        px = [(x * SS, y * SS) for x, y in p]
        w = max(1, round(width * SS))
        self.d.line(px, fill=color, width=w, joint="curve")
        r = w / 2
        for x, y in (px[0], px[-1]):
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=color)

    def poly_fill(self, pts, color):
        pts = [self.xf(*q) for q in pts]
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=color)

    def dot(self, x, y, r, color):
        x, y = self.xf(x, y)
        r *= self.k
        self.d.ellipse(((x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS), fill=color)


@lru_cache(maxsize=64)
def font(size, index=0):
    path, i = _font_source(index)
    return ImageFont.truetype(path, size, index=i)


@lru_cache(maxsize=256)
def text_layer(text, size, color, index=1, stroke=None):
    """RGBA image of `text` (rendered at SS scale); stroke = (width_px, colour) outline."""
    f = font(size * SS, index)
    sw = stroke[0] * SS if stroke else 0
    l, t, r, b = f.getbbox(text, stroke_width=sw)
    im = Image.new("RGBA", (r - l + 8 * SS, b - t + 8 * SS), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 * SS - l, 4 * SS - t), text, font=f, fill=color,
                            stroke_width=sw, stroke_fill=stroke[1] if stroke else None)
    return im


def paste_text(img, text, x, y, size, color, reveal=1.0, anchor="lt", index=1, scale=1.0, angle=0.0, stroke=None):
    """Paste text with a left-to-right 'writing' wipe (reveal 0..1). Coordinates in output px."""
    if reveal <= 0:
        return None
    layer = text_layer(text, size, color, index, stroke)
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))), Image.LANCZOS)
    if reveal < 1:
        layer = layer.crop((0, 0, max(1, int(layer.width * reveal)), layer.height))
        reveal = 1.0
    if angle:
        layer = layer.rotate(angle, expand=True, resample=Image.BICUBIC)
    w, h = layer.size
    X, Y = x * SS, y * SS
    if anchor[0] == "m":
        X -= w // 2
    elif anchor[0] == "r":
        X -= w
    if anchor[1] == "m":
        Y -= h // 2
    elif anchor[1] == "b":
        Y -= h
    if reveal < 1:
        cut = max(1, int(w * reveal))
        layer = layer.crop((0, 0, cut, h))
    img.paste(layer, (int(X), int(Y)), layer)
    return (X / SS, Y / SS, w / SS, h / SS)
