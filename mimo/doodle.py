"""The "doodle" character style: a big round head, a small body coloured in with quick strokes, thin limbs that end
in loops, and marks around the head that show the emotion (bolts, rays, swirls ...).

It builds on the front view and the curved limbs of :mod:`mimo.cartoon`; :mod:`mimo.figure` calls these helpers when
a look has ``doodle``. Shapes are written in body units: across (to the screen right) and up from the hip.
"""

from __future__ import annotations

import math
import random

from mimo.cartoon import frontness, limb
from mimo.pen import circle
from mimo.shapes import clamp, mix, quad, unit

TOPS = ("scribble", "smock", "tee", "jacket")
HAIR = ("curly", "strands", "braid", "fringe", "topknot")
MARKS = ("bolts", "rays", "swirls", "steam", "questions", "shake", "heart")
PENCIL = (176, 176, 180)
TEAR = (96, 170, 240)
MOUTH = (222, 96, 92)
SCARF = (240, 176, 60)


class Body:
    """Maps (across, up) in figure units, from the hip, to world points."""

    def __init__(self, ink, joints, up, across):
        self.s, self.hip, self.up, self.across = ink.s, joints["hip"], up, across
        self.length = math.dist(joints["hip"], joints["neck"]) / ink.s

    def at(self, k, lift):
        a, u, s = self.across, self.up, self.s
        return (self.hip[0] + (a[0] * k + u[0] * lift) * s, self.hip[1] + (a[1] * k + u[1] * lift) * s)

    def all(self, pts):
        return [self.at(*q) for q in pts]


def _mirrored(side):
    """A closed outline from its right side, listed from the top to the bottom."""
    return side + [(-a, b) for a, b in reversed(side)]


def _outline(style: str, length: float):
    if style in ("scribble", "smock"):  # a bell
        side = quad((0.12, length), (0.25, length * 0.98), (0.29, length * 0.72), 6)
        side += quad((0.29, length * 0.72), (0.37, length * 0.3), (0.41, -0.14), 10)[1:]
        side += quad((0.41, -0.14), (0.40, -0.23), (0.0, -0.245), 10)[1:]
    elif style == "jacket":
        side = quad((0.15, length), (0.33, length * 0.95), (0.31, length * 0.45), 10) + [(0.32, -0.12), (0.0, -0.13)]
    else:
        side = quad((0.13, length), (0.29, length), (0.27, length * 0.5), 10) + [(0.29, -0.08), (0.0, -0.10)]
    return _mirrored(side)


def _hatch(shape, step: float, seed: int, angle: float = 62.0, start: float = 0.0, stop: float = 1.0):
    """One zigzag stroke that colours in a closed shape, like a felt pen moved to and fro."""
    rng = random.Random(seed)
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    offsets = [a * s - b * c for a, b in shape]
    low, high = min(offsets), max(offsets)
    path, n = [], max(2, int((high - low) / step))
    for i in range(n):
        u = (i + 0.5) / n
        if not start <= u <= stop:
            continue
        o, hits = low + (high - low) * u + rng.uniform(-0.2, 0.2) * step, []
        for p, q, op, oq in zip(shape, shape[1:] + shape[:1], offsets, offsets[1:] + offsets[:1]):
            if (op - o) * (oq - o) < 0:
                x = mix(p, q, (o - op) / (oq - op))
                hits.append(x[0] * c + x[1] * s)
        if len(hits) < 2 or max(hits) - min(hits) < 0.05:
            continue
        ends = (min(hits) + rng.uniform(0.0, 0.05), max(hits) - rng.uniform(0.0, 0.05))
        # Each stroke drifts a little to one side, so the white gaps are uneven.
        drift = (0.0, rng.uniform(0.1, 0.55) * step)
        for t, d in list(zip(ends, drift))[:: 1 if i % 2 else -1]:
            path.append(((o + d) * s + t * c, -(o + d) * c + t * s))
    return path


