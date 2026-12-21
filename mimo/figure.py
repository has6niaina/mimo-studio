"""Drawing of a character: brush-stroke limbs, hands, feet, clothes, an expressive face, or image parts.

The skeleton comes from :mod:`mimo.rig`; this module only paints it. A ``look`` dict chooses the
body and the costume. Themes have one (Mimo's default look), and :mod:`mimo.characters` builds one
from a ``character.json`` file.

Body
    ``head_k``, ``torso_k``, ``neck_k``, ``arm_k``, ``leg_k`` (sizes and lengths, 1.0 = classic),
    ``shoulder_w`` and ``hip_w`` (half-widths in figure units), ``line`` (line colour), ``line_k``
    (line width), ``skin`` (head and hand colour), ``gloves`` (round outlined hands), ``fingers``
    (real hands, ``hand_k`` their size), ``foot_k`` (shoe size), ``cartoon`` (front view, curved limbs
    and a bold face, see :mod:`mimo.cartoon`).
Hair and hat
    ``hair`` (True or a colour) with ``hair_style``: spiky, short, long, ponytail, bun, afro, curl,
    messy, none, or the doodle ones: curly, strands, braid, fringe, topknot; ``hat`` (colour) with ``hat_style``:
    beanie, cap, tophat, crown or sunhat; ``bow`` (colour).
Clothes
    ``shirt`` (colour) with ``top_style``: tshirt, longsleeve, dress, suit or
    barrel (a hollow body, ``barrel`` its colour); ``tie``; ``tunic``
    with ``spots``; ``pants`` (colour) with ``bottom_style``: shorts, pants or skirt; ``shoes``.
Face
    ``brows`` (default True), ``shine`` (eye highlight), ``lashes``, ``blush``, ``glasses``,
    ``beard``, ``mustache``, ``earrings``, ``mouth_fill``.
Images
    ``images``: PIL images by part name (see :data:`IMAGE_PARTS`), ``image_opts`` (``scale`` and
    ``overlap`` per part) and ``face`` ("image": the head images carry the face; "draw": an
    animated face is drawn over the head image).

Face features live in a "head frame" (``a`` forward, ``b`` up, in head radii), so they follow
the head when the figure leans, falls or lies down.
"""

from __future__ import annotations

import math

from mimo import cartoon, doodle
from mimo.pen import circle
from mimo.rig import HEAD_R, place
from mimo.shapes import mix, quad, unit

MOUTH = (74, 30, 34)
TONGUE = (236, 112, 110)
TEAR = (96, 170, 240)
WHITE = (255, 255, 255)
SHIRT_WHITE = (246, 246, 242)
GOLD = (246, 196, 64)
HAIR = (70, 46, 34)
FAR_SHADE = 0.82  # brightness of image limbs on the far side

HAIR_STYLES = ("spiky", "short", "long", "ponytail", "bun", "afro", "curl", "messy", *doodle.HAIR, "none")
HAT_STYLES = ("beanie", "cap", "tophat", "crown", "sunhat")
TOP_STYLES = ("tshirt", "longsleeve", "dress", "suit", "barrel", *doodle.TOPS)
BOTTOM_STYLES = ("shorts", "pants", "skirt")
HEAD_IMAGES = ("head", "head_blink", "head_talk", "head_happy", "head_sad", "head_surprised")
WHOLE = "whole"  # one picture of the entire character
BODY_IMAGES = ("torso", "upper_arm", "forearm", "hand", "thigh", "shin", "foot")
IMAGE_PARTS = (*HEAD_IMAGES, *BODY_IMAGES, WHOLE)


def _luma(color) -> float:
    return 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]


def _darker(color, k: float = 0.78):
    return tuple(int(c * k) for c in color)


def _tube(path, w: float, n: int = 6):
    """Outline of a thick round-capped line along ``path``: a sleeve or a trouser leg."""
    left, right = [], []
    for i, p in enumerate(path):
        a, b = path[max(0, i - 1)], path[min(len(path) - 1, i + 1)]
        dx, dy = unit(b[0] - a[0], b[1] - a[1])
        left.append((p[0] - dy * w / 2, p[1] + dx * w / 2))
        right.append((p[0] + dy * w / 2, p[1] - dx * w / 2))

    def cap(p, q, first, last):
        """Half circle around ``p``, bulging away from ``q``, going from ``first`` to ``last``."""
        dx, dy = unit(q[0] - p[0], q[1] - p[1])
        away = math.atan2(-dy, -dx)
        pts = [(p[0] + math.cos(away + a) * w / 2, p[1] + math.sin(away + a) * w / 2)
               for a in (math.pi / 2 - math.pi * k / n for k in range(1, n))]  # fmt: skip
        return pts if math.dist(pts[0], first) <= math.dist(pts[-1], first) else pts[::-1]

    end = cap(path[-1], path[-2], left[-1], right[-1])
    begin = cap(path[0], path[1], right[0], left[0])
    return left + end + right[::-1] + begin


