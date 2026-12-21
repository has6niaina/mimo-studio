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
    mouth=0.4,  # -1 sad ... 1 big smile
    open=0.0,  # mouth opening, 0 closed ... 1 wide open (talking, shouting)
    brow=0.0,  # -1 angry ... 1 worried or raised
    turn=0.0,  # head turn, -1 away from the facing side ... 1 toward it
    tilt=0.0,  # whole-body rotation in radians, positive falls forward
    tears=0.0,
    eyes="dot",  # "dot", "wide", "closed" or "blink"
    squash=0.0,
    marks="",  # signs around the head of a doodle: "bolts", "rays", "swirls" ... (see mimo.doodle)
    stride=0.0,  # 1 while walking or running: cartoon characters turn sideways
    hand1="relaxed",  # "relaxed", "open", "point" or "fist" (characters with fingers)
    hand2="relaxed",
)


def pose(**overrides) -> dict:
    """The neutral pose with some values replaced."""
    p = dict(NEUTRAL)
    p.update(overrides)
    return p


def blend(p: dict, q: dict, u: float) -> dict:
    """Interpolate two poses; non-numeric values (eyes, hands) switch halfway."""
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
        stride=1.0,
    )
    return p


def _direction(theta: float) -> tuple[float, float]:
    return (math.sin(theta), math.cos(theta))


def solve(p: dict, s: float, look: dict | None = None) -> dict:
    """Joint positions in local space: hip at the origin, y down, facing +x.

    ``look`` may set ``head_k`` (head size), ``torso_k``, ``neck_k``, ``arm_k`` and ``leg_k``
    (lengths), ``shoulder_w`` and ``hip_w`` (half-widths, in figure units, between the two shoulders
    or hips; 0 gives a classic stick figure) and ``arm_out`` (how far relaxed arms hang from the body).
    """
    look = look or {}
    head_k = look.get("head_k", 1.0)
    upper_arm, forearm = UPPER_ARM * look.get("arm_k", 1.0), FOREARM * look.get("arm_k", 1.0)
    thigh_len, shin_len = THIGH * look.get("leg_k", 1.0), SHIN * look.get("leg_k", 1.0)
    hip = (0.0, 0.0)
    up = (math.sin(p["lean"]), -math.cos(p["lean"]))
    torso = TORSO * look.get("torso_k", 1.0) * (1 - 0.12 * p.get("squash", 0.0))
    neck = (hip[0] + up[0] * torso * s, hip[1] + up[1] * torso * s)
    shoulder = (hip[0] + up[0] * torso * 0.82 * s, hip[1] + up[1] * torso * 0.82 * s)
    head_dist = (NECK * look.get("neck_k", 1.0) + HEAD_R * head_k) * s
    head = (neck[0] + up[0] * head_dist, neck[1] + up[1] * head_dist)
    joints = dict(hip=hip, neck=neck, shoulder=shoulder, head=head)
    lean = p["lean"]
    across = (math.cos(lean), math.sin(lean))  # forward, perpendicular to the spine
    for side, sign in (("1", 1), ("2", -1)):
        sw, hw = sign * look.get("shoulder_w", 0.0) * s, sign * look.get("hip_w", 0.0) * s
        root = (shoulder[0] + across[0] * sw, shoulder[1] + across[1] * sw)
        hip_root = (hip[0] + across[0] * hw, hip[1] + across[1] * hw)
        joints["shoulder" + side], joints["hip" + side] = root, hip_root
        arm, bend = p["a" + side] + lean, p["e" + side]
        if p.get("hand" + side) == "relaxed":  # hanging arms keep clear of a wide body
            hanging = max(0.0, 1 - abs(p["a" + side]) / 0.7) * (1 - p.get("stride", 0.0))
            arm += sign * look.get("arm_out", 0.0) * hanging
        d1 = _direction(arm)
        elbow = (root[0] + d1[0] * upper_arm * s, root[1] + d1[1] * upper_arm * s)
        d2 = _direction(arm + bend)
        hand = (elbow[0] + d2[0] * forearm * s, elbow[1] + d2[1] * forearm * s)
        joints["elbow" + side], joints["hand" + side] = elbow, hand
        thigh, knee_bend = p["h" + side], p["k" + side]
        d3 = _direction(thigh)
        knee = (hip_root[0] + d3[0] * thigh_len * s, hip_root[1] + d3[1] * thigh_len * s)
        d4 = _direction(thigh - knee_bend)
        foot = (knee[0] + d4[0] * shin_len * s, knee[1] + d4[1] * shin_len * s)
        joints["knee" + side], joints["foot" + side] = knee, foot
    tilt = p.get("tilt", 0.0)
    if tilt:
        c, si = math.cos(tilt), math.sin(tilt)
        joints = {k: (x * c - y * si, x * si + y * c) for k, (x, y) in joints.items()}
    return joints


def place(p: dict, s: float, x: float, ground: float, facing: int = 1, look: dict | None = None) -> dict:
    """World joint positions, with the lowest foot (or body part, when tilted) on ``ground``."""
    joints = solve(p, s, look)
    lowest = max(joints["foot1"][1], joints["foot2"][1])
    if abs(p.get("tilt", 0.0)) > 0.01:
        head_r = HEAD_R * s * (look or {}).get("head_k", 1.0)
        lowest = max(lowest, max(y for _, y in joints.values()), joints["head"][1] + head_r)
    return {k: (x + facing * v[0], ground - lowest + v[1]) for k, v in joints.items()}


def reach(p: dict, s: float, x: float, ground: float, facing: int, target, side: str = "1", look=None) -> dict:
    """A copy of pose ``p`` whose arm ``side`` reaches the world point ``target`` (two-bone IK)."""
    joints = place(p, s, x, ground, facing, look)
    sx, sy = joints["shoulder" + side]
    dx, dy = (target[0] - sx) * facing, target[1] - sy
    upper, lower = UPPER_ARM * s * (look or {}).get("arm_k", 1.0), FOREARM * s * (look or {}).get("arm_k", 1.0)
    dist = min(math.hypot(dx, dy), (upper + lower) * 0.995)
    cos_bend = (dist * dist - upper * upper - lower * lower) / (2 * upper * lower)
    bend = math.acos(max(-1.0, min(1.0, cos_bend)))
    base = math.atan2(dx, dy)  # angle from "straight down" toward the front
    offset = math.atan2(lower * math.sin(bend), upper + lower * math.cos(bend))
    q = dict(p)
    q["a" + side] = base - offset - p["lean"]
    q["e" + side] = bend
    q["hand" + side] = "open"
    return q
