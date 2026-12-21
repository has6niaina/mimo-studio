"""Drawing of the stick figure: brush-stroke limbs, hands, feet, clothes and an expressive face.

The skeleton comes from :mod:`mimo.rig`; this module only paints it. A theme's ``look`` dict
chooses the costume:

=============  ==============================================================
``head_k``     head size (1.0 = classic stick figure)
``shoulder_w`` half distance between the shoulders, in figure units
``hip_w``      half distance between the hips
``hat``        beanie colour
``hair``       spiky hair (True)
``curl``       little curl on top of the head (default when no hat or hair)
``shirt``      T-shirt colour
``pants``      shorts colour
``tunic``      leopard tunic colour, with ``spots``
``shoes``      shoe colour (bare feet otherwise)
``brows``      draw eyebrows (default True)
``gloves``     round outlined hands (small dots otherwise)
``torso_k``    torso length (1.0 = classic)
``neck_k``     neck length (1.0 = classic)
``shine``      white highlight in the eyes
``blush``      cheek colour
``mouth_fill`` inside of an open mouth
=============  ==============================================================

Face features live in a "head frame" (``a`` forward, ``b`` up, in head radii), so they follow
the head when the figure leans, falls or lies down.
"""

from __future__ import annotations

import math

from mimo.pen import circle
from mimo.rig import HEAD_R, place

MOUTH = (74, 30, 34)
TONGUE = (236, 112, 110)
TEAR = (96, 170, 240)
WHITE = (255, 255, 255)


def _unit(dx: float, dy: float) -> tuple[float, float]:
    length = math.hypot(dx, dy) or 1.0
    return dx / length, dy / length


def _darker(color, k: float = 0.78):
    return tuple(int(c * k) for c in color)


def _rounded(pts, rounds: int = 2):
    """Chaikin corner cutting on a closed polygon: rounds its corners."""
    for _ in range(rounds):
        out = []
        for a, b in zip(pts, pts[1:] + pts[:1]):
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        pts = out
    return pts