def _rounded(pts, rounds: int = 2):
    """Chaikin corner cutting on a closed polygon: rounds its corners."""
    for _ in range(rounds):
        out = []
        for a, b in zip(pts, pts[1:] + pts[:1]):
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        pts = out
    return pts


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


class _Ink:
    """What every drawing helper needs: the pen, sizes, colours and the costume."""

    def __init__(self, pen, look, s, width, color, skin, seed, facing):
        self.pen, self.look, self.s = pen, look, s
        self.width, self.color, self.skin = width, color, skin
        self.seed, self.facing = seed, facing
        self.images = look.get("images") or {}
        self.opts = look.get("image_opts") or {}
        # Face lines in the line colour, unless it hardly shows on the skin (chalk lines on a light face).
        self.face = color if abs(_luma(color) - _luma(skin)) > 60 else ((34, 28, 30) if _luma(skin) > 110 else WHITE)

    def bone(self, part: str, a, b, shade: float = 1.0):
        """Stretch the image of ``part`` from joint ``a`` to joint ``b``."""
        opts = self.opts.get(part, {})
        self.pen.bone(self.images[part], a, b, opts.get("scale", 1.0), opts.get("overlap", 0.2), self.facing < 0, shade)

    def scale(self, part: str, default: float = 1.0) -> float:
        return self.opts.get(part, {}).get("scale", default)


def draw(pen, p, s, x, ground, facing=1, width=6, color=(20, 20, 20), seed=0, fill_head=None, look=None):
    """Draw the figure for pose ``p`` (size ``s``, feet on ``ground``) and return its world joints."""
    look = look or {}
    joints = place(p, s, x, ground, facing, look)
    color = tuple(look.get("line", color))
    width *= look.get("line_k", 1.0)
    skin = tuple(look.get("skin", fill_head if fill_head is not None else WHITE))
    ink = _Ink(pen, look, s, width, color, skin, seed, facing)
    ink.paper = tuple(fill_head if fill_head is not None else WHITE)  # white clothes and hair
    if WHOLE in ink.images:
        _draw_whole(ink, p, joints, ground)
        return joints
    hip, neck = joints["hip"], joints["neck"]
    up = unit(neck[0] - hip[0], neck[1] - hip[1])
    across = (-up[1], up[0])  # points to the screen right when the figure stands upright
    # Directions along and across the soles: horizontal, unless the whole body is tilted.
    tilt = p.get("tilt", 0.0)
    sole = ((facing * math.cos(tilt), math.sin(tilt)), (facing * math.sin(tilt), -math.cos(tilt)))

    sketched = bool(look.get("doodle"))
    if sketched:
        doodle.draw_back(ink, joints, up, across)
    for side in ("2", "1"):
        _draw_leg(ink, p, joints, side, sole, tilt)
    sideways = not sketched or cartoon.frontness(p) < 0.5
    if sideways:
        _draw_arm(ink, p, joints, "2")
    _draw_torso(ink, joints, up, across)
    fingers = bool(look.get("fingers"))
    if not fingers and not sketched:
        _draw_arm(ink, p, joints, "1")

    head = joints["head"]
    head_up = unit(head[0] - neck[0], head[1] - neck[1])
    frame = HeadFrame(head, head_up, facing, HEAD_R * s * look.get("head_k", 1.0))
    _draw_head(ink, p, frame)
    if sketched:
        if p.get("marks") in doodle.MARKS:
            doodle.draw_marks(ink, p["marks"], frame, joints)
        if not sideways:
            _draw_arm(ink, p, joints, "2")
    if fingers or sketched:  # hands pass in front of the face
        _draw_arm(ink, p, joints, "1")
    return joints


