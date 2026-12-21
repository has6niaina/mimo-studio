"""Hand-drawn line rendering: wobbly ink, line "boil", progressive reveal and the camera.

Everything is drawn on a supersampled canvas (``SS`` times the output size) and scaled down at
the end, which gives smooth anti-aliased lines. Coordinates passed to :class:`Pen` are always in
output pixels (1080 x 1920 for a vertical video).
"""

from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageEnhance

from mimo.easing import lerp_pt

SS = 2  # supersampling factor
W, H = 1080, 1920


def resample(pts, step: float = 6.0):
    """Insert points so that consecutive points are at most ``step`` pixels apart."""
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, b) / step))
        out.extend(lerp_pt(a, b, i / n) for i in range(1, n + 1))
    return out


def wobble(pts, amp: float = 1.6, seed: float = 0.0, step: float = 6.0):
    """Offset a polyline along its normal with smooth pseudo-noise, like a hand-inked line."""
    pts = resample(pts, step)
    if len(pts) < 2:
        return pts
    out = []
    travelled = 0.0
    n = len(pts)
    for i, p in enumerate(pts):
        if i:
            travelled += math.dist(pts[i - 1], p)
        a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        envelope = min(1.0, i / 3.0, (n - 1 - i) / 3.0)  # keep both ends pinned
        noise = 0.6 * math.sin(travelled * 0.045 + seed * 1.3) + 0.4 * math.sin(travelled * 0.11 + seed * 2.7)
        off = amp * envelope * noise
        out.append((p[0] + nx * off, p[1] + ny * off))
    return out


def partial(pts, u: float):
    """The prefix of a polyline that covers fraction ``u`` of its length (for "drawing" reveals)."""
    if u >= 1:
        return pts
    if u <= 0 or len(pts) < 2:
        return pts[:1]
    lengths = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    remain = sum(lengths) * u
    out = [pts[0]]
    for (a, b), length in zip(zip(pts, pts[1:]), lengths):
        if remain <= length:
            out.append(lerp_pt(a, b, remain / length if length else 1))
            return out
        out.append(b)
        remain -= length
    return out


def circle(cx, cy, r, start=-100, sweep=375, n=40, ry=None):
    """Points on a circle or ellipse arc. The default sweep overlaps slightly, like a pen stroke."""
    ry = r if ry is None else ry
    return [
        (
            cx + math.cos(math.radians(start + sweep * i / n)) * r,
            cy + math.sin(math.radians(start + sweep * i / n)) * ry,
        )
        for i in range(n + 1)
    ]


def rotate(pts, cx, cy, angle):
    c, s = math.cos(angle), math.sin(angle)
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in pts]


_IMAGE_CACHE: dict = {}


def _sized(im, w: int, h: int, flip: bool, shade: float):
    """``im`` resized (and mirrored, darkened), cached: the same parts are drawn on every frame."""
    key = (id(im), w, h, flip, round(shade, 2))
    if key not in _IMAGE_CACHE:
        if len(_IMAGE_CACHE) > 400:
            _IMAGE_CACHE.clear()
        part = im.resize((w, h), Image.LANCZOS)
        if flip:
            part = part.transpose(Image.FLIP_LEFT_RIGHT)
        if shade != 1.0:
            alpha = part.getchannel("A")
            part = ImageEnhance.Brightness(part.convert("RGB")).enhance(shade).convert("RGBA")
            part.putalpha(alpha)
        _IMAGE_CACHE[key] = part
    return _IMAGE_CACHE[key]