def _bag(ink, body, back: int):
    """A backpack with a rolled blanket, on the side ``back`` of the body."""
    pen, w, seed = ink.pen, ink.width, ink.seed
    top = body.length
    bag = [(0.14, top * 0.72), (0.46, top * 0.74), (0.52, top * 0.3), (0.47, -0.04), (0.16, -0.05)]
    pen.shape(body.all([(back * a, b) for a, b in bag]), ink.paper, ink.color, w * 0.85, amp=0.7, seed=seed + 41)
    pocket = [(0.35, top * 0.42), (0.50, top * 0.41), (0.485, 0.06), (0.35, 0.05)]
    pen.line(body.all([(back * a, b) for a, b in pocket]), w * 0.6, ink.color, amp=0.4, seed=seed + 42)
    roll = body.at(back * 0.36, top * 0.94)
    pen.shape(circle(*roll, ink.s * 0.17, n=22), ink.look.get("backpack") or ink.paper, ink.color, w * 0.85, amp=0.5)
    spiral = [(roll[0] + math.cos(i * 0.5) * ink.s * 0.12 * (1 - i / 26),
               roll[1] + math.sin(i * 0.5) * ink.s * 0.12 * (1 - i / 26)) for i in range(24)]  # fmt: skip
    pen.line(spiral, w * 0.55, ink.color, wob=False)


def draw_back(ink, joints, up, across):
    """What is behind the body."""
    if ink.look.get("backpack"):
        _bag(ink, Body(ink, joints, up, across), -ink.facing)


def draw_body(ink, joints, up, across):
    pen, look, w, seed = ink.pen, ink.look, ink.width, ink.seed
    body = Body(ink, joints, up, across)
    style, colour, top = look["top_style"], look.get("doodle_top"), body.length
    shape = _outline(style, top)
    line = body.all(shape)
    if style == "scribble":
        pen.poly_fill(line, ink.paper)
        path = body.all(_hatch(shape, 0.06, 5))
        pen.line(path, ink.s * 0.05, colour or (240, 80, 90), amp=0.5, seed=seed + 40)
    else:
        pen.poly_fill(line, colour or ink.paper)
        shade = body.all(_hatch(shape, 0.05, 8, 80, *((0.02, 0.24) if ink.facing > 0 else (0.76, 0.98))))
        if len(shade) > 1:
            pen.line(shade, w * 0.4, look.get("pencil", PENCIL), amp=0.5, seed=seed + 40)
    pen.line([*line, line[0], line[1]], w, ink.color, amp=0.8, seed=seed + 7)
    if style == "tee":
        pen.line(body.all(quad((-0.09, top), (0.0, top - 0.12), (0.09, top), 8)), w * 0.7, ink.color, wob=False)
    elif style == "jacket":
        pen.line(body.all([(0.0, top * 0.36), (0.005, -0.12)]), w * 0.75, ink.color, amp=0.4, seed=seed + 43)
        if look.get("tie"):
            tie = [(-0.045, top - 0.05), (0.045, top - 0.05), (0.03, top - 0.13), (0.075, top * 0.42), (0.0, top * 0.3),
                   (-0.075, top * 0.42), (-0.03, top - 0.13)]  # fmt: skip
            pen.shape(body.all(tie), look["tie"], ink.color, w * 0.6, amp=0.3, seed=seed + 44)
        for side in (-1, 1):
            lapel = [(0.12, top), (0.20, top * 0.80), (0.14, top * 0.72), (0.16, top * 0.64), (0.0, top * 0.36)]
            pen.line(body.all([(side * a, b) for a, b in lapel]), w * 0.75, ink.color, amp=0.4, seed=seed + 45)
    elif look.get("tie"):  # a scarf on a bell or a tee
        knot = body.all([(-0.1, top), (0.1, top), (0.05, top - 0.12), (0.09, top - 0.27), (0.0, top - 0.17),
                         (-0.09, top - 0.27), (-0.05, top - 0.12)])  # fmt: skip
        pen.shape(knot, look["tie"], ink.color, w * 0.6, amp=0.3, seed=seed + 44)