def _draw_whole(ink, p, joints, ground):
    """A character that is one picture: it leans, bobs and stretches with the pose, like a paper puppet."""
    im = ink.images[WHOLE]
    head, hip = joints["head"], joints["hip"]
    r = HEAD_R * ink.s * ink.look.get("head_k", 1.0)
    feet = min(ground, max(joints["foot1"][1], joints["foot2"][1]))
    standing = 2.75 * ink.s * ink.scale(WHOLE, 1.0)  # the height of a drawn character
    height = max(0.6 * standing, min(1.06 * standing, (feet - head[1] + r) * ink.scale(WHOLE, 1.0)))
    speech = 1 + 0.045 * p.get("open", 0.0)
    lean = math.degrees(math.atan2(hip[0] - head[0], hip[1] - head[1]))
    lean = max(-90.0, min(90.0, lean if abs(lean) > 40 else 0.55 * lean))
    a = math.radians(lean)
    height *= speech
    width = height * im.width / im.height * (2 - speech)
    foot = ((joints["foot1"][0] + joints["foot2"][0]) / 2, feet)
    centre = (foot[0] - math.sin(a) * height / 2, foot[1] - math.cos(a) * height / 2)
    ink.pen.image(im, centre, (width, height), lean, ink.facing < 0)


# ----------------------------------------------------------------------------- body


def _draw_leg(ink, p, joints, side, sole, tilt):
    pen, look, s, width, color, seed = ink.pen, ink.look, ink.s, ink.width, ink.color, ink.seed
    hip, knee, foot = joints["hip" + side], joints["knee" + side], joints["foot" + side]
    shade = FAR_SHADE if side == "2" else 1.0
    if "thigh" in ink.images and "shin" in ink.images:
        ink.bone("thigh", hip, knee, shade)
        ink.bone("shin", knee, foot, shade)
    else:
        path = cartoon.limb(hip, knee, foot) if look.get("cartoon") else [hip, knee, foot]
        pen.taper(path, width * 1.12, width * 0.92, color, amp=0.6 if look.get("cartoon") else 1.0, seed=seed + 6)
        if look.get("pants"):
            _draw_pants(ink, hip, knee, foot, look.get("bottom_style", "shorts"))
    fwd, up = sole
    if look.get("cartoon") and side == "2":  # seen from the front, the feet point apart
        turn = 1 - 2 * cartoon.frontness(p)
        turn = math.copysign(max(0.8 if look.get("doodle") else 0.5, abs(turn)), turn)
        fwd = (fwd[0] * turn, fwd[1] * turn)
    if "foot" in ink.images:
        im = ink.images["foot"]
        w = s * 0.26 * ink.scale("foot")
        h = w * im.height / im.width
        centre = (foot[0] + fwd[0] * s * 0.05 + up[0] * h * 0.3, foot[1] + fwd[1] * s * 0.05 + up[1] * h * 0.3)
        pen.image(im, centre, (w, h), -math.degrees(tilt) * ink.facing, ink.facing < 0, shade)
    elif look.get("doodle") and not look.get("shoes"):
        doodle.draw_foot(ink, foot, (fwd, up))
    elif look.get("shoes"):
        fill = color if look["shoes"] is True else look["shoes"]
        _draw_shoe(ink, foot, (fwd, up), fill)
    else:
        heel = (foot[0] - fwd[0] * s * 0.02, foot[1] - fwd[1] * s * 0.02)
        toe = (foot[0] + fwd[0] * s * 0.12, foot[1] + fwd[1] * s * 0.12)
        pen.taper([heel, toe], width * 0.95, width * 0.75, color, amp=0.2, seed=seed + 12)


def _draw_pants(ink, hip, knee, foot, style):
    if style == "skirt":
        return  # drawn with the torso, over both legs
    top = mix(hip, knee, -0.15)
    if style == "pants":
        path, w = [top, knee, mix(knee, foot, 0.9)], ink.s * 0.13
    else:
        path, w = [top, mix(hip, knee, 0.8)], ink.s * 0.15
    fill = ink.look["pants"]
    if ink.look.get("doodle") and fill == WHITE:
        fill = ink.paper  # white means "not coloured in", also on a blackboard
    ink.pen.shape(_tube(path, w), fill, ink.color, ink.width * 0.65, amp=0.4, seed=ink.seed + 11)


def _draw_shoe(ink, foot, sole, fill):
    s, width = ink.s, ink.width
    fwd, up = sole
    base = (foot[0] - up[0] * width * 0.45, foot[1] - up[1] * width * 0.45)

    def at(a, b):
        return (base[0] + fwd[0] * a * s + up[0] * b * s, base[1] + fwd[1] * a * s + up[1] * b * s)

    k = ink.look.get("foot_k", 1.0)
    centre, ra, rb = 0.055 + 0.115 * (k - 1), 0.115 * k, 0.085 * (0.4 + 0.6 * k)
    outline = [at(centre + ra * math.cos(math.pi * i / 14), rb * math.sin(math.pi * i / 14)) for i in range(15)]
    ink.pen.shape(outline, fill, ink.color, width * 0.6, amp=0.3, seed=ink.seed + 13)


