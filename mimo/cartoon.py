"""The "cartoon" character style: seen from the front, curved limbs, real hands and a big bold face.

:mod:`mimo.figure` calls these helpers when a look has ``cartoon``, ``hands: "fingers"``, the
``barrel`` top or the ``messy`` hair. Poses choose the hand shape with ``hand1`` and ``hand2``.
"""

from __future__ import annotations

import math

from mimo.shapes import clamp, mix, quad, unit

TEAR = (96, 170, 240)
WHITE = (255, 255, 255)
HAND_SIZE = 0.40  # wrist to fingertips, in figure units

# Hands in hand units: (across, along); across points to the thumb, along from the wrist to the fingertips.
PALM = ((-0.11, 0.04), (-0.22, 0.34), (-0.19, 0.50), (0.15, 0.52), (0.17, 0.32), (0.10, 0.04))
# Each finger is (base, tip); the last one is the thumb.
HAND_SHAPES = {
    "open": (
        ((-0.17, 0.42), (-0.33, 0.70)),
        ((-0.09, 0.48), (-0.18, 0.86)),
        ((0.02, 0.50), (-0.01, 0.94)),
        ((0.12, 0.48), (0.16, 0.92)),
        ((0.12, 0.26), (0.42, 0.50)),
    ),
    "relaxed": (
        ((-0.16, 0.42), (-0.18, 0.62)),
        ((-0.07, 0.46), (-0.07, 0.72)),
        ((0.03, 0.46), (0.04, 0.74)),
        ((0.12, 0.44), (0.14, 0.69)),
        ((0.12, 0.24), (0.27, 0.46)),
    ),
    "point": (
        ((-0.15, 0.40), (-0.15, 0.50)),
        ((-0.06, 0.44), (-0.06, 0.55)),
        ((0.03, 0.44), (0.03, 0.56)),
        ((0.12, 0.44), (0.13, 0.96)),
        ((0.12, 0.24), (0.27, 0.42)),
    ),
    "fist": (
        ((-0.15, 0.38), (-0.15, 0.50)),
        ((-0.05, 0.42), (-0.05, 0.54)),
        ((0.05, 0.42), (0.05, 0.54)),
        ((0.14, 0.40), (0.14, 0.51)),
        ((0.16, 0.24), (0.00, 0.33)),
    ),
}


def frontness(p) -> float:
    """1 when the figure stands facing the viewer, 0 when its legs work sideways (walking, sitting ...)."""
    bend = max(abs(p["h1"]), abs(p["h2"]), 0.5 * p["k1"], 0.5 * p["k2"])
    return min(1 - p.get("stride", 0.0), clamp(1 - (bend - 0.2) / 0.25))


def limb(root, joint, end):
    """A limb as one soft curve through its joint, instead of a sharp elbow or knee."""
    bend = quad(mix(root, joint, 0.55), joint, mix(joint, end, 0.45), 10)
    return [root, *bend, end]


# ----------------------------------------------------------------------------- hands and body


def draw_hand(ink, p, joints, side: str):
    """A hand with four fingers and a thumb, in the shape the pose asks for."""
    pen, s, facing = ink.pen, ink.s, ink.facing
    elbow, hand, neck = joints["elbow" + side], joints["hand" + side], joints["neck"]
    shape = p.get("hand" + side, "relaxed")
    d = unit(hand[0] - elbow[0], hand[1] - elbow[1])
    normal = (d[1], -d[0])
    # The thumb points up or to the head on a raised arm, and forward on a hanging one. The wrist turns
    # smoothly between the two, so the hand never flips from one frame to the next.
    raised = clamp((hand[0] - neck[0]) / (0.2 * s), -1.0, 1.0)
    hanging = clamp((d[1] - 0.35) / 0.4)
    twist = raised * (1 - hanging) + facing * hanging
    size = HAND_SIZE * s * ink.look.get("hand_k", 1.0)

    def at(a, b):
        b -= 0.12  # the palm covers the end of the forearm
        return (
            hand[0] + (normal[0] * a * twist + d[0] * b) * size,
            hand[1] + (normal[1] * a * twist + d[1] * b) * size,
        )

    palm = [at(*q) for q in PALM]
    line_w, finger_w = ink.width * 0.72, size * 0.125
    fingers = [(at(*base), at(*tip)) for base, tip in HAND_SHAPES[shape]]
    thumb = fingers.pop() if shape == "fist" else None
    # One outline around the whole hand: everything in the line colour, then again, thinner, in the skin colour.
    pen.line([*palm, palm[0], palm[1]], line_w * 2 + size * 0.06, ink.color, wob=False)
    for base, tip in fingers:
        pen.line([base, tip], finger_w + line_w * 2, ink.color, wob=False)
    pen.poly_fill(palm, ink.skin)
    pen.line([*palm, palm[0], palm[1]], size * 0.06, ink.skin, wob=False)
    for base, tip in fingers:
        pen.line([base, tip], finger_w, ink.skin, wob=False)
    if thumb:  # folded over the fingers
        pen.line(list(thumb), finger_w + line_w * 2, ink.color, wob=False)
        pen.line(list(thumb), finger_w, ink.skin, wob=False)
    elif shape == "open":
        crease = quad(at(0.05, 0.34), at(-0.02, 0.27), at(-0.02, 0.18), 6)
        pen.line(crease, line_w * 0.8, ink.color, wob=False)