def draw_arm(ink, joints, side: str):
    """A thin arm that ends in a loop, with a short sleeve on a tee."""
    pen, w = ink.pen, ink.width
    root, elbow, hand = joints["shoulder" + side], joints["elbow" + side], joints["hand" + side]
    style = ink.look.get("top_style")
    if style == "jacket":  # wide sleeves
        path = limb(root, elbow, mix(elbow, hand, 0.9))
        pen.line(path, ink.s * 0.15, ink.color, amp=0.4, seed=ink.seed + 5)
        pen.line(path, ink.s * 0.15 - w * 1.7, ink.look.get("doodle_top") or ink.paper, amp=0.4, seed=ink.seed + 5)
    else:
        pen.taper(limb(root, elbow, hand), w * 1.05, w * 0.9, ink.color, amp=0.6, seed=ink.seed + 5)
        if style == "tee":
            path = [mix(root, elbow, -0.1), mix(root, elbow, 0.45)]
            pen.line(path, ink.s * 0.19, ink.color, wob=False)
            pen.line(path, ink.s * 0.19 - w * 1.6, ink.look.get("doodle_top") or ink.paper, wob=False)
    d = unit(hand[0] - elbow[0], hand[1] - elbow[1])
    _loop(ink, hand, d, 0.17, 0.052)


def _loop(ink, start, d, length: float, half: float):
    """A small closed loop that continues a line in the direction ``d``: a hand or a foot."""
    s, n = ink.s, (-d[1], d[0])
    k = ink.look.get("hand_k", 1.0)
    length, half = length * s * k, half * s * k
    pts = []
    for i in range(17):
        a = 2 * math.pi * i / 16
        x, y = length * (0.5 - 0.5 * math.cos(a)), half * math.sin(a) * (0.75 + 0.35 * (0.5 - 0.5 * math.cos(a)))
        pts.append((start[0] + d[0] * x + n[0] * y, start[1] + d[1] * x + n[1] * y))
    ink.pen.poly_fill(pts, ink.skin)
    ink.pen.line(pts, ink.width * 0.85, ink.color, wob=False)


def draw_foot(ink, foot, sole):
    fwd, up = sole
    lift = ink.s * 0.03
    start = (foot[0] - fwd[0] * ink.s * 0.03 + up[0] * lift, foot[1] - fwd[1] * ink.s * 0.03 + up[1] * lift)
    _loop(ink, start, unit(*fwd), 0.2, 0.045)


# ----------------------------------------------------------------------------- hair and hat


def _loops(ink, frame, centres, r: float, fill):
    """Scribbled curls: small overlapping ellipses."""
    for i, (a, b) in enumerate(centres):
        turn = i * 47
        pts = []
        for j in range(15):
            t = math.radians(turn + j * 27)
            pts.append(frame.at(a + r * math.cos(t), b + r * 0.62 * math.sin(t + 0.4)))
        ink.pen.line(pts, ink.width * 0.5, fill, wob=False)


def _strands(ink, frame, pairs, colour):
    for i, (a, b, c) in enumerate(pairs):
        ink.pen.line(quad(frame.at(*a), frame.at(*b), frame.at(*c), 7), ink.width * 0.55, colour, amp=0.4, seed=i + 50)


def hair_fill(ink):
    hair = ink.look.get("hair")
    return tuple(hair) if isinstance(hair, (list, tuple)) else ink.paper


