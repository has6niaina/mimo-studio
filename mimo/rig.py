"""Articulated stick figure: forward kinematics, pose blending, walk cycle, reach (IK) and drawing.

Conventions (local space, figure facing +x, y pointing down):

* angles are in radians; a limb angle of 0 hangs straight down, positive swings it forward;
* elbow bend (``e1``/``e2``) positive folds the forearm up and forward;
* knee bend (``k1``/``k2``) positive folds the shin backward, like a real knee;
* side ``1`` is the limb nearest the viewer, side ``2`` the far one.
"""

from __future__ import annotations

import math

from mimo.easing import lerp
from mimo.pen import circle

# Body proportions, in units of the figure size ``s``.
TORSO, NECK, HEAD_R = 1.00, 0.14, 0.30
UPPER_ARM, FOREARM = 0.46, 0.44
THIGH, SHIN = 0.54, 0.52

NEUTRAL = dict(
    lean=0.0,
    look=0.0,
    a1=0.18,
    e1=0.12,
    a2=-0.12,
    e2=0.10,
    h1=0.08,
    k1=0.04,
    h2=-0.08,
    k2=0.04,
    mouth=0.4,
    eyes="dot",
    squash=0.0,
)


def pose(**overrides) -> dict:
    """The neutral pose with some values replaced."""
    p = dict(NEUTRAL)
    p.update(overrides)
    return p


def blend(p: dict, q: dict, u: float) -> dict:
    """Interpolate two poses; non-numeric values (eyes) switch halfway."""
    out = {}
    for key in p:
        if isinstance(p[key], (int, float)) and isinstance(q.get(key), (int, float)):
            out[key] = lerp(p[key], q[key], u)
        else:
            out[key] = q[key] if u >= 0.5 else p[key]
    return out


def walk_pose(phase: float, base: dict | None = None, amp: float = 0.42) -> dict:
    """One instant of the walk cycle; ``phase`` advances by 2*pi every two steps."""
    p = dict(base or NEUTRAL)
    s = math.sin(phase)
    p.update(
        h1=amp * s,
        h2=-amp * s,
        k1=0.95 * max(0.0, math.cos(phase)) ** 2 + 0.05,
        k2=0.95 * max(0.0, -math.cos(phase)) ** 2 + 0.05,
        a1=-0.38 * s,
        a2=0.38 * s,
        e1=0.35,
        e2=0.35,
    )
    return p


def _direction(theta: float) -> tuple[float, float]:
    return (math.sin(theta), math.cos(theta))


def solve(p: dict, s: float, head_k: float = 1.0) -> dict:
    """Joint positions in local space: hip at the origin, y down, facing +x."""
    hip = (0.0, 0.0)
    up = (math.sin(p["lean"]), -math.cos(p["lean"]))
    torso = TORSO * (1 - 0.12 * p.get("squash", 0.0))
    neck = (hip[0] + up[0] * torso * s, hip[1] + up[1] * torso * s)
    shoulder = (hip[0] + up[0] * torso * 0.82 * s, hip[1] + up[1] * torso * 0.82 * s)
    head_dist = (NECK + HEAD_R * head_k) * s
    head = (neck[0] + up[0] * head_dist, neck[1] + up[1] * head_dist)
    joints = dict(hip=hip, neck=neck, shoulder=shoulder, head=head)
    lean = p["lean"]
    for side in ("1", "2"):
        arm, bend = p["a" + side] + lean, p["e" + side]
        d1 = _direction(arm)
        elbow = (shoulder[0] + d1[0] * UPPER_ARM * s, shoulder[1] + d1[1] * UPPER_ARM * s)
        d2 = _direction(arm + bend)
        hand = (elbow[0] + d2[0] * FOREARM * s, elbow[1] + d2[1] * FOREARM * s)
        joints["elbow" + side], joints["hand" + side] = elbow, hand
        thigh, knee_bend = p["h" + side], p["k" + side]
        d3 = _direction(thigh)
        knee = (hip[0] + d3[0] * THIGH * s, hip[1] + d3[1] * THIGH * s)
        d4 = _direction(thigh - knee_bend)
        foot = (knee[0] + d4[0] * SHIN * s, knee[1] + d4[1] * SHIN * s)
        joints["knee" + side], joints["foot" + side] = knee, foot
    return joints


def place(p: dict, s: float, x: float, ground: float, facing: int = 1, head_k: float = 1.0) -> dict:
    """World joint positions, with the lowest foot resting on ``ground`` (a y coordinate)."""
    joints = solve(p, s, head_k)
    lowest = max(joints["foot1"][1], joints["foot2"][1])
    return {k: (x + facing * v[0], ground - lowest + v[1]) for k, v in joints.items()}