def draw_barrel(ink, joints, up, across):
    """A hollow, rounded body with an open collar."""
    pen, look, s, width = ink.pen, ink.look, ink.s, ink.width
    hip, neck = joints["hip"], joints["neck"]
    length = math.dist(hip, neck) / s

    def at(k, lift):
        return (hip[0] + (across[0] * k + up[0] * lift) * s, hip[1] + (across[1] * k + up[1] * lift) * s)

    top, waist, base = 0.13, 0.29, 0.165
    left = quad(at(-top, length), at(-waist, length * 0.5), at(-base, 0.05), 14)
    bottom = quad(at(-base + 0.02, 0.0), at(0, -0.035), at(base - 0.02, 0.0), 8)
    right = quad(at(base, 0.05), at(waist, length * 0.5), at(top, length), 14)
    outline = left + bottom + right
    pen.poly_fill(outline, look.get("barrel") or ink.skin)
    pen.line(outline, width, ink.color, amp=0.6, seed=ink.seed + 7)
    pen.line([neck, joints["head"]], width, ink.color, amp=0.3, seed=ink.seed + 4)


def draw_shadow(pen, x, ground, s, lift, color, half: float = 0.8):
    """A flat shadow on the ground, smaller when the character is in the air."""
    k = 1 / (1 + max(0.0, lift) / (0.8 * s))
    ra, rb = half * s * k, 0.06 * s * k
    pts = [(x + ra * math.cos(i * math.pi / 20), ground + rb * math.sin(i * math.pi / 20)) for i in range(40)]
    pen.poly_fill(pts, color)


def draw_messy_hair(ink, frame, fill):
    """Uneven tufts lying over the top of the head, like quick brush strokes."""
    count = 13
    cap = frame.ellipse(0, 0, 1.03, 1.03, n=20, start=28, sweep=124)
    cap += [
        frame.at(-0.72, 0.70),
        frame.at(-0.35, 0.90),
        frame.at(0.0, 0.95),
        frame.at(0.38, 0.88),
        frame.at(0.74, 0.68),
    ]
    ink.pen.poly_fill(cap, fill)
    for i in range(count):
        turn = 24 + i * 132 / (count - 1)
        side = 1 if turn < 90 else -1  # tufts fall to both sides of the crown
        length = 0.27 + 0.07 * math.sin(i * 2.4)
        lift = 1.14 + 0.05 * math.cos(i * 3.1)
        a0, a1 = math.radians(turn + side * 9), math.radians(turn - side * length * 57)
        root, tip = (0.97 * math.cos(a0), 0.97 * math.sin(a0)), (lift * math.cos(a1), lift * math.sin(a1))
        dx, dy = unit(tip[0] - root[0], tip[1] - root[1])
        middle = mix(root, tip, 0.45)
        k = 0.075
        one = (middle[0] - dy * k, middle[1] + dx * k)
        two = (middle[0] + dy * k, middle[1] - dx * k)
        tuft = quad(root, one, tip, 6) + quad(tip, two, root, 6)
        pts = [frame.at(*q) for q in tuft]
        ink.pen.shape(pts, fill, fill, ink.width * 0.5, amp=0.2, seed=ink.seed + 30 + i)


# ----------------------------------------------------------------------------- face