def draw_back_hair(ink, frame, style):
    pen, w, colour, fill = ink.pen, ink.width, ink.color, hair_fill(ink)
    if style == "fringe":  # long and straight, on both sides of the face
        side = quad((0.0, 1.14), (1.02, 1.16), (1.12, 0.1), 12) + quad((1.12, 0.1), (1.1, -0.8), (1.2, -1.42), 8)[1:]
        side += quad((1.2, -1.42), (0.95, -1.62), (0.7, -1.44), 6)[1:] + [(0.0, -0.9)]
        pts = [frame.at(*q) for q in _mirrored(side)]
        pen.shape(pts, fill, colour, w, amp=0.8, seed=ink.seed + 21)
    elif style == "strands":  # a bob
        side = quad((0.0, 1.12), (1.0, 1.1), (1.13, 0.0), 12) + quad((1.13, 0.0), (1.13, -0.5), (1.25, -0.72), 6)[1:]
        side += quad((1.25, -0.72), (1.0, -0.86), (0.7, -0.66), 6)[1:] + [(0.0, -0.6)]
        pen.shape([frame.at(*q) for q in _mirrored(side)], fill, colour, w * 0.8, amp=0.8, seed=ink.seed + 21)
    elif style == "topknot":
        bun = frame.at(-0.62, 1.02)
        pen.shape(circle(*bun, frame.r * 0.40, n=22), fill, colour, w, amp=0.7, seed=ink.seed + 23)
        curl = [frame.at(-0.62 + 0.2 * math.cos(i * 0.5), 1.02 + 0.2 * math.sin(i * 0.5)) for i in range(9)]
        pen.line(curl, w * 0.6, colour, wob=False)
    elif style == "braid":
        for i in range(5):  # beads that hang behind the shoulder
            a, b, r = -1.08 - 0.09 * i, -0.15 - 0.27 * i, 0.21 - 0.02 * i
            bead = frame.ellipse(a, b, r, r * 0.8, n=14)
            pen.shape(bead, fill, colour, w * 0.7, amp=0.3, seed=ink.seed + 22 + i)
            pen.line([frame.at(a - r * 0.5, b + r * 0.3), frame.at(a + r * 0.4, b - r * 0.4)], w * 0.45, colour)
        end = frame.at(-1.52, -1.5)
        for da in (-0.14, 0.0, 0.14):
            pen.line([frame.at(-1.47, -1.32), (end[0] + da * frame.r, end[1])], w * 0.55, colour, wob=False)
    elif style == "curly":
        around = [math.radians(a) for a in range(38, 205, 12)]
        pen.poly_fill([frame.at(1.16 * math.cos(a), 0.1 + 1.13 * math.sin(a)) for a in around], fill)
        _loops(ink, frame, [(1.13 * math.cos(a), 0.1 + 1.12 * math.sin(a)) for a in around], 0.17, colour)


def draw_front_hair(ink, frame, style, has_hat: bool):
    pen, w, colour, fill, look = ink.pen, ink.width, ink.color, hair_fill(ink), ink.look
    sketch = tuple(look.get("strand") or colour)
    if style == "curly":
        if has_hat:
            return
        cap = frame.ellipse(-0.05, 0.05, 1.08, 1.06, n=22, start=25, sweep=165)
        cap += [frame.at(*q) for q in ((-0.86, 0.2), (-0.5, 0.52), (0.1, 0.62), (0.6, 0.55))]
        pen.poly_fill(cap, fill)
        rng, spots = random.Random(4), []
        for ring, n in ((1.0, 13), (0.84, 11), (0.68, 7)):
            for i in range(n):
                a = math.radians(28 + (158 * i / (n - 1)) + rng.uniform(-4, 4))
                spots.append((-0.04 + ring * math.cos(a), 0.06 + ring * math.sin(a) * 1.02))
        _loops(ink, frame, [q for q in spots if q[1] > 0.42 or q[0] < -0.6], 0.17, sketch)
    elif style in ("strands", "braid", "fringe", "topknot"):
        fringe = {
            "strands": [
                (-1.0, -0.35),
                (-0.82, 0.28),
                (-0.35, 0.46),
                (0.2, 0.5),
                (0.66, 0.4),
                (0.93, 0.1),
                (1.04, -0.3),
            ],
            "braid": [(-1.03, -0.2), (-0.72, 0.3), (-0.2, 0.62), (0.35, 0.62), (0.8, 0.36), (1.0, 0.12)],
            "fringe": [(-0.98, -0.5), (-0.84, 0.32), (-0.3, 0.5), (0.3, 0.5), (0.84, 0.32), (0.98, -0.5)],
            "topknot": [(-1.0, -0.12), (-0.78, 0.36), (-0.25, 0.62), (0.4, 0.55), (0.85, 0.5), (1.02, 0.15)],
        }[style]
        cap = frame.ellipse(0, 0.02, 1.05, 1.06, n=24, start=5, sweep=180)
        pen.shape(cap + [frame.at(*q) for q in fringe], fill, colour, w * 0.85, amp=0.6, seed=ink.seed + 25)
        if style in ("strands", "braid"):  # combed pencil strokes from the crown to the fringe
            tips = [(-0.9, 0.1), (-0.72, 0.34), (-0.5, 0.45), (-0.26, 0.54), (0.0, 0.6), (0.26, 0.58), (0.5, 0.5),
                    (0.74, 0.42), (0.92, 0.2)]  # fmt: skip
            _strands(ink, frame, [((0.05 + a * 0.12, 1.0), (a * 0.75, 0.88), (a, b)) for a, b in tips], sketch)
        else:
            tips = [(-0.36, 0.55), (0.02, 0.57), (0.4, 0.55)]
            _strands(ink, frame, [((a + 0.07, 0.86), (a + 0.1, 0.7), (a - 0.03, b)) for a, b in tips], sketch)