def draw(pen, p, s, x, ground, facing=1, width=6, color=(20, 20, 20), seed=0, fill_head=None, look=None):
    """Draw the figure and return its world joints.

    ``look`` describes the costume: head_k (head size), curl, hat, hair, shirt, tunic, spots,
    shoes and brows. Colours are RGB tuples.
    """
    look = look or {}
    head_k = look.get("head_k", 1.0)
    joints = place(p, s, x, ground, facing, head_k)
    r = HEAD_R * s * head_k
    hx, hy = joints["head"]

    # Legs, then shoes.
    for side in ("2", "1"):
        pen.line([joints["hip"], joints["knee" + side], joints["foot" + side]], width, color, amp=1.0, seed=seed + 6)
        if look.get("shoes"):
            fx, fy = joints["foot" + side]
            toe = [(fx - facing * s * 0.03, fy - width * 0.4), (fx + facing * s * 0.13, fy - width * 0.4)]
            pen.line(toe, width * 2.3, look["shoes"], wob=False)

    # Torso and clothes. (ux, uy) points up the spine, (nx, ny) across it.
    hip, neck, shoulder = joints["hip"], joints["neck"], joints["shoulder"]
    vx, vy = neck[0] - hip[0], neck[1] - hip[1]
    spine = math.hypot(vx, vy) or 1.0
    nx, ny = -vy / spine, vx / spine
    ux, uy = vx / spine, vy / spine
    pen.line([hip, neck], width, color, seed=seed + 4)
    if look.get("shirt"):
        _draw_shirt(pen, look["shirt"], shoulder, hip, nx, ny, ux, uy, s, width, color, seed)
    if look.get("tunic"):
        _draw_tunic(pen, look, shoulder, neck, hip, nx, ny, ux, uy, s, width, color, seed)

    # Arms.
    for side in ("2", "1"):
        limb = [joints["shoulder"], joints["elbow" + side], joints["hand" + side]]
        pen.line(limb, width, color, amp=1.0, seed=seed + 5)

    # Head and what sits on it.
    if fill_head:
        pen.dot(hx, hy, r, fill_head)
    pen.line(circle(hx, hy, r, n=36), width, color, amp=1.2, seed=seed + 1)
    if look.get("hat"):
        _draw_hat(pen, look["hat"], hx, hy, r, width, color, seed)
    elif look.get("hair"):
        for i in range(10):
            a = math.radians(-160 + i * 15.5)
            reach_k = 1.35 + 0.18 * math.sin(i * 2.3)
            root = (hx + math.cos(a) * r * 0.9, hy + math.sin(a) * r * 0.9)
            tip = (hx + math.cos(a + 0.12) * r * reach_k, hy + math.sin(a + 0.12) * r * reach_k)
            pen.line([root, tip], width * 0.9, color, amp=0.3, seed=seed + 9 + i)
    elif look.get("curl", True):
        cx, cy = hx + facing * r * 0.15, hy - r * 0.98
        curl = [(cx - facing * r * 0.10, cy + r * 0.05), (cx, cy - r * 0.22)]
        curl += [
            (cx + facing * (r * 0.16 + math.cos(a) * r * 0.16), cy - r * 0.22 + math.sin(a) * r * 0.16)
            for a in [math.pi + i * 0.42 for i in range(12)]
        ]
        pen.line(curl, width * 0.8, color, amp=0.4, seed=seed + 2)

    _draw_face(pen, p, look, hx, hy, r, facing, width, color, seed)
    return joints


def _draw_shirt(pen, fill, shoulder, hip, nx, ny, ux, uy, s, width, color, seed):
    top, bottom = s * 0.27, s * 0.21
    poly = [
        (shoulder[0] + nx * top + ux * s * 0.04, shoulder[1] + ny * top + uy * s * 0.04),
        (shoulder[0] - nx * top + ux * s * 0.04, shoulder[1] - ny * top + uy * s * 0.04),
        (hip[0] - nx * bottom - ux * s * 0.06, hip[1] - ny * bottom - uy * s * 0.06),
        (hip[0] + nx * bottom - ux * s * 0.06, hip[1] + ny * bottom - uy * s * 0.06),
    ]
    pen.poly_fill(poly, fill)
    pen.line(poly + [poly[0]], width * 0.8, color, amp=0.8, seed=seed + 7)