def _draw_arm(ink, p, joints, side):
    pen, look, s, width, color, seed = ink.pen, ink.look, ink.s, ink.width, ink.color, ink.seed
    root, elbow, hand = joints["shoulder" + side], joints["elbow" + side], joints["hand" + side]
    shade = FAR_SHADE if side == "2" else 1.0
    if look.get("doodle") and "upper_arm" not in ink.images:
        doodle.draw_arm(ink, joints, side)
        return
    if "upper_arm" in ink.images and "forearm" in ink.images:
        ink.bone("upper_arm", root, elbow, shade)
        ink.bone("forearm", elbow, hand, shade)
    else:
        path = cartoon.limb(root, elbow, hand) if look.get("cartoon") else [root, elbow, hand]
        pen.taper(path, width * 1.08, width * 0.86, color, amp=0.6 if look.get("cartoon") else 1.0, seed=seed + 5)
        _draw_sleeve(ink, root, elbow, hand)
    if "hand" in ink.images:
        d = unit(hand[0] - elbow[0], hand[1] - elbow[1])
        length = s * 0.17 * ink.scale("hand")
        start = (hand[0] - d[0] * length * 0.2, hand[1] - d[1] * length * 0.2)
        end = (hand[0] + d[0] * length * 0.8, hand[1] + d[1] * length * 0.8)
        pen.bone(ink.images["hand"], start, end, 1.0, 0.0, ink.facing < 0, shade)
    elif look.get("fingers"):
        cartoon.draw_hand(ink, p, joints, side)
    elif look.get("gloves"):  # round cartoon hands
        pen.shape(circle(hand[0], hand[1], s * 0.055, n=16), ink.skin, color, width * 0.6, amp=0.2, seed=seed + 15)
    else:
        pen.dot(hand[0], hand[1], max(width * 0.75, s * 0.035), color)


def _draw_sleeve(ink, root, elbow, hand):
    look = ink.look
    if not look.get("shirt"):
        return
    style = look.get("top_style", "tshirt")
    if style in ("longsleeve", "suit"):
        path, w = [root, elbow, mix(elbow, hand, 0.82)], ink.s * 0.11
    elif style == "dress":
        path, w = [root, mix(root, elbow, 0.25)], ink.s * 0.13
    else:
        path, w = [root, mix(root, elbow, 0.42)], ink.s * 0.14
    ink.pen.shape(_tube(path, w), look["shirt"], ink.color, ink.width * 0.65, amp=0.3, seed=ink.seed + 14)


def _draw_torso(ink, joints, up, across):
    pen, look, s, width, color, seed = ink.pen, ink.look, ink.s, ink.width, ink.color, ink.seed
    hip, neck, shoulder, head = joints["hip"], joints["neck"], joints["shoulder"], joints["head"]

    def at(base, k, lift=0.0):
        return (base[0] + across[0] * k * s + up[0] * lift * s, base[1] + across[1] * k * s + up[1] * lift * s)

    if "torso" in ink.images:
        ink.bone("torso", at(neck, 0, 0.04), at(hip, 0, -0.06))
        return
    if look.get("top_style") in doodle.TOPS:
        doodle.draw_body(ink, joints, up, across)
        return
    if look.get("top_style") == "barrel":
        cartoon.draw_barrel(ink, joints, up, across)
        return
    pen.taper([hip, neck, head], width * 1.15, width * 1.0, color, amp=1.0, seed=seed + 4)  # the head hides the end
    style = look.get("top_style", "tshirt")
    if look.get("pants") and look.get("bottom_style") == "skirt":
        skirt = [at(hip, 0.25, 0.14), at(hip, 0.38, -0.4), at(hip, -0.38, -0.4), at(hip, -0.25, 0.14)]
        pen.shape(_rounded(skirt, 1), look["pants"], color, width * 0.8, amp=0.6, seed=seed + 18)
    if look.get("shirt"):
        top = at(shoulder, 0, 0.11)
        outline = [at(top, 0.1), at(top, 0.27, -0.04), at(top, 0.3, -0.12), at(top, 0.26, -0.3)]  # shoulder, armpit
        if style == "dress":  # an A-line dress that flares down to the knees
            outline += [at(hip, 0.24, 0.12), at(hip, 0.44, -0.5), at(hip, -0.44, -0.5), at(hip, -0.24, 0.12)]
        else:
            outline += [at(hip, 0.26, -0.04), at(hip, -0.26, -0.04)]
        outline += [at(top, -0.26, -0.3), at(top, -0.3, -0.12), at(top, -0.27, -0.04), at(top, -0.1)]
        outline.append(at(top, 0.0, -0.07))  # neckline
        pen.shape(_rounded(outline, 1), look["shirt"], color, width * 0.8, amp=0.7, seed=seed + 7)
        if style == "suit":
            collar = [at(top, -0.1), at(top, 0.1), at(top, 0.0, -0.32)]
            pen.shape(collar, SHIRT_WHITE, color, width * 0.5, amp=0.2, seed=seed + 19)
        if style == "suit" or look.get("tie"):
            tie = [at(top, -0.035, -0.06), at(top, 0.035, -0.06), at(top, 0.055, -0.42), at(top, 0.0, -0.5),
                   at(top, -0.055, -0.42)]  # fmt: skip
            pen.shape(tie, look.get("tie", (200, 50, 50)), color, width * 0.45, amp=0.2, seed=seed + 20)
    if look.get("tunic"):
        _draw_tunic(ink, joints, up, across)