def _quad(p0, p1, p2, n: int = 10):
    """Points on a quadratic curve from ``p0`` to ``p2`` pulled toward ``p1``."""
    return [
        (
            (1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * p1[0] + u * u * p2[0],
            (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * p1[1] + u * u * p2[1],
        )
        for u in (i / n for i in range(n + 1))
    ]


class HeadFrame:
    """Maps head coordinates (``a`` forward, ``b`` up, in head radii) to world points."""

    def __init__(self, centre, up, facing: int, r: float):
        self.cx, self.cy = centre
        self.up = up
        self.fwd = (-up[1] * facing, up[0] * facing)
        self.r = r

    def at(self, a: float, b: float):
        r, f, u = self.r, self.fwd, self.up
        return (self.cx + (f[0] * a + u[0] * b) * r, self.cy + (f[1] * a + u[1] * b) * r)

    def ellipse(self, a: float, b: float, ra: float, rb: float, n: int = 18, start: float = 0.0, sweep: float = 360.0):
        return [
            self.at(
                a + ra * math.cos(math.radians(start + sweep * i / n)),
                b + rb * math.sin(math.radians(start + sweep * i / n)),
            )
            for i in range(n + 1)
        ]


def draw(pen, p, s, x, ground, facing=1, width=6, color=(20, 20, 20), seed=0, fill_head=None, look=None):
    """Draw the figure for pose ``p`` (size ``s``, feet on ``ground``) and return its world joints."""
    look = look or {}
    joints = place(p, s, x, ground, facing, look)
    skin = fill_head if fill_head is not None else WHITE
    hip, neck = joints["hip"], joints["neck"]
    up = _unit(neck[0] - hip[0], neck[1] - hip[1])
    across = (-up[1], up[0])  # points to the screen right when the figure stands upright
    # Directions along and across the soles: horizontal, unless the whole body is tilted.
    tilt = p.get("tilt", 0.0)
    sole = ((facing * math.cos(tilt), math.sin(tilt)), (facing * math.sin(tilt), -math.cos(tilt)))

    for side in ("2", "1"):
        _draw_leg(pen, joints, side, look, s, width, color, seed, sole)
    _draw_arm(pen, joints, "2", look, s, width, color, skin, seed)
    _draw_torso(pen, joints, look, s, width, color, seed, up, across)
    _draw_arm(pen, joints, "1", look, s, width, color, skin, seed)

    head = joints["head"]
    head_up = _unit(head[0] - neck[0], head[1] - neck[1])
    frame = HeadFrame(head, head_up, facing, HEAD_R * s * look.get("head_k", 1.0))
    _draw_head(pen, p, look, frame, width, color, skin, seed)
    return joints


# ----------------------------------------------------------------------------- body


def _draw_leg(pen, joints, side, look, s, width, color, seed, sole):
    hip, knee, foot = joints["hip" + side], joints["knee" + side], joints["foot" + side]
    pen.taper([hip, knee, foot], width * 1.12, width * 0.92, color, amp=1.0, seed=seed + 6)
    if look.get("pants"):
        end = (hip[0] + (knee[0] - hip[0]) * 0.8, hip[1] + (knee[1] - hip[1]) * 0.8)
        top = (hip[0] + (hip[0] - knee[0]) * 0.15, hip[1] + (hip[1] - knee[1]) * 0.15)
        w = s * 0.15
        pen.line([top, end], w + width * 1.3, color, amp=0.5, seed=seed + 11)
        pen.line([top, end], w, look["pants"], amp=0.5, seed=seed + 11)
    fwd = sole[0]
    if look.get("shoes"):
        _draw_shoe(pen, foot, sole, s, width, color, look["shoes"], seed)
    else:
        heel = (foot[0] - fwd[0] * s * 0.02, foot[1] - fwd[1] * s * 0.02)
        toe = (foot[0] + fwd[0] * s * 0.12, foot[1] + fwd[1] * s * 0.12)
        pen.taper([heel, toe], width * 0.95, width * 0.75, color, amp=0.2, seed=seed + 12)


def _draw_shoe(pen, foot, sole, s, width, color, fill, seed):
    fwd, up = sole
    base = (foot[0] - up[0] * width * 0.45, foot[1] - up[1] * width * 0.45)

    def at(a, b):
        return (base[0] + fwd[0] * a * s + up[0] * b * s, base[1] + fwd[1] * a * s + up[1] * b * s)

    centre, ra, rb = 0.055, 0.115, 0.085
    outline = [at(centre + ra * math.cos(math.pi * i / 14), rb * math.sin(math.pi * i / 14)) for i in range(15)]
    pen.shape(outline, fill, color, width * 0.6, amp=0.3, seed=seed + 13)


def _draw_arm(pen, joints, side, look, s, width, color, skin, seed):
    root, elbow, hand = joints["shoulder" + side], joints["elbow" + side], joints["hand" + side]
    pen.taper([root, elbow, hand], width * 1.08, width * 0.86, color, amp=1.0, seed=seed + 5)
    if look.get("shirt"):
        end = (root[0] + (elbow[0] - root[0]) * 0.42, root[1] + (elbow[1] - root[1]) * 0.42)
        w = s * 0.14
        pen.line([root, end], w + width * 1.3, color, amp=0.4, seed=seed + 14)
        pen.line([root, end], w, look["shirt"], amp=0.4, seed=seed + 14)
    if look.get("gloves"):  # round cartoon hands
        pen.shape(circle(hand[0], hand[1], s * 0.055, n=16), skin, color, width * 0.6, amp=0.2, seed=seed + 15)
    else:
        pen.dot(hand[0], hand[1], max(width * 0.75, s * 0.035), color)


def _draw_torso(pen, joints, look, s, width, color, seed, up, across):
    hip, neck, shoulder = joints["hip"], joints["neck"], joints["shoulder"]
    head = joints["head"]
    pen.taper([hip, neck, head], width * 1.15, width * 1.0, color, amp=1.0, seed=seed + 4)  # the head hides the end
    if look.get("shirt"):
        top = (shoulder[0] + up[0] * s * 0.11, shoulder[1] + up[1] * s * 0.11)
        bottom = (hip[0] - up[0] * s * 0.04, hip[1] - up[1] * s * 0.04)

        def at(base, k, lift=0.0):
            return (base[0] + across[0] * k * s + up[0] * lift * s, base[1] + across[1] * k * s + up[1] * lift * s)

        outline = [
            at(top, 0.1),
            at(top, 0.27, -0.04),  # shoulder
            at(top, 0.3, -0.12),
            at(top, 0.26, -0.3),  # armpit
            at(bottom, 0.26),
            at(bottom, -0.26),
            at(top, -0.26, -0.3),
            at(top, -0.3, -0.12),
            at(top, -0.27, -0.04),
            at(top, -0.1),
            at(top, 0.0, -0.07),  # neckline
        ]
        pen.shape(_rounded(outline, 1), look["shirt"], color, width * 0.8, amp=0.7, seed=seed + 7)
    if look.get("tunic"):
        _draw_tunic(pen, look, joints, s, width, color, seed, up, across)


def _draw_tunic(pen, look, joints, s, width, color, seed, up, across):
    hip, neck, shoulder = joints["hip"], joints["neck"], joints["shoulder"]
    nx, ny = across
    ux, uy = up
    top, bottom = s * 0.24, s * 0.27
    top_left = (shoulder[0] + nx * top, shoulder[1] + ny * top)
    top_right = (neck[0] - nx * top * 0.3, neck[1] - ny * top * 0.3)
    hem = []
    for i in range(7):
        side = (-1 + 2 * i / 6) * bottom
        down = s * (0.30 if i % 2 == 0 else 0.22)  # zig-zag hem
        hem.append((hip[0] - nx * side - ux * down, hip[1] - ny * side - uy * down))
    poly = [top_left, top_right, (shoulder[0] - nx * top, shoulder[1] - ny * top)] + hem[::-1]
    pen.poly_fill(poly, look["tunic"])
    spots = ((0.3, 0.5), (-0.4, 0.2), (0.1, -0.2), (-0.5, -0.45), (0.55, -0.1), (-0.1, 0.65))
    for a, b in spots:
        cx = hip[0] + ux * s * (0.3 + b * 0.35) + nx * s * a * 0.13
        cy = hip[1] + uy * s * (0.3 + b * 0.35) + ny * s * a * 0.13
        pen.dot(cx, cy, s * 0.028, look.get("spots", (90, 55, 25)))
    pen.line(poly + [poly[0]], width * 0.8, color, amp=0.8, seed=seed + 7)


# ----------------------------------------------------------------------------- head


def _draw_head(pen, p, look, frame, width, color, skin, seed):
    pen.shape(frame.ellipse(0, 0, 1, 1, n=36), skin, None)
    pen.line(frame.ellipse(0, 0, 1, 1, n=36, start=-100, sweep=375), width, color, amp=1.2, seed=seed + 1)
    has_hat = bool(look.get("hat"))
    if has_hat:
        _draw_beanie(pen, frame, look["hat"], width, color, seed)
    elif look.get("hair"):
        for i in range(10):
            angle = math.radians(20 + i * 15.5)
            k = 1.35 + 0.18 * math.sin(i * 2.3)
            root = frame.at(math.cos(angle) * 0.9, math.sin(angle) * 0.9)
            tip = frame.at(math.cos(angle - 0.12) * k, math.sin(angle - 0.12) * k)
            pen.line([root, tip], width * 0.9, color, amp=0.3, seed=seed + 9 + i)
    elif look.get("curl", True):
        curl = [frame.at(0.05, 0.93), frame.at(0.15, 1.2)]
        curl += [
            frame.at(0.31 + math.cos(a) * 0.16, 1.2 - math.sin(a) * 0.16)
            for a in [math.pi + i * 0.42 for i in range(12)]
        ]
        pen.line(curl, width * 0.8, color, amp=0.4, seed=seed + 2)
    _draw_face(pen, p, look, frame, width, color, skin, has_hat, seed)


def _draw_beanie(pen, frame, fill, width, color, seed):
    dark = _darker(fill)
    dome = [
        frame.at(-0.05 + 1.0 * math.cos(math.pi * i / 20), 0.42 + 0.66 * math.sin(math.pi * i / 20)) for i in range(21)
    ]
    pen.shape(dome, fill, color, width * 0.8, amp=0.6, seed=seed + 8)
    band = [frame.at(-1.1, 0.28), frame.at(1.06, 0.28), frame.at(1.04, 0.56), frame.at(-1.08, 0.56)]
    band = _rounded(band, 1)
    pen.shape(band, fill, color, width * 0.75, amp=0.4, seed=seed + 16)
    for i in range(7):
        a = -0.84 + i * 0.28
        pen.line([frame.at(a, 0.33), frame.at(a, 0.51)], width * 0.45, dark, wob=False)
    pom = frame.at(-0.12, 1.16)
    pen.shape(circle(pom[0], pom[1], frame.r * 0.22, n=16), fill, color, width * 0.7, amp=0.3, seed=seed + 17)


def _draw_face(pen, p, look, frame, width, color, skin, has_hat, seed):
    gaze, turn, mouth = p["look"], p.get("turn", 0.0), p["mouth"]
    shift = turn * 0.3
    eye_b = (-0.1 if has_hat else 0.08) + gaze * 0.3
    eyes = [0.04 + shift, 0.40 + shift]
    eye_style = p["eyes"]
    line_w = width * 0.62

    if look.get("blush"):
        for a in (eyes[0] - 0.1, eyes[1] + 0.12):
            pen.poly_fill(frame.ellipse(a, eye_b - 0.26, 0.12, 0.065, n=14), look["blush"])

    for a in eyes:
        if eye_style in ("closed", "blink"):
            if eye_style == "closed" and mouth > 0.3:  # happy closed eyes: ^ ^
                pts = _quad(
                    frame.at(a - 0.1, eye_b - 0.03), frame.at(a, eye_b + 0.1), frame.at(a + 0.1, eye_b - 0.03), 6
                )
            else:
                pts = [frame.at(a - 0.09, eye_b - 0.02), frame.at(a + 0.09, eye_b - 0.02)]
            pen.line(pts, line_w, color, wob=False)
        elif eye_style == "wide":
            pen.shape(
                frame.ellipse(a, eye_b + 0.02, 0.15, 0.18, n=16),
                WHITE if skin != color else skin,
                color,
                width * 0.5,
                amp=0.15,
            )
            pen.poly_fill(frame.ellipse(a + 0.03, eye_b + 0.01, 0.065, 0.085, n=12), color)
        else:
            pen.poly_fill(frame.ellipse(a, eye_b, 0.075, 0.1, n=12), color)
            if look.get("shine"):
                pen.poly_fill(frame.ellipse(a + 0.025, eye_b + 0.04, 0.028, 0.028, n=8), WHITE)
        if p.get("tears", 0.0) > 0.3:
            drop = [frame.at(a + 0.05, eye_b - 0.12)] + frame.ellipse(
                a + 0.05, eye_b - 0.3, 0.06, 0.08, n=10, start=30, sweep=300
            )
            pen.shape(drop, TEAR, None)

    if look.get("brows", True) and not (eye_style == "closed" and mouth <= 0.3):
        lift = p.get("brow", 0.0) + 0.9 * max(0.0, -mouth) + (0.6 if eye_style == "wide" else 0.0)
        base = eye_b + 0.24 + 0.04 * max(0.0, mouth)
        centre = (eyes[0] + eyes[1]) / 2
        for a in eyes:
            inward = 1 if a < centre else -1
            outer = frame.at(a - inward * 0.11, base - 0.02 * lift)
            inner = frame.at(a + inward * 0.09, base + 0.09 * lift)
            pen.line([outer, inner], width * 0.55, color, wob=False)

    _draw_mouth(pen, p, look, frame, width, color, skin, gaze, shift, seed)


def _draw_mouth(pen, p, look, frame, width, color, skin, gaze, shift, seed):
    mouth, opening = p["mouth"], max(0.0, p.get("open", 0.0))
    if p["eyes"] == "wide" and mouth < -0.1:
        opening = max(opening, 0.45)  # gasp
    ma, mb = 0.24 + shift, -0.4 + gaze * 0.15
    half = 0.17 + 0.03 * opening
    left, right = frame.at(ma - half, mb + mouth * 0.06), frame.at(ma + half, mb + mouth * 0.06)
    inside = look.get("mouth_fill", MOUTH)
    if opening < 0.05:
        pen.line(
            _quad(left, frame.at(ma, mb - mouth * 0.13), right, 8),
            width * 0.62,
            color,
            amp=0.3,
            seed=seed + 3,
            wob=False,
        )
    elif mouth < -0.1:  # round "O" mouth: surprise, fear, shouting
        pen.shape(
            frame.ellipse(ma, mb - 0.03, 0.08 + 0.05 * opening, 0.07 + 0.13 * opening, n=16),
            inside,
            color,
            width * 0.55,
            amp=0.2,
        )
    else:
        top = _quad(left, frame.at(ma, mb - mouth * 0.1), right, 8)
        bottom = _quad(right, frame.at(ma, mb - mouth * 0.12 - 0.08 - opening * 0.34), left, 8)
        pen.shape(top + bottom[1:], inside, color, width * 0.55, amp=0.2, seed=seed + 3)
        if opening > 0.35 and look.get("tongue", True) and inside != skin:
            pen.poly_fill(
                frame.ellipse(ma + 0.03, mb - mouth * 0.12 - 0.05 - opening * 0.24, 0.08, 0.045, n=10), TONGUE
            )
