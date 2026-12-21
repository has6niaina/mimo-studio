"""Drawable objects ("props"), built in local coordinates around an anchor point.

Every builder returns a dict:

* ``strokes``: ``[{"pts": [...], "w": width_factor, "c": colour_key}]``, inked in order;
* ``fills``: ``[(pts, colour_key)]``, painted under the strokes;
* ``texts``: ``[(text, x, y, size, colour_key)]``;
* ``path`` (optional): a polyline a figure can walk along.

Colour keys are theme palette names: ``ink``, ``dim``, ``accent``, ``red``, ``green`` and ``bg``.
The anchor is the bottom centre for standing things (box, door, flag, mountain, tree, house,
ground), the bottom-left corner for ``stairs`` and ``chart`` (the axes origin), and the centre for
everything else.
"""

from __future__ import annotations

import math

from mimo import fonts
from mimo.pen import circle as arc_points


def _stroke(pts, w=1.0, c="ink", closed=False) -> dict:
    pts = list(pts)
    if closed:
        pts = pts + [pts[0]]
    return {"pts": pts, "w": w, "c": c}


def _rect(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def _shape(strokes=(), fills=(), texts=(), path=None) -> dict:
    out = {"strokes": list(strokes), "fills": list(fills), "texts": list(texts)}
    if path is not None:
        out["path"] = path
    return out


def box(w=160, h=115, text=None, size=30, **_):
    outline = _rect(-w / 2, -h, w, h)
    lid = _stroke([(-w / 2 + 10, -h + 26), (w / 2 - 10, -h + 26)], 0.6, "dim")
    texts = [(text, 0, -h / 2 + 12, size, "dim")] if text else []
    return _shape([_stroke(outline, closed=True), lid], [(outline, "bg")], texts)


def text(text="", size=70, color="ink", **_):
    return _shape(texts=[(text, 0, 0, size, color)])


def bubble(text="", size=44, color="ink", **_):
    left, top, right, bottom = fonts.font_for(text, size, 2).getbbox(text)
    w, h = right - left + 50, bottom - top + 40
    x0, y0 = -w / 2, -h - 40
    outline = [
        (x0 + 14, y0), (x0 + w - 14, y0), (x0 + w, y0 + 14), (x0 + w, y0 + h - 14), (x0 + w - 14, y0 + h),
        (14, y0 + h), (0, 0), (-8, y0 + h),  # tail pointing at the anchor
        (x0 + 14, y0 + h), (x0, y0 + h - 14), (x0, y0 + 14),
    ]  # fmt: skip
    return _shape([_stroke(outline, closed=True)], [(outline, "bg")], [(text, 0, y0 + h / 2, size, color)])


def arrow(length=220, curve=0, color="ink", **_):
    half = length / 2
    pts = []
    for i in range(25):
        u = i / 24
        pts.append((-half + 2 * half * u, -curve * 4 * u * (1 - u)))
    (ax, ay), (bx, by) = pts[-2], pts[-1]
    ang = math.atan2(by - ay, bx - ax)
    head = [
        (bx - 34 * math.cos(ang - 0.5), by - 34 * math.sin(ang - 0.5)),
        (bx, by),
        (bx - 34 * math.cos(ang + 0.5), by - 34 * math.sin(ang + 0.5)),
    ]
    return _shape([_stroke(pts, 1.1, color), _stroke(head, 1.1, color)])


def circle(r=80, color="ink", **_):
    return _shape([_stroke(arc_points(0, 0, r, n=40), 1.0, color)])


def coin(r=46, symbol="€", **_):
    rim = arc_points(0, 0, r, n=36)
    inner = arc_points(0, 0, r * 0.76, n=30)
    return _shape(
        [_stroke(rim, 1.0, "accent"), _stroke(inner, 0.6, "accent")],
        [(rim, "bg")],
        [(symbol, 0, 0, int(r * 1.0), "accent")],
    )


def heart(size=90, color="red", **_):
    k = size / 34
    pts = []
    for i in range(49):
        a = i * 2 * math.pi / 48
        y = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
        pts.append((16 * math.sin(a) ** 3 * k, -y * k))
    return _shape([_stroke(pts, 1.1, color)])


def bulb(size=1.0, lit=True, **_):
    k = size
    glass = arc_points(0, -30 * k, 55 * k, start=125, sweep=290, n=36)
    strokes = [
        _stroke(glass),
        _stroke([glass[-1], (22 * k, 40 * k)]),
        _stroke([glass[0], (-22 * k, 40 * k)]),
        _stroke([(-24 * k, 40 * k), (24 * k, 40 * k)]),
        _stroke([(-20 * k, 54 * k), (20 * k, 54 * k)]),
        _stroke([(-6 * k, 40 * k), (-10 * k, -20 * k), (0, -34 * k), (10 * k, -20 * k), (6 * k, 40 * k)], 0.6, "dim"),
    ]
    if lit:
        for deg in (-150, -115, -90, -65, -30):
            a = math.radians(deg)
            ray = [
                (math.cos(a) * 75 * k, -30 * k + math.sin(a) * 75 * k),
                (math.cos(a) * 100 * k, -30 * k + math.sin(a) * 100 * k),
            ]
            strokes.append(_stroke(ray, 0.9, "accent"))
    return _shape(strokes)


def cloud(w=260, color="ink", **_):
    rx, ry = w / 2, w / 3.2
    pts = []
    for i in range(61):
        a = i * 2 * math.pi / 60
        bump = 1 + 0.13 * abs(math.sin(2.5 * a))
        pts.append((math.cos(a) * rx * bump, math.sin(a) * ry * bump))
    return _shape([_stroke(pts, 1.0, color)], [(pts, "bg")])


def clock(r=80, speed=1.0, t=0.0, **_):
    """A clock whose hands turn; ``t`` is the time since the scene started."""
    face = arc_points(0, 0, r, n=44)
    strokes = [_stroke(face)]
    for i in range(12):
        a = i * math.pi / 6
        tick = [(math.cos(a) * r * 0.8, math.sin(a) * r * 0.8), (math.cos(a) * r * 0.9, math.sin(a) * r * 0.9)]
        strokes.append(_stroke(tick, 0.5, "dim"))
    minute = -math.pi / 2 + t * speed * 2.0
    hour = -math.pi / 2 + 1.0 + t * speed * 0.17
    strokes.append(_stroke([(0, 0), (math.cos(minute) * r * 0.72, math.sin(minute) * r * 0.72)], 0.8, "accent"))
    strokes.append(_stroke([(0, 0), (math.cos(hour) * r * 0.48, math.sin(hour) * r * 0.48)], 1.0))
    return _shape(strokes, [(face, "bg")])


def phone(w=110, h=200, **_):
    body = _rect(-w / 2, -h / 2, w, h)
    screen = _rect(-w / 2 + 12, -h / 2 + 22, w - 24, h - 56)
    button = arc_points(0, h / 2 - 17, 7, n=12)
    return _shape([_stroke(body, closed=True), _stroke(screen, 0.6, "dim", True), _stroke(button, 0.6)], [(body, "bg")])


def door(w=150, h=260, **_):
    frame = _rect(-w / 2, -h, w, h)
    knob = arc_points(w / 2 - 26, -h / 2, 8, n=12)
    return _shape([_stroke(frame, closed=True), _stroke(knob, 0.8)], [(frame, "bg")])


def flag(h=220, w=110, color="red", t=0.0, **_):
    """A flag waving in the wind; ``t`` is the time since the scene started."""
    cloth = [(0, -h)]
    for i in range(1, 9):
        u = i / 8
        cloth.append((w * u, -h + 8 * math.sin(u * 5 - t * 6)))
    for i in range(8, -1, -1):
        u = i / 8
        cloth.append((w * u, -h + 66 + 8 * math.sin(u * 5 - t * 6 + 0.4)))
    return _shape([_stroke([(0, 0), (0, -h)]), _stroke(cloth, 1.0, color)])


def mountain(w=600, h=420, **_):
    outline = [(-w / 2, 0), (-w * 0.12, -h), (w * 0.08, -h * 0.62), (w * 0.24, -h * 0.82), (w / 2, 0)]
    snow = [
        (-w * 0.21, -h * 0.79), (-w * 0.16, -h * 0.72), (-w * 0.12, -h * 0.80), (-w * 0.08, -h * 0.71),
        (-w * 0.03, -h * 0.79),
    ]  # fmt: skip
    return _shape([_stroke(outline), _stroke(snow, 0.7, "dim")], [(outline, "bg")], path=outline[:3])


def stairs(steps=3, width=150, height=90, **_):
    pts = [(0, 0)]
    for i in range(steps):
        pts += [(i * width, -(i + 1) * height), ((i + 1) * width, -(i + 1) * height)]
    pts += [(steps * width, 0)]
    return _shape([_stroke(pts, closed=True)], [(pts, "bg")])


def chart(w=620, h=520, shape="exp", k=37.8, color="accent", **_):
    """Axes plus a curve: ``shape`` is ``exp`` (growth), ``decay`` or ``line``."""
    axes = [
        _stroke([(0, 0), (0, -h - 30)], 0.8, "dim"),
        _stroke([(-12, -h - 8), (0, -h - 30), (12, -h - 8)], 0.8, "dim"),
        _stroke([(0, 0), (w + 30, 0)], 0.8, "dim"),
        _stroke([(w + 8, -12), (w + 30, 0), (w + 8, 12)], 0.8, "dim"),
    ]
    curve = []
    for i in range(61):
        u = i / 60
        if shape == "exp":
            f = (k**u - 1) / (k - 1)
        elif shape == "decay":
            f = (k**u - k) / (1 - k)
        else:
            f = u
        curve.append((u * w, -h * (0.04 + 0.92 * f)))
    return _shape(axes + [_stroke(curve, 1.4, color)], path=curve)


def check(size=80, color="green", **_):
    k = size / 80
    return _shape([_stroke([(-36 * k, 0), (-10 * k, 28 * k), (40 * k, -34 * k)], 1.6, color)])


def cross(size=80, color="red", **_):
    k = size / 2
    return _shape([_stroke([(-k, -k), (k, k)], 1.6, color), _stroke([(k, -k), (-k, k)], 1.6, color)])


def star(r=60, color="accent", **_):
    pts = []
    for i in range(10):
        radius = r if i % 2 == 0 else r * 0.45
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((radius * math.cos(a), radius * math.sin(a)))
    return _shape([_stroke(pts, 1.0, color, True)])


def sun(r=60, **_):
    strokes = [_stroke(arc_points(0, 0, r, n=36), 1.0, "accent")]
    for i in range(10):
        a = i * math.pi / 5
        ray = [(math.cos(a) * r * 1.3, math.sin(a) * r * 1.3), (math.cos(a) * r * 1.65, math.sin(a) * r * 1.65)]
        strokes.append(_stroke(ray, 0.9, "accent"))
    return _shape(strokes)


def tree(h=300, **_):
    crown = [(x, y - h * 0.72) for x, y in cloud(w=h * 0.75)["strokes"][0]["pts"]]
    trunk = [_stroke([(-14, 0), (-10, -h * 0.5)]), _stroke([(14, 0), (10, -h * 0.5)])]
    return _shape(trunk + [_stroke(crown)], [(crown, "bg")])


def house(w=260, **_):
    h = w * 0.75
    body = _rect(-w / 2, -h, w, h)
    roof = [(-w / 2 - 20, -h), (0, -h - w * 0.45), (w / 2 + 20, -h)]
    entry = [(-w * 0.1, 0), (-w * 0.1, -h * 0.5), (w * 0.12, -h * 0.5), (w * 0.12, 0)]
    window = _rect(w * 0.22, -h * 0.72, w * 0.16, w * 0.16)
    strokes = [
        _stroke(body, closed=True),
        _stroke(roof, closed=True),
        _stroke(entry, 0.8),
        _stroke(window, 0.7, closed=True),
    ]
    return _shape(strokes, [(body, "bg"), (roof, "bg")])


def banknote(w=190, symbol="€", **_):
    h = w * 0.5
    paper = _rect(-w / 2, -h / 2, w, h)
    seal = arc_points(0, 0, h * 0.32, n=24)
    return _shape(
        [_stroke(paper, 1.0, "green", True), _stroke(seal, 0.7, "green")],
        [(paper, "bg")],
        [(symbol, 0, 0, int(h * 0.42), "green")],
    )


def battery(level=0.3, w=170, **_):
    h = w * 0.5
    case = _rect(-w / 2, -h / 2, w, h)
    strokes = [_stroke(case, closed=True), _stroke(_rect(w / 2, -h / 6, 14, h / 3), 0.8, closed=True)]
    bars = max(0, min(5, round(level * 5)))
    colour = "red" if level < 0.35 else ("accent" if level < 0.7 else "green")
    fills = [(case, "bg")]
    for i in range(bars):
        fills.append((_rect(-w / 2 + 12 + i * (w - 24) / 5, -h / 2 + 12, (w - 24) / 5 - 8, h - 24), colour))
    return _shape(strokes, fills)


def target(r=90, **_):
    rings = [
        _stroke(arc_points(0, 0, r, n=40)),
        _stroke(arc_points(0, 0, r * 0.62, n=32), 1.0, "red"),
        _stroke(arc_points(0, 0, r * 0.25, n=20), 1.2, "red"),
    ]
    return _shape(rings)


def ground(w=1000, **_):
    return _shape([_stroke([(-w / 2, 0), (w / 2, 0)], 0.7, "dim")])


def line(points=(), color="ink", closed=False, thickness=1.0, **_):
    """A free polyline (also usable as a walking path)."""
    pts = [tuple(p) for p in points]
    return _shape([_stroke(pts, thickness, color, closed)], path=pts)


BUILDERS = {
    "box": box,
    "text": text,
    "bubble": bubble,
    "arrow": arrow,
    "circle": circle,
    "coin": coin,
    "heart": heart,
    "bulb": bulb,
    "cloud": cloud,
    "clock": clock,
    "phone": phone,
    "door": door,
    "flag": flag,
    "mountain": mountain,
    "stairs": stairs,
    "chart": chart,
    "check": check,
    "cross": cross,
    "star": star,
    "sun": sun,
    "tree": tree,
    "house": house,
    "banknote": banknote,
    "battery": battery,
    "target": target,
    "ground": ground,
    "line": line,
}

# Builders that move by themselves and receive the scene time ``t``.
ANIMATED = {"clock", "flag"}

# Builders that show a currency symbol; the scene language picks the default symbol.
CURRENCY = {"coin", "banknote"}