def draw_sunhat(ink, frame, fill):
    """A wide straw hat, shaded with pencil."""
    pen, w, colour = ink.pen, ink.width, ink.color
    dome = frame.ellipse(-0.05, 0.6, 0.86, 0.72, n=20, start=0, sweep=180)
    pen.shape(dome, fill, colour, w * 0.85, amp=0.6, seed=ink.seed + 8)
    brim = quad(frame.at(-1.55, 0.18), frame.at(-0.9, 0.92), frame.at(0.1, 0.74), 12)
    brim += quad(frame.at(0.1, 0.74), frame.at(1.1, 0.78), frame.at(1.5, 0.34), 10)[1:]
    brim += quad(frame.at(1.5, 0.34), frame.at(0.2, 0.52), frame.at(-1.55, 0.18), 14)[1:]
    pen.shape(brim, fill, colour, w * 0.85, amp=0.5, seed=ink.seed + 16)
    pen.line(quad(frame.at(-0.86, 0.76), frame.at(-0.05, 0.98), frame.at(0.76, 0.8), 10), w * 0.6, colour, wob=False)
    for i in range(8):
        a = -1.2 + i * 0.13
        pen.line([frame.at(a, 0.44 + i * 0.022), frame.at(a + 0.1, 0.62 + i * 0.02)], w * 0.4, PENCIL, wob=False)


# ----------------------------------------------------------------------------- face


