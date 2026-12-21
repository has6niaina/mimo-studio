"""Articulated stick figure ('Mimo'): forward kinematics, poses, walk cycle, ground contact.

Angles in radians, figure facing +x. Limb angle 0 = hanging straight down,
positive = swings toward the front. Elbow bend positive = forearm folds up/forward.
Knee bend positive = shin folds backward (natural knee).
"""
import math

from .pen import circle, lerp

# proportions, in units of the figure scale s
TORSO, NECK, HEAD_R = 1.00, 0.14, 0.30
UARM, FARM = 0.46, 0.44
THIGH, SHIN = 0.54, 0.52

NEUTRAL = dict(lean=0.0, look=0.0, a1=0.18, e1=0.12, a2=-0.12, e2=0.10,
               h1=0.08, k1=0.04, h2=-0.08, k2=0.04, mouth=0.4, eyes="dot", squash=0.0)


def pose(**kw):
    p = dict(NEUTRAL)
    p.update(kw)
    return p


def blend(p, q, u):
    out = {}
    for k in p:
        if isinstance(p[k], (int, float)) and isinstance(q.get(k), (int, float)):
            out[k] = lerp(p[k], q[k], u)
        else:
            out[k] = q[k] if u >= 0.5 else p[k]
    return out


def walk_pose(phase, base=None, amp=0.42):
    b = dict(base or NEUTRAL)
    s = math.sin(phase)
    b.update(h1=amp * s, h2=-amp * s,
             k1=0.95 * max(0.0, math.cos(phase)) ** 2 + 0.05,
             k2=0.95 * max(0.0, -math.cos(phase)) ** 2 + 0.05,
             a1=-0.38 * s, a2=0.38 * s, e1=0.35, e2=0.35)
    return b


def _dir(theta):
    return (math.sin(theta), math.cos(theta))


def solve(p, s, hk=1.0):
    """Joint positions in local coords (hip at origin, y down, facing +x)."""
    hip = (0.0, 0.0)
    up = (math.sin(p["lean"]), -math.cos(p["lean"]))
    torso = TORSO * (1 - 0.12 * p.get("squash", 0.0))
    neck = (hip[0] + up[0] * torso * s, hip[1] + up[1] * torso * s)
    shoulder = (hip[0] + up[0] * torso * 0.82 * s, hip[1] + up[1] * torso * 0.82 * s)
    head = (neck[0] + up[0] * (NECK + HEAD_R * hk) * s, neck[1] + up[1] * (NECK + HEAD_R * hk) * s)
    J = dict(hip=hip, neck=neck, shoulder=shoulder, head=head)
    lean = p["lean"]
    for side in ("1", "2"):
        a, e = p["a" + side] + lean, p["e" + side]
        d1 = _dir(a)
        el = (shoulder[0] + d1[0] * UARM * s, shoulder[1] + d1[1] * UARM * s)
        d2 = _dir(a + e)
        ha = (el[0] + d2[0] * FARM * s, el[1] + d2[1] * FARM * s)
        J["elbow" + side], J["hand" + side] = el, ha
        h, k = p["h" + side], p["k" + side]
        d3 = _dir(h)
        kn = (hip[0] + d3[0] * THIGH * s, hip[1] + d3[1] * THIGH * s)
        d4 = _dir(h - k)
        ft = (kn[0] + d4[0] * SHIN * s, kn[1] + d4[1] * SHIN * s)
        J["knee" + side], J["foot" + side] = kn, ft
    return J


def place(p, s, x, ground, facing=1, hk=1.0):
    """World joints with the lowest foot resting on `ground` (y)."""
    J = solve(p, s, hk)
    low = max(J["foot1"][1], J["foot2"][1])
    return {k: (x + facing * v[0], ground - low + v[1]) for k, v in J.items()}