def _draw_tunic(ink, joints, up, across):
    pen, look, s, width, color, seed = ink.pen, ink.look, ink.s, ink.width, ink.color, ink.seed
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


def _hair_style(look) -> str:
    if not look.get("hair"):
        return "curl" if look.get("curl", True) and not look.get("hat") else "none"
    return look.get("hair_style", "spiky")


def _hair_color(ink):
    hair = ink.look.get("hair")
    if isinstance(hair, (list, tuple)):
        return tuple(hair)
    return tuple(ink.look.get("hair_color", ink.color if hair is True else HAIR))


def _head_image(ink, p) -> str | None:
    """The head image that fits the expression, or ``None`` to draw the head."""
    images = ink.images
    if "head" not in images:
        return None
    eyes, mouth, opening = p["eyes"], p["mouth"], p.get("open", 0.0)
    wanted = []
    if eyes in ("blink", "closed") and not (eyes == "closed" and mouth > 0.3):
        wanted.append("head_blink")
    if eyes == "wide":
        wanted.append("head_surprised")
    if opening > 0.25:
        wanted.append("head_talk")
    if mouth < -0.2:
        wanted.append("head_sad")
    if mouth > 0.75 or (eyes == "closed" and mouth > 0.3):
        wanted.append("head_happy")
    return next((name for name in wanted if name in images), "head")


def _draw_head(ink, p, frame):
    pen, look, width, color, seed = ink.pen, ink.look, ink.width, ink.color, ink.seed
    name = _head_image(ink, p)
    if name:
        im = ink.images[name]
        size = 2 * frame.r * ink.scale("head", 1.25)
        jaw = 1 + 0.06 * p.get("open", 0.0) if "head_talk" not in ink.images else 1.0  # speaks without a talk image
        angle = math.degrees(math.atan2(-frame.up[0], -frame.up[1]))
        pen.image(im, (frame.cx, frame.cy), (size * im.width / im.height, size * jaw), angle, ink.facing < 0)
        if look.get("face") == "draw":
            _draw_face(ink, p, frame, has_hat=False)
        return
    style = _hair_style(look)
    has_hat = bool(look.get("hat"))
    _draw_back_hair(ink, frame, style)
    pen.shape(frame.ellipse(0, 0, 1, 1, n=36), ink.skin, None)
    pen.line(
        frame.ellipse(0, 0, 1, 1, n=36, start=-100, sweep=375),
        width,
        color,
        amp=0.5 if look.get("cartoon") else 1.2,
        seed=seed + 1,
    )
    if look.get("earrings"):
        ear = frame.at(-0.38, -0.5)
        pen.shape(circle(ear[0], ear[1], frame.r * 0.09, n=10), tuple(look["earrings"]), color, width * 0.4, amp=0.1)
    _draw_front_hair(ink, frame, style, has_hat)
    if has_hat:
        _draw_hat(ink, frame, look.get("hat_style", "beanie"), tuple(look["hat"]))
    if look.get("bow"):
        _draw_bow(ink, frame, tuple(look["bow"]))
    if look.get("doodle"):
        doodle.draw_face(ink, p, frame)
    elif look.get("cartoon"):
        cartoon.draw_face(ink, p, frame)
    else:
        _draw_face(ink, p, frame, has_hat)