def draw_face(ink, p, frame):
    """Dots for eyes and a short line for the mouth; anger, fear and joy change the shapes, not the size."""
    pen, look, w, colour = ink.pen, ink.look, ink.width, ink.face
    mouth, style, brow = p["mouth"], p["eyes"], p.get("brow", 0.0)
    gaze = clamp(p["look"], -0.9, 0.9)
    shift = 0.22 * p.get("turn", 0.0) + 0.14 + 0.16 * (1 - frontness(p))
    eye_b, gap = 0.1 + gaze * 0.2, 0.27
    eyes = (shift - gap, shift + gap)
    oval = look.get("oval_eyes")
    line = min(w, frame.r * 0.075)

    if look.get("blush"):
        for side, a in zip((-1, 1), eyes):
            spiral = []
            for i in range(20):
                k = 1 - i / 34
                t = i * 0.62
                spiral.append(frame.at(a + side * 0.14 + 0.13 * k * math.cos(t), eye_b - 0.27 + 0.06 * k * math.sin(t)))
            pen.line(spiral, line * 0.55, tuple(look["blush"]), wob=False)
    for side, a in zip((-1, 1), eyes):
        if brow < -0.6 and style == "dot":  # angry: \ /
            pen.line([frame.at(a + side * 0.09, eye_b + 0.09), frame.at(a - side * 0.09, eye_b - 0.05)], line, colour)
        elif style in ("closed", "blink"):
            bend = 0.12 if style == "closed" and mouth > 0.3 else -0.08  # laughing, or shut
            arc = quad(frame.at(a - 0.1, eye_b), frame.at(a, eye_b + 2 * bend), frame.at(a + 0.1, eye_b), 8)
            pen.line(arc, line, colour, wob=False)
        else:
            ra, rb = (0.062, 0.115) if oval else (0.072, 0.076)
            k = 1.35 if style == "wide" else 1.0
            pen.poly_fill(frame.ellipse(a, eye_b, ra * k, rb * k, n=16), colour)
        if look.get("lashes") and style not in ("closed", "blink") and brow >= -0.6:
            for up in (0.0, 0.07):
                ends = frame.at(a + side * 0.05, eye_b + 0.03 + up * 0.5), frame.at(a + side * 0.16, eye_b + 0.05 + up)
                pen.line(list(ends), line * 0.55, colour, wob=False)
        if p.get("tears", 0.0) > 0.3:
            drop = [frame.at(a + side * 0.06, eye_b - 0.1)]
            drop += frame.ellipse(a + side * 0.06, eye_b - 0.33, 0.07, 0.1, n=10, start=30, sweep=300)
            pen.shape(drop, TEAR, colour, line * 0.5, amp=0.1)
        worry = max(brow, 0.7 * (style == "wide"), 0.6 * (mouth < -0.6))
        if worry > 0.3 and style != "blink":
            ends = frame.at(a + side * 0.14, eye_b + 0.2), frame.at(a - side * 0.06, eye_b + 0.2 + 0.12 * worry)
            pen.line(list(ends), line * 0.85, colour, wob=False)
    if look.get("glasses"):
        rims = tuple(look["glasses"]) if isinstance(look["glasses"], (list, tuple)) else colour
        for a in eyes:
            pen.line(frame.ellipse(a, eye_b, 0.2, 0.2, n=20), line * 0.75, rims, wob=False)
        pen.line([frame.at(eyes[0] + 0.2, eye_b), frame.at(eyes[1] - 0.2, eye_b)], line * 0.75, rims, wob=False)
    _mouth(ink, p, frame, shift, -0.34 + gaze * 0.12, line)
    if look.get("mustache"):
        for side in (-1, 1):
            curl = quad(frame.at(shift, eye_b - 0.26), frame.at(shift + side * 0.2, eye_b - 0.2),
                        frame.at(shift + side * 0.34, eye_b - 0.42), 8)  # fmt: skip
            back = quad(curl[-1], frame.at(shift + side * 0.16, eye_b - 0.44), curl[0], 8)
            pen.shape(curl + back, tuple(look["mustache"]), colour, line * 0.7, amp=0.1)


def _mouth(ink, p, frame, a, b, line):
    pen, colour = ink.pen, ink.face
    mouth, opening = p["mouth"], max(0.0, p.get("open", 0.0))
    if p["eyes"] == "wide" and mouth < -0.1:
        opening = max(opening, 0.55)
    inside = tuple(ink.look.get("mouth_fill", MOUTH))
    if opening < 0.05:
        half = 0.13 + 0.07 * max(0.0, mouth)
        ends = b + 0.06 * mouth
        curve = quad(frame.at(a - half, ends), frame.at(a, b - 0.2 * mouth), frame.at(a + half, ends), 10)
        pen.line(curve, line, colour, wob=False)
    elif mouth < -0.1:  # a bean that droops
        half, high = 0.13 + 0.08 * opening, 0.10 + 0.22 * opening
        low = b - high * 0.5
        pts = quad(frame.at(a - half, low), frame.at(a, b + high * 1.3), frame.at(a + half, low), 14)
        pts += quad(frame.at(a + half, low), frame.at(a, low + high * 0.55), frame.at(a - half, low), 10)[1:]
        pen.shape(pts, inside, colour, line * 0.9, amp=0.1)
    else:  # a D on its back
        half, deep = 0.17 + 0.09 * max(0.0, mouth), 0.12 + 0.42 * opening
        top = b + 0.06
        pts = quad(frame.at(a - half, top), frame.at(a, top - 0.05), frame.at(a + half, top), 10)
        pts += quad(frame.at(a + half, top), frame.at(a, top - 1.7 * deep), frame.at(a - half, top), 14)[1:]
        pen.shape(pts, inside, colour, line * 0.9, amp=0.1)