def draw(pen, p, s, x, ground, facing=1, width=6, color=(20, 20, 20), seed=0, fill_head=None, look=None):
    """look (costume): head_k, curl, hat, hair, shirt, tunic, shoes, brows, outline."""
    L = look or {}
    hk = L.get("head_k", 1.0)
    W = place(p, s, x, ground, facing, hk)
    r = HEAD_R * s * hk
    hx, hy = W["head"]
    # legs and shoes
    for side in ("2", "1"):
        pen.line([W["hip"], W["knee" + side], W["foot" + side]], width, color, amp=1.0, seed=seed + 6)
        if L.get("shoes"):
            fx, fy = W["foot" + side]
            pen.line([(fx - facing * s * 0.03, fy - width * 0.4), (fx + facing * s * 0.13, fy - width * 0.4)],
                     width * 2.3, L["shoes"], wob=False)
    # torso and clothes
    hip, neck, sh = W["hip"], W["neck"], W["shoulder"]
    vx, vy = neck[0] - hip[0], neck[1] - hip[1]
    vl = math.hypot(vx, vy) or 1.0
    nx, ny = -vy / vl, vx / vl
    ux, uy = vx / vl, vy / vl
    pen.line([hip, neck], width, color, seed=seed + 4)
    if L.get("shirt"):
        w1, w2 = s * 0.27, s * 0.21
        poly = [(sh[0] + nx * w1 + ux * s * 0.04, sh[1] + ny * w1 + uy * s * 0.04),
                (sh[0] - nx * w1 + ux * s * 0.04, sh[1] - ny * w1 + uy * s * 0.04),
                (hip[0] - nx * w2 - ux * s * 0.06, hip[1] - ny * w2 - uy * s * 0.06),
                (hip[0] + nx * w2 - ux * s * 0.06, hip[1] + ny * w2 - uy * s * 0.06)]
        pen.poly_fill(poly, L["shirt"])
        pen.line(poly + [poly[0]], width * 0.8, color, amp=0.8, seed=seed + 7)
    if L.get("tunic"):
        w1, w2 = s * 0.24, s * 0.27
        top_l = (sh[0] + nx * w1, sh[1] + ny * w1)
        top_r = (neck[0] - nx * w1 * 0.3, neck[1] - ny * w1 * 0.3)
        hem = []
        for i in range(7):
            u = i / 6
            off = (-1 + 2 * u) * w2
            down = s * (0.30 if i % 2 == 0 else 0.22)
            hem.append((hip[0] - nx * off - ux * down, hip[1] - ny * off - uy * down))
        poly = [top_l, top_r, (sh[0] - nx * w1, sh[1] - ny * w1)] + hem[::-1]
        pen.poly_fill(poly, L["tunic"])
        for k, (a_, b_) in enumerate(((0.3, 0.5), (-0.4, 0.2), (0.1, -0.2), (-0.5, -0.45), (0.55, -0.1), (-0.1, 0.65))):
            cx_ = hip[0] + ux * s * (0.3 + b_ * 0.35) + nx * s * a_ * 0.13
            cy_ = hip[1] + uy * s * (0.3 + b_ * 0.35) + ny * s * a_ * 0.13
            pen.dot(cx_, cy_, s * 0.028, L.get("spots", (90, 55, 25)))
        pen.line(poly + [poly[0]], width * 0.8, color, amp=0.8, seed=seed + 7)
    # arms
    for side in ("2", "1"):
        pen.line([W["shoulder"], W["elbow" + side], W["hand" + side]], width, color, amp=1.0, seed=seed + 5)
    # head
    if fill_head:
        pen.dot(hx, hy, r, fill_head)
    pen.line(circle(hx, hy, r, n=36), width, color, amp=1.2, seed=seed + 1)
    if L.get("hat"):
        hat = circle(hx, hy - r * 0.22, r * 1.05, start=180, sweep=180, n=20, ry=r * 0.9)
        pen.poly_fill(hat, L["hat"])
        pen.line(hat + [hat[0]], width * 0.8, color, amp=0.6, seed=seed + 8)
        pen.line([(hx - r * 1.08, hy - r * 0.18), (hx + r * 1.08, hy - r * 0.18)], width * 2.2, L["hat"], wob=False)
        pen.line([(hx - r * 1.08, hy - r * 0.08), (hx + r * 1.08, hy - r * 0.08)], width * 0.7, color, wob=False)
        pen.dot(hx, hy - r * 1.18, r * 0.16, L["hat"])
    elif L.get("hair"):
        for i in range(10):
            a = math.radians(-160 + i * 15.5)
            j = 1.35 + 0.18 * math.sin(i * 2.3)
            b0 = (hx + math.cos(a) * r * 0.9, hy + math.sin(a) * r * 0.9)
            b1 = (hx + math.cos(a + 0.12) * r * j, hy + math.sin(a + 0.12) * r * j)
            pen.line([b0, b1], width * 0.9, color, amp=0.3, seed=seed + 9 + i)
    elif L.get("curl", True):
        cx, cy = hx + facing * r * 0.15, hy - r * 0.98
        curl = [(cx - facing * r * 0.10, cy + r * 0.05), (cx, cy - r * 0.22)] + \
               [(cx + facing * (r * 0.16 + math.cos(a) * r * 0.16), cy - r * 0.22 + math.sin(a) * r * 0.16)
                for a in [math.pi + i * 0.42 for i in range(12)]]
        pen.line(curl, width * 0.8, color, amp=0.4, seed=seed + 2)
    # face (looks toward facing, raised by `look`)
    look = p["look"]
    ex, ey = hx + facing * r * 0.30, hy - r * 0.10 - look * r * 0.35
    if p["eyes"] == "closed":
        for dx in (-0.26, 0.10):
            pen.line([(ex + facing * dx * r - r * 0.08, ey), (ex + facing * dx * r + r * 0.08, ey)], width * 0.7, color, wob=False)
    else:
        er = r * (0.11 if p["eyes"] == "wide" else 0.075)
        for dx in (-0.26, 0.10):
            pen.dot(ex + facing * dx * r, ey, er, color)
    m = p["mouth"]
    if L.get("brows"):
        lift = r * 0.09 * max(0.0, min(1.0, -m))  # only worried faces bend the brows
        for dx in (-0.26, 0.10):
            inner = 1 if dx < -0.08 else -1  # direction (in facing units) toward the face centre
            bx = ex + facing * dx * r
            p_in = (bx + facing * inner * r * 0.1, ey - r * 0.24 - lift)
            p_out = (bx - facing * inner * r * 0.1, ey - r * 0.24 + lift * 0.4 - r * 0.03 * max(0.0, m))
            pen.line([p_out, p_in], width * 0.6, color, wob=False)
    mx, my = hx + facing * r * 0.25, hy + r * 0.38 - look * r * 0.25
    if p["eyes"] == "wide" and m < -0.1:
        pen.line(circle(mx, my + r * 0.04, r * 0.11, n=18, ry=r * 0.15), width * 0.65, color, amp=0.2, wob=False)
    else:
        mouth = [(mx - r * 0.18, my - m * r * 0.06), (mx, my + m * r * 0.12), (mx + r * 0.18, my - m * r * 0.06)]
        pen.line(mouth, width * 0.65, color, amp=0.3, seed=seed + 3, wob=False)
    return W


def reach(p, s, x, ground, facing, target, side="1"):
    """Return a copy of pose p whose arm `side` reaches world `target` (2-bone IK)."""
    W = place(p, s, x, ground, facing)
    sx, sy = W["shoulder"]
    dx, dy = (target[0] - sx) * facing, target[1] - sy
    d = min(math.hypot(dx, dy), (UARM + FARM) * s * 0.995)
    a1, a2 = UARM * s, FARM * s
    cos_e = (d * d - a1 * a1 - a2 * a2) / (2 * a1 * a2)
    e = math.acos(max(-1.0, min(1.0, cos_e)))
    base = math.atan2(dx, dy)  # angle from 'down' toward front
    k = math.atan2(a2 * math.sin(e), a1 + a2 * math.cos(e))
    q = dict(p)
    q["a" + side] = base - k - p["lean"]
    q["e" + side] = e
    return q