def _draw_tunic(pen, look, shoulder, neck, hip, nx, ny, ux, uy, s, width, color, seed):
    top, bottom = s * 0.24, s * 0.27
    top_left = (shoulder[0] + nx * top, shoulder[1] + ny * top)
    top_right = (neck[0] - nx * top * 0.3, neck[1] - ny * top * 0.3)
    hem = []
    for i in range(7):
        across = (-1 + 2 * i / 6) * bottom
        down = s * (0.30 if i % 2 == 0 else 0.22)  # zig-zag hem
        hem.append((hip[0] - nx * across - ux * down, hip[1] - ny * across - uy * down))
    poly = [top_left, top_right, (shoulder[0] - nx * top, shoulder[1] - ny * top)] + hem[::-1]
    pen.poly_fill(poly, look["tunic"])
    spots = ((0.3, 0.5), (-0.4, 0.2), (0.1, -0.2), (-0.5, -0.45), (0.55, -0.1), (-0.1, 0.65))
    for a, b in spots:
        cx = hip[0] + ux * s * (0.3 + b * 0.35) + nx * s * a * 0.13
        cy = hip[1] + uy * s * (0.3 + b * 0.35) + ny * s * a * 0.13
        pen.dot(cx, cy, s * 0.028, look.get("spots", (90, 55, 25)))
    pen.line(poly + [poly[0]], width * 0.8, color, amp=0.8, seed=seed + 7)


def _draw_hat(pen, fill, hx, hy, r, width, color, seed):
    dome = circle(hx, hy - r * 0.22, r * 1.05, start=180, sweep=180, n=20, ry=r * 0.9)
    pen.poly_fill(dome, fill)
    pen.line(dome + [dome[0]], width * 0.8, color, amp=0.6, seed=seed + 8)
    pen.line([(hx - r * 1.08, hy - r * 0.18), (hx + r * 1.08, hy - r * 0.18)], width * 2.2, fill, wob=False)
    pen.line([(hx - r * 1.08, hy - r * 0.08), (hx + r * 1.08, hy - r * 0.08)], width * 0.7, color, wob=False)
    pen.dot(hx, hy - r * 1.18, r * 0.16, fill)  # pompom


def _draw_face(pen, p, look, hx, hy, r, facing, width, color, seed):
    """Eyes, brows and mouth, turned toward ``facing`` and raised by ``look``."""
    gaze = p["look"]
    ex, ey = hx + facing * r * 0.30, hy - r * 0.10 - gaze * r * 0.35
    if p["eyes"] == "closed":
        for dx in (-0.26, 0.10):
            x = ex + facing * dx * r
            pen.line([(x - r * 0.08, ey), (x + r * 0.08, ey)], width * 0.7, color, wob=False)
    else:
        eye_r = r * (0.11 if p["eyes"] == "wide" else 0.075)
        for dx in (-0.26, 0.10):
            pen.dot(ex + facing * dx * r, ey, eye_r, color)

    mouth = p["mouth"]
    if look.get("brows"):
        lift = r * 0.09 * max(0.0, min(1.0, -mouth))  # only worried faces bend the brows
        for dx in (-0.26, 0.10):
            inner = 1 if dx < -0.08 else -1  # direction (in facing units) toward the face centre
            bx = ex + facing * dx * r
            inner_end = (bx + facing * inner * r * 0.1, ey - r * 0.24 - lift)
            outer_end = (bx - facing * inner * r * 0.1, ey - r * 0.24 + lift * 0.4 - r * 0.03 * max(0.0, mouth))
            pen.line([outer_end, inner_end], width * 0.6, color, wob=False)

    mx, my = hx + facing * r * 0.25, hy + r * 0.38 - gaze * r * 0.25
    if p["eyes"] == "wide" and mouth < -0.1:  # gasp: open mouth
        pen.line(circle(mx, my + r * 0.04, r * 0.11, n=18, ry=r * 0.15), width * 0.65, color, amp=0.2, wob=False)
    else:
        curve = [
            (mx - r * 0.18, my - mouth * r * 0.06),
            (mx, my + mouth * r * 0.12),
            (mx + r * 0.18, my - mouth * r * 0.06),
        ]
        pen.line(curve, width * 0.65, color, amp=0.3, seed=seed + 3, wob=False)


def reach(p: dict, s: float, x: float, ground: float, facing: int, target, side: str = "1") -> dict:
    """A copy of pose ``p`` whose arm ``side`` reaches the world point ``target`` (two-bone IK)."""
    joints = place(p, s, x, ground, facing)
    sx, sy = joints["shoulder"]
    dx, dy = (target[0] - sx) * facing, target[1] - sy
    dist = min(math.hypot(dx, dy), (UPPER_ARM + FOREARM) * s * 0.995)
    upper, lower = UPPER_ARM * s, FOREARM * s
    cos_bend = (dist * dist - upper * upper - lower * lower) / (2 * upper * lower)
    bend = math.acos(max(-1.0, min(1.0, cos_bend)))
    base = math.atan2(dx, dy)  # angle from "straight down" toward the front
    offset = math.atan2(lower * math.sin(bend), upper + lower * math.cos(bend))
    q = dict(p)
    q["a" + side] = base - offset - p["lean"]
    q["e" + side] = bend
    return q