# ----------------------------------------------------------------------------- marks around the head


def draw_marks(ink, kind: str, frame, joints):
    """Comic marks that show the emotion of a pose; they tremble with the line."""
    pen, w, colour, r = ink.pen, ink.width * 0.85, ink.color, frame.r
    rng = random.Random(int(pen.boil * 7) + 1)
    look = ink.look
    clear = 0.75 if look.get("hat") else 0.28 if look.get("hair") else 0.0  # stay above the hair

    def spot(angle, k):
        """A point around the head: 90 is above it."""
        t = math.radians(angle)
        k += clear * (math.sin(t) if kind != "shake" else 0.4)
        return (frame.cx + math.cos(t) * r * k, frame.cy - math.sin(t) * r * k)

    def around(angle, k, pts, size):
        x, y = spot(angle, k + rng.uniform(-0.03, 0.03))
        return [(x + a * r * size, y - b * r * size) for a, b in pts]

    if kind == "rays":
        for angle in (30, 58, 90, 122, 150):
            pen.line([spot(angle, 1.3), spot(angle, 1.62 + rng.uniform(-0.05, 0.05))], w, colour, wob=False)
    elif kind == "bolts":
        for angle, side in ((38, 1), (128, -1), (156, -1)):
            zig = [(0.1 * side, 0.32), (-0.12, 0.04), (0.12, 0.02), (-0.08 * side, -0.32)]
            pen.line(around(angle, 1.45, zig, 0.95), w, colour, wob=False)
    elif kind == "swirls":
        for angle in (52, 92, 134):
            curl = [(0.05 * i - 0.28 + 0.13 * math.cos(i * 0.9), 0.15 * math.sin(i * 0.9)) for i in range(13)]
            pen.line(around(angle, 1.42, curl, 0.7), w * 0.9, colour, wob=False)
    elif kind == "questions":
        for angle, size in ((48, 0.75), (90, 0.95), (132, 0.75)):
            hook = [(-0.15, 0.2), (-0.08, 0.35), (0.09, 0.36), (0.17, 0.2), (0.04, 0.03), (0.0, -0.12)]
            pen.line(around(angle, 1.45, hook, size), w, colour, wob=False)
            x, y = around(angle, 1.45, [(0.0, -0.3)], size)[0]
            pen.dot(x, y, w * 0.75, colour)
    elif kind == "steam":
        for angle in (48, 90, 132):
            puff = []
            for start, cx, cy in ((200, -0.16, 0.08), (110, 0.0, 0.25), (20, 0.16, 0.08)):
                puff += [(cx + 0.14 * math.cos(math.radians(start - 25 * i)),
                          cy + 0.14 * math.sin(math.radians(start - 25 * i))) for i in range(8)]  # fmt: skip
            pts = around(angle, 1.38, [(-0.05, -0.28), (-0.06, -0.05), *puff, (0.06, -0.05), (0.05, -0.28)], 0.95)
            pen.shape(pts, ink.paper, colour, w * 0.85, amp=0.1)
    elif kind == "shake":
        for side in (-1, 1):
            for i in range(3):
                x = frame.cx + side * r * (1.16 + 0.4 * clear + 0.13 * i)
                y = frame.cy - r * (0.5 - 0.12 * i) + rng.uniform(-4, 4)
                pen.line(
                    quad((x, y - r * 0.2), (x + side * r * 0.07, y), (x, y + r * 0.2), 5), w * 0.8, colour, wob=False
                )
    elif kind == "heart":  # held in front of the body
        a, b = joints["hand1"], joints["hand2"]
        cx, cy, size = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, ink.s * 0.021
        pts = []
        for i in range(30):
            t = 2 * math.pi * i / 30
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            pts.append((cx + 16 * math.sin(t) ** 3 * size, cy - y * size))
        pen.shape(pts, (240, 84, 96), colour, ink.width * 0.9, amp=0.5)