def _draw_back_hair(ink, frame, style):
    """Hair that sits behind the head: long hair, a ponytail, a bun or an afro."""
    pen, width, color, seed = ink.pen, ink.width, ink.color, ink.seed
    fill = _hair_color(ink)
    if style in doodle.HAIR:
        doodle.draw_back_hair(ink, frame, style)
    elif style == "long":
        back = frame.ellipse(0, 0.05, 1.12, 1.12, n=20, start=30, sweep=170)
        back += [frame.at(-1.2, -1.2), frame.at(-0.95, -2.05), frame.at(-0.15, -1.75), frame.at(0.2, -0.6)]
        pen.shape(_rounded(back, 1), fill, color, width * 0.8, amp=0.6, seed=seed + 21)
    elif style == "ponytail":
        tail = quad(frame.at(-0.75, 0.55), frame.at(-1.9, 0.6), frame.at(-1.55, -0.9), 10)
        tail += quad(frame.at(-1.55, -0.9), frame.at(-1.2, 0.0), frame.at(-0.85, 0.05), 8)[1:]
        pen.shape(tail, fill, color, width * 0.8, amp=0.5, seed=seed + 22)
    elif style == "bun":
        bun = frame.at(-0.3, 1.08)
        pen.shape(circle(bun[0], bun[1], frame.r * 0.4, n=20), fill, color, width * 0.8, amp=0.4, seed=seed + 23)
    elif style == "afro":
        cloud = []
        for i in range(14):
            angle = 2 * math.pi * i / 14
            cloud += frame.ellipse(-0.12 + 1.25 * math.cos(angle), 0.28 + 1.18 * math.sin(angle), 0.32, 0.32, n=6,
                                   start=math.degrees(angle) - 75, sweep=150)  # fmt: skip
        pen.shape(cloud, fill, color, width * 0.8, amp=0.4, seed=seed + 24)


def _draw_front_hair(ink, frame, style, has_hat):
    """Hair on top of the head, in front of it (hidden by a hat)."""
    pen, width, color, seed = ink.pen, ink.width, ink.color, ink.seed
    fill = _hair_color(ink)
    if style in doodle.HAIR:
        doodle.draw_front_hair(ink, frame, style, has_hat)
    elif style == "spiky" and not has_hat:
        for i in range(10):
            angle = math.radians(20 + i * 15.5)
            k = 1.35 + 0.18 * math.sin(i * 2.3)
            root = frame.at(math.cos(angle) * 0.9, math.sin(angle) * 0.9)
            tip = frame.at(math.cos(angle - 0.12) * k, math.sin(angle - 0.12) * k)
            pen.line([root, tip], width * 0.9, fill, amp=0.3, seed=seed + 9 + i)
    elif style == "curl":
        curl = [frame.at(0.05, 0.93), frame.at(0.15, 1.2)]
        curl += [
            frame.at(0.31 + math.cos(a) * 0.16, 1.2 - math.sin(a) * 0.16)
            for a in [math.pi + i * 0.42 for i in range(12)]
        ]
        pen.line(curl, width * 0.8, color, amp=0.4, seed=seed + 2)
    elif style == "messy" and not has_hat:
        cartoon.draw_messy_hair(ink, frame, fill)
    elif style in ("short", "long", "ponytail", "bun", "afro"):
        outer = frame.ellipse(0, 0.02, 1.07, 1.07, n=24, start=12, sweep=193)
        fringe = [frame.at(-0.98, -0.28), frame.at(-0.72, 0.3), frame.at(-0.15, 0.5), frame.at(0.25, 0.6),
                  frame.at(0.55, 0.42), frame.at(0.8, 0.5), frame.at(1.02, 0.25)]  # fmt: skip
        pen.shape(outer + fringe, fill, color, width * 0.8, amp=0.5, seed=seed + 25)