def draw_face(ink, p, frame):
    """Dot eyes, high arched brows and a wide mouth, in the middle of the head."""
    pen, look, width, color = ink.pen, ink.look, ink.width, ink.face
    mouth, eye_style = p["mouth"], p["eyes"]
    gaze = clamp(p["look"], -0.9, 0.9)
    shift = 0.3 * p.get("turn", 0.0) + 0.24 * (1 - frontness(p))
    eye_b = 0.08 + gaze * 0.14
    eyes = (shift - 0.25, shift + 0.25)
    wide = eye_style == "wide"

    if look.get("blush"):
        for side, a in zip((-1, 1), eyes):
            pen.poly_fill(frame.ellipse(a + side * 0.2, eye_b - 0.24, 0.13, 0.07, n=14), tuple(look["blush"]))
    for side, a in zip((-1, 1), eyes):
        if eye_style in ("closed", "blink"):
            bend = 0.13 if eye_style == "closed" and mouth > 0.3 else -0.07  # laughing or shut
            pts = quad(frame.at(a - 0.12, eye_b), frame.at(a, eye_b + 2 * bend), frame.at(a + 0.12, eye_b), 8)
            pen.line(pts, width * 0.8, color, wob=False)
        else:
            r = 0.088 if wide else 0.078
            pen.poly_fill(frame.ellipse(a, eye_b, r, r, n=18), color)
        if wide:  # a small crease under each eye
            crease = [frame.at(a - side * 0.045, eye_b - 0.21), frame.at(a + side * 0.045, eye_b - 0.16)]
            pen.line(crease, width * 0.6, color, wob=False)
        if p.get("tears", 0.0) > 0.3:
            drop = [frame.at(a + side * 0.1, eye_b - 0.1)]
            drop += frame.ellipse(a + side * 0.1, eye_b - 0.34, 0.075, 0.1, n=10, start=30, sweep=300)
            pen.shape(drop, TEAR, None)
    if look.get("glasses"):
        rims = tuple(look["glasses"]) if isinstance(look["glasses"], (list, tuple)) else color
        for a in eyes:
            pen.line(frame.ellipse(a, eye_b, 0.2, 0.2, n=20), width * 0.6, rims, wob=False)
        pen.line([frame.at(eyes[0] + 0.2, eye_b), frame.at(eyes[1] - 0.2, eye_b)], width * 0.6, rims, wob=False)
    if look.get("brows", True):
        _draw_brows(ink, p, frame, eyes, eye_b)
    _draw_mouth(ink, p, frame, shift, -0.46 + gaze * 0.08)


def _draw_brows(ink, p, frame, eyes, eye_b):
    mouth, brow = p["mouth"], p.get("brow", 0.0)
    worry = clamp(brow + 0.8 * max(0.0, -mouth) * (brow >= 0), -1.5, 1.2)
    base = eye_b + 0.36 + (0.14 if p["eyes"] == "wide" else 0.0) + 0.05 * max(0.0, mouth) + 0.08 * min(0.0, worry)
    arch = 0.13 if worry >= 0 else 0.02  # angry brows are straight
    for side, a in zip((-1, 1), eyes):
        inner = frame.at(a - side * 0.02, base + 0.10 * worry)
        outer = frame.at(a + side * 0.26, base - 0.06 - 0.05 * worry)
        peak = frame.at(a + side * 0.15, base + arch + 0.03 * worry)
        ink.pen.line(quad(outer, peak, inner, 8), ink.width * 0.75, ink.face, wob=False)


def _draw_mouth(ink, p, frame, a, b):
    pen, width, color = ink.pen, ink.width, ink.face
    mouth, opening = p["mouth"], max(0.0, p.get("open", 0.0))
    inside = tuple(ink.look.get("mouth_fill", color))
    if p["eyes"] == "wide" and mouth < -0.1:
        opening = max(opening, 0.35 + 0.65 * min(1.0, -mouth))  # a gasp, or a scream
    if opening < 0.05:
        half = 0.2 + 0.08 * abs(mouth)
        lift = 0.07 * mouth
        curve = quad(frame.at(a - half, b + lift), frame.at(a, b - 0.24 * mouth), frame.at(a + half, b + lift), 12)
        pen.line(curve, width * 0.8, color, wob=False)
        return
    if mouth < -0.1:  # a dome with drooping corners
        half, high = 0.20 + 0.17 * opening, 0.16 + 0.42 * opening
        low, top = b - high * 0.55, b + high * 0.45
        pts = quad(frame.at(a - half, low + 0.02), frame.at(a - half, top), frame.at(a, top), 10)
        pts += quad(frame.at(a, top), frame.at(a + half, top), frame.at(a + half, low + 0.02), 10)[1:]
        pts += quad(frame.at(a + half * 0.8, low), frame.at(a, low + high * 0.36), frame.at(a - half * 0.8, low), 12)
    else:  # a grin that opens downward
        half = 0.24 + 0.08 * max(0.0, mouth) - 0.05 * opening * (mouth < 0.5)
        top = b + 0.05 * mouth + 0.05
        pts = quad(frame.at(a - half, top), frame.at(a, top - 0.08 * mouth), frame.at(a + half, top), 10)
        deep = top - 0.10 - 0.34 * opening
        pts += quad(frame.at(a + half, top), frame.at(a + half * 0.95, deep), frame.at(a, deep), 10)[1:]
        pts += quad(frame.at(a, deep), frame.at(a - half * 0.95, deep), frame.at(a - half, top), 10)[1:]
    pen.shape(pts, inside, color, width * 0.7, amp=0.2, seed=ink.seed + 3)