class Pen:
    """Draws lines, fills and dots on a supersampled RGB canvas, through an optional camera."""

    def __init__(self, img, boil_seed: float = 0.0, cam=None):
        self.img = img
        self.draw = ImageDraw.Draw(img)
        self.boil = boil_seed
        self.hard = False  # paste pictures without half-transparent edges, on a canvas that will be cut out
        self.set_cam(cam)

    def set_cam(self, cam):
        """``cam`` = (centre_x, centre_y, zoom) in world pixels; ``None`` means no camera."""
        self.cam = cam
        self.k = cam[2] if cam else 1.0

    def xf(self, x, y):
        """World coordinates -> screen coordinates (output pixels)."""
        if not self.cam:
            return x, y
        cx, cy, zoom = self.cam
        return (x - cx) * zoom + W / 2, (y - cy) * zoom + H / 2

    def line(self, pts, width=6, color=(20, 20, 20), amp=1.6, seed=0, reveal=1.0, wob=True):
        """An inked polyline with round caps; ``reveal`` < 1 draws only its first part."""
        if reveal <= 0 or len(pts) < 2:
            return
        if self.cam:
            pts = [self.xf(*q) for q in pts]
            width, amp = width * self.k, amp * self.k
        path = wobble(pts, amp, seed + self.boil) if wob else resample(pts)
        path = partial(path, reveal)
        if len(path) < 2:
            return
        px = [(x * SS, y * SS) for x, y in path]
        w = max(1, round(width * SS))
        self.draw.line(px, fill=color, width=w, joint="curve")
        r = w / 2
        for x, y in (px[0], px[-1]):
            self.draw.ellipse((x - r, y - r, x + r, y + r), fill=color)

    def poly_fill(self, pts, color):
        pts = [self.xf(*q) for q in pts]
        self.draw.polygon([(x * SS, y * SS) for x, y in pts], fill=color)

    def dot(self, x, y, r, color):
        x, y = self.xf(x, y)
        r *= self.k
        self.draw.ellipse(((x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS), fill=color)

    def taper(self, pts, w0, w1, color, amp=1.0, seed=0, wob=True):
        """A brush stroke whose width goes from ``w0`` at the first point to ``w1`` at the last."""
        if len(pts) < 2:
            return
        if self.cam:
            pts = [self.xf(*q) for q in pts]
            w0, w1, amp = w0 * self.k, w1 * self.k, amp * self.k
        path = wobble(pts, amp, seed + self.boil) if wob else resample(pts)
        steps = [math.dist(a, b) for a, b in zip(path, path[1:])]
        total = sum(steps) or 1.0
        widths, run = [w0], 0.0
        for step in steps:
            run += step
            widths.append(w0 + (w1 - w0) * run / total)
        px = [(x * SS, y * SS) for x, y in path]
        for (a, b), wa, wb in zip(zip(px, px[1:]), widths, widths[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / length, dx / length
            ra, rb = wa * SS / 2, wb * SS / 2
            quad = [(a[0] + nx * ra, a[1] + ny * ra), (b[0] + nx * rb, b[1] + ny * rb)]
            quad += [(b[0] - nx * rb, b[1] - ny * rb), (a[0] - nx * ra, a[1] - ny * ra)]
            self.draw.polygon(quad, fill=color)
        for (x, y), w in list(zip(px, widths))[::3] + [(px[-1], widths[-1])]:
            r = w * SS / 2
            self.draw.ellipse((x - r, y - r, x + r, y + r), fill=color)

    def shape(self, pts, fill, outline=None, width=3.0, amp=0.6, seed=0):
        """A filled closed shape with an optional hand-drawn outline."""
        if fill is not None:
            self.poly_fill(pts, fill)
        if outline is not None:
            self.line(list(pts) + [pts[0], pts[1]], width, outline, amp=amp, seed=seed)

    def image(self, im, centre, size, angle: float = 0.0, flip: bool = False, shade: float = 1.0):
        """Paste an RGBA image centred on a world point.

        ``size`` is (width, height) in world pixels, ``angle`` a counter-clockwise rotation in degrees,
        ``flip`` mirrors it left to right and ``shade`` < 1 darkens it (for limbs on the far side).
        """
        w, h = (max(1, round(v * self.k * SS)) for v in size)
        if w * h > 4000 * 4000:
            return
        part = _sized(im, w, h, flip, shade)
        if abs(angle) > 0.05:
            part = part.rotate(angle, resample=Image.BICUBIC, expand=True)
        if self.hard:
            part = part.copy()
            part.putalpha(part.getchannel("A").point(lambda v: 255 * (v > 127)))
        x, y = self.xf(*centre)
        self.img.paste(part, (round(x * SS - part.width / 2), round(y * SS - part.height / 2)), part)

    def bone(self, im, a, b, scale: float = 1.0, overlap: float = 0.2, flip: bool = False, shade: float = 1.0):
        """Stretch an image along the segment ``a`` -> ``b``: its top goes to ``a``, its bottom to ``b``.

        The image keeps its proportions; ``overlap`` lengthens it so that neighbouring parts join.
        """
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < 1:
            return
        h = length * (1 + overlap) * scale
        w = h * im.width / im.height
        centre = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        self.image(im, centre, (w, h), math.degrees(math.atan2(dx, dy)), flip, shade)