def _draw_hat(ink, frame, style, fill):
    pen, width, color, seed = ink.pen, ink.width, ink.color, ink.seed
    if style == "sunhat":
        doodle.draw_sunhat(ink, frame, fill)
    elif style == "cap":
        dome = frame.ellipse(-0.02, 0.38, 1.04, 0.72, n=20, start=0, sweep=180)
        pen.shape(dome, fill, color, width * 0.8, amp=0.5, seed=seed + 8)
        brim = frame.ellipse(1.05, 0.4, 0.62, 0.11, n=16)
        pen.shape(brim, _darker(fill), color, width * 0.7, amp=0.3, seed=seed + 16)
        button = frame.at(-0.05, 1.1)
        pen.dot(button[0], button[1], frame.r * 0.09, _darker(fill))
    elif style == "tophat":
        crown = [frame.at(-0.68, 0.62), frame.at(-0.62, 1.85), frame.at(0.62, 1.85), frame.at(0.68, 0.62)]
        pen.shape(crown, fill, color, width * 0.8, amp=0.4, seed=seed + 8)
        pen.shape(frame.ellipse(0, 0.62, 1.15, 0.13, n=18), fill, color, width * 0.75, amp=0.3, seed=seed + 16)
        band = [frame.at(-0.66, 0.75), frame.at(0.66, 0.75), frame.at(0.65, 0.95), frame.at(-0.65, 0.95)]
        pen.poly_fill(band, (200, 50, 50) if sum(fill) < 200 else _darker(fill, 0.5))
    elif style == "crown":
        pts = [frame.at(-0.72, 0.6), frame.at(-0.8, 1.35), frame.at(-0.4, 0.95), frame.at(0.0, 1.45),
               frame.at(0.4, 0.95), frame.at(0.8, 1.35), frame.at(0.72, 0.6)]  # fmt: skip
        pen.shape(pts, fill, color, width * 0.75, amp=0.3, seed=seed + 8)
        for a, b in ((-0.8, 1.35), (0.0, 1.45), (0.8, 1.35)):
            tip = frame.at(a, b)
            pen.dot(tip[0], tip[1], frame.r * 0.08, (220, 60, 70))
    else:
        _draw_beanie(ink, frame, fill)


def _draw_beanie(ink, frame, fill):
    pen, width, color, seed = ink.pen, ink.width, ink.color, ink.seed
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


def _draw_bow(ink, frame, fill):
    pen, width, color = ink.pen, ink.width, ink.color
    ka, kb = -0.55, 0.88
    for side in (-1, 1):
        wing = [frame.at(ka, kb), frame.at(ka + side * 0.42, kb + 0.28), frame.at(ka + side * 0.42, kb - 0.24)]
        pen.shape(wing, fill, color, width * 0.55, amp=0.2)
    centre = frame.at(ka, kb)
    pen.shape(circle(centre[0], centre[1], frame.r * 0.1, n=10), fill, color, width * 0.5, amp=0.1)


def _draw_face(ink, p, frame, has_hat):
    pen, look, width, color = ink.pen, ink.look, ink.width, ink.face
    gaze, turn, mouth = p["look"], p.get("turn", 0.0), p["mouth"]
    shift = turn * 0.3
    low_hat = has_hat and look.get("hat_style", "beanie") == "beanie"
    eye_b = (-0.1 if low_hat else 0.08) + gaze * 0.3
    eyes = [0.04 + shift, 0.40 + shift]
    eye_style = p["eyes"]
    line_w = width * 0.62

    if look.get("blush"):
        for a in (eyes[0] - 0.1, eyes[1] + 0.12):
            pen.poly_fill(frame.ellipse(a, eye_b - 0.26, 0.12, 0.065, n=14), tuple(look["blush"]))
    if look.get("beard"):
        _draw_beard(ink, frame, look["beard"], shift, gaze)

    for a in eyes:
        if eye_style in ("closed", "blink"):
            if eye_style == "closed" and mouth > 0.3:  # happy closed eyes: ^ ^
                pts = quad(
                    frame.at(a - 0.1, eye_b - 0.03), frame.at(a, eye_b + 0.1), frame.at(a + 0.1, eye_b - 0.03), 6
                )
            else:
                pts = [frame.at(a - 0.09, eye_b - 0.02), frame.at(a + 0.09, eye_b - 0.02)]
            pen.line(pts, line_w, color, wob=False)
        elif eye_style == "wide":
            pen.shape(
                frame.ellipse(a, eye_b + 0.02, 0.15, 0.18, n=16),
                WHITE,
                color,
                width * 0.5,
                amp=0.15,
            )
            pen.poly_fill(frame.ellipse(a + 0.03, eye_b + 0.01, 0.065, 0.085, n=12), color)
        else:
            pen.poly_fill(frame.ellipse(a, eye_b, 0.075, 0.1, n=12), color)
            if look.get("shine"):
                pen.poly_fill(frame.ellipse(a + 0.025, eye_b + 0.04, 0.028, 0.028, n=8), WHITE)
        if look.get("lashes") and eye_style not in ("closed", "blink"):
            for k in (0, 1):
                root = frame.at(a + 0.03 + k * 0.05, eye_b + 0.09)
                tip = frame.at(a + 0.06 + k * 0.09, eye_b + 0.19)
                pen.line([root, tip], width * 0.35, color, wob=False)
        if p.get("tears", 0.0) > 0.3:
            drop = [frame.at(a + 0.05, eye_b - 0.12)] + frame.ellipse(
                a + 0.05, eye_b - 0.3, 0.06, 0.08, n=10, start=30, sweep=300
            )
            pen.shape(drop, TEAR, None)

    if look.get("glasses"):
        rims = tuple(look["glasses"]) if isinstance(look["glasses"], (list, tuple)) else color
        for a in eyes:
            pen.line(frame.ellipse(a, eye_b, 0.17, 0.17, n=18), width * 0.45, rims, wob=False)
        pen.line([frame.at(eyes[0] + 0.17, eye_b), frame.at(eyes[1] - 0.17, eye_b)], width * 0.45, rims, wob=False)
        pen.line([frame.at(eyes[0] - 0.17, eye_b + 0.03), frame.at(-0.55, eye_b + 0.08)], width * 0.45, rims, wob=False)

    if look.get("brows", True) and not (eye_style == "closed" and mouth <= 0.3):
        lift = p.get("brow", 0.0) + 0.9 * max(0.0, -mouth) + (0.6 if eye_style == "wide" else 0.0)
        base = eye_b + 0.24 + 0.04 * max(0.0, mouth) + (0.04 if look.get("glasses") else 0.0)
        centre = (eyes[0] + eyes[1]) / 2
        brow_color = _hair_color(ink) if look.get("hair") and look.get("hair_style", "spiky") != "spiky" else color
        for a in eyes:
            inward = 1 if a < centre else -1
            outer = frame.at(a - inward * 0.11, base - 0.02 * lift)
            inner = frame.at(a + inward * 0.09, base + 0.09 * lift)
            pen.line([outer, inner], width * 0.55, brow_color, wob=False)

    _draw_mouth(ink, p, frame, gaze, shift)
    if look.get("mustache"):
        ma, mb = 0.24 + shift, -0.4 + gaze * 0.15
        for side in (-1, 1):
            lobe = frame.ellipse(ma + side * 0.11, mb + 0.12, 0.13, 0.065, n=12)
            pen.shape(lobe, tuple(look["mustache"]), None)


def _draw_beard(ink, frame, fill, shift, gaze):
    outer = frame.ellipse(0, 0, 1.04, 1.04, n=20, start=196, sweep=152)
    inner = frame.ellipse(0.24 + shift, -0.33 + gaze * 0.15, 0.5, 0.2, n=14, start=0, sweep=180)
    ink.pen.shape(outer + inner, tuple(fill), ink.face, ink.width * 0.55, amp=0.4, seed=ink.seed + 26)


def _draw_mouth(ink, p, frame, gaze, shift):
    pen, look, width, color, seed = ink.pen, ink.look, ink.width, ink.face, ink.seed
    mouth, opening = p["mouth"], max(0.0, p.get("open", 0.0))
    if p["eyes"] == "wide" and mouth < -0.1:
        opening = max(opening, 0.45)  # gasp
    ma, mb = 0.24 + shift, -0.4 + gaze * 0.15
    half = 0.17 + 0.03 * opening
    left, right = frame.at(ma - half, mb + mouth * 0.06), frame.at(ma + half, mb + mouth * 0.06)
    inside = tuple(look.get("mouth_fill", MOUTH))
    if opening < 0.05:
        curve = quad(left, frame.at(ma, mb - mouth * 0.13), right, 8)
        pen.line(curve, width * 0.62, color, amp=0.3, seed=seed + 3, wob=False)
    elif mouth < -0.1:  # round "O" mouth: surprise, fear, shouting
        o = frame.ellipse(ma, mb - 0.03, 0.08 + 0.05 * opening, 0.07 + 0.13 * opening, n=16)
        pen.shape(o, inside, color, width * 0.55, amp=0.2)
    else:
        top = quad(left, frame.at(ma, mb - mouth * 0.1), right, 8)
        bottom = quad(right, frame.at(ma, mb - mouth * 0.12 - 0.08 - opening * 0.34), left, 8)
        pen.shape(top + bottom[1:], inside, color, width * 0.55, amp=0.2, seed=seed + 3)
        if opening > 0.35 and look.get("tongue", True) and inside != ink.skin:
            tongue = frame.ellipse(ma + 0.03, mb - mouth * 0.12 - 0.05 - opening * 0.24, 0.08, 0.045, n=10)
            pen.poly_fill(tongue, TONGUE)
