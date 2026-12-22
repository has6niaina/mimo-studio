"""Particles (confetti, sparkles, dust ...) and emotes (the "!", "?" or heart above a character).

Everything is a pure function of the time since the effect started, with seeded randomness, so
any frame can be drawn on its own.
"""

from __future__ import annotations

import math
import random

from mimo.easing import clamp01, ease_back, ease_in
from mimo.pen import circle, rotate

PARTICLES = ("confetti", "sparkles", "dust", "hearts", "coins", "money", "dizzy", "alerts")
EMOTES = ("!", "?", "heart", "idea", "sweat", "anger", "zzz", "music", "dizzy")

# Default duration and particle count of each effect.
PARTICLE_DEFAULTS = dict(
    confetti=(2.2, 40),
    sparkles=(1.0, 8),
    dust=(0.6, 7),
    hearts=(1.6, 6),
    coins=(1.8, 10),
    money=(2.4, 12),
    dizzy=(1.6, 3),
    alerts=(3.0, 6),
)


def _heart(cx, cy, size, angle=0.0):
    pts = []
    for i in range(28):
        a = 2 * math.pi * i / 28
        x = 16 * math.sin(a) ** 3
        y = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
        pts.append((cx + x * size / 32, cy + y * size / 32))
    return rotate(pts, cx, cy, angle) if angle else pts


def _star(cx, cy, r, points=4, inner=0.38, angle=0.0):
    pts = []
    for i in range(points * 2):
        rr = r if i % 2 == 0 else r * inner
        a = angle - math.pi / 2 + math.pi * i / points
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    return pts


# ----------------------------------------------------------------------------- particles


# Where the notifications appear around a screen: (angle in degrees, distance), the closest ones first.
_AROUND = ((-60, 125), (-18, 165), (24, 185), (68, 160), (-92, 205), (4, 262), (46, 268), (-42, 235), (-70, 300))


def _alert(pen, shape, x, y, r, age, red, paper):
    """One notification: a dot with a ring, a triangle or an empty speech bubble."""
    if r < 1.5:
        return
    if shape == 0:
        pen.dot(x, y, r, red)
        k = (age * 1.1) % 1
        pen.line(circle(x, y, r * (1.25 + 0.6 * k)), max(1.2, r * 0.09 * (1 - k)), red, wob=False)
    elif shape == 1:
        pen.poly_fill(_star(x, y, r * 1.15, points=3, inner=0.5, angle=age * 0.8), red)
    else:
        pen.poly_fill(circle(x, y, r * 1.25, ry=r * 0.95), red)
        pen.poly_fill([(x - r * 0.8, y + r * 0.3), (x - r * 1.1, y + r * 1.5), (x + r * 0.1, y + r * 0.8)], red)
        for k in (-0.5, 0, 0.5):
            pen.dot(x + k * r, y, r * 0.13, paper)


def draw_particles(pen, kind, age, duration, x, y, count, seed, palette, ink, spots=None, k=1.0):
    """Draw particle effect ``kind`` at ``age`` seconds after it started, centred on (x, y).

    The notifications can be given their own ``spots`` and size ``k``.
    """
    if age < 0 or age > duration:
        return
    rng = random.Random(seed)
    fade = clamp01((duration - age) / (0.25 * duration))  # shrink during the last quarter
    colours = [palette[c] for c in ("accent", "red", "green", "blue") if c in palette]
    if kind == "confetti":
        for _ in range(count):
            angle = math.radians(rng.uniform(-160, -20))
            speed = rng.uniform(450, 950)
            vx, vy = math.cos(angle) * speed, math.sin(angle) * speed
            drag = 1 - math.exp(-2.2 * age)  # air slows the burst down
            px = x + vx / 2.2 * drag + 14 * math.sin(age * 7 + rng.uniform(0, 6))
            py = y + vy / 2.2 * drag + 260 * age * age
            spin = rng.uniform(-9, 9) * age
            w, h = rng.uniform(9, 15) * fade, rng.uniform(5, 8) * fade
            rect = [(px - w, py - h), (px + w, py - h), (px + w, py + h), (px - w, py + h)]
            pen.poly_fill(rotate(rect, px, py, spin), rng.choice(colours))
    elif kind == "alerts":  # notifications that pop up one after another
        for i in range(count):
            life = age - i * 0.09
            angle, far = _AROUND[i % len(_AROUND)]
            a, far = math.radians(angle) + 0.08 * math.sin(age * 2 + i), far + 40 * (i // len(_AROUND))
            px, py = x + math.cos(a) * far, y - 30 + math.sin(a) * far + 6 * math.sin(age * 3 + i * 2)
            if spots:
                px, py = spots[i % len(spots)]
                py += 12 * k * math.sin(age * 2.4 + i * 1.7)
            r = (24, 16, 20)[i % 3] * k * ease_back(clamp01(life / 0.35)) * fade
            _alert(pen, i % 3, px, py, r, max(0.0, life), palette.get("red", ink), palette.get("bg", (255, 255, 255)))
    elif kind == "sparkles":
        for _ in range(count):
            delay = rng.uniform(0, 0.5 * duration)
            life = clamp01((age - delay) / 0.45)
            if 0 < life < 1:
                px, py = x + rng.uniform(-130, 130), y + rng.uniform(-110, 110)
                r = rng.uniform(14, 26) * math.sin(math.pi * life)
                pen.poly_fill(_star(px, py, r, angle=life * 0.8), palette.get("accent", ink))
    elif kind == "dust":
        for i in range(count):
            side = -1 if i % 2 else 1
            reach = rng.uniform(30, 90)
            life = clamp01(age / duration)
            px = x + side * reach * (1 - (1 - life) ** 2)
            py = y - 10 - rng.uniform(0, 18) * life
            r = (8 + 16 * life) * (1 - life**3) * rng.uniform(0.7, 1.2)
            pen.dot(px, py, r, palette.get("dim", ink))
    elif kind == "hearts":
        for _ in range(count):
            delay = rng.uniform(0, 0.4 * duration)
            life = clamp01((age - delay) / (duration - delay))
            if 0 < life < 1:
                px = x + rng.uniform(-70, 70) + 18 * math.sin(age * 4 + rng.uniform(0, 6))
                py = y - 260 * life
                size = rng.uniform(26, 40) * math.sin(math.pi * min(1.0, life * 1.6)) ** 0.5
                pen.poly_fill(_heart(px, py, size), palette.get("red", ink))
    elif kind in ("coins", "money"):
        for _ in range(count):
            delay = rng.uniform(0, 0.5 * duration)
            fall = age - delay
            if fall <= 0:
                continue
            px = x + rng.uniform(-420, 420) + (22 * math.sin(fall * 3 + rng.uniform(0, 6)) if kind == "money" else 0)
            py = y - 700 + (380 if kind == "money" else 900) * fall + rng.uniform(-80, 80)
            if kind == "coins":
                squash = abs(math.cos(fall * 6 + rng.uniform(0, 3)))
                pts = circle(px, py, 22 * fade, n=16, ry=None)
                pts = [(px + (qx - px) * max(0.15, squash), qy) for qx, qy in pts]
                pen.shape(pts, palette.get("accent", ink), ink, 3, amp=0.2)
            else:
                rect = [(px - 34, py - 17), (px + 34, py - 17), (px + 34, py + 17), (px - 34, py + 17)]
                rect = rotate(rect, px, py, math.sin(fall * 2.5 + rng.uniform(0, 6)) * 0.6)
                pen.shape(rect, palette.get("green", ink), ink, 3, amp=0.2)
    elif kind == "dizzy":
        for i in range(count):
            a = age * 5 + 2 * math.pi * i / count
            px, py = x + math.cos(a) * 60, y + math.sin(a) * 18
            pen.poly_fill(_star(px, py, 13 * fade, points=5, inner=0.45, angle=a), palette.get("accent", ink))


# ----------------------------------------------------------------------------- emotes


def emote_scale(age: float, duration: float) -> float:
    """Pops in with an overshoot, then shrinks away at the end."""
    if age < 0 or age > duration:
        return 0.0
    grow = ease_back(age / 0.28) if age < 0.28 else 1.0
    shrink = 1 - ease_in((age - (duration - 0.2)) / 0.2) if age > duration - 0.2 else 1.0
    return max(0.0, grow * shrink)


def draw_emote(pen, kind, age, duration, head, r, facing, palette, ink, put_text):
    """Draw emote ``kind`` next to a head at world point ``head`` with radius ``r``.

    ``put_text(text, x, y, size, colour)`` draws text in world coordinates (used for "?").
    """
    k = emote_scale(age, duration)
    if k <= 0.01:
        return
    hx, hy = head
    bob = 4 * math.sin(age * 5)
    ox, oy = hx + facing * r * 1.25, hy - r * 1.35 + bob  # above and in front of the head
    red, accent, blue = palette.get("red", ink), palette.get("accent", ink), palette.get("blue", ink)
    if kind == "!":
        pen.line([(ox, oy - 46 * k), (ox, oy + 6 * k)], 11 * k, red, amp=0.4)
        pen.dot(ox, oy + 26 * k, 7 * k, red)
    elif kind == "?":
        put_text("?", ox, oy, int(84 * k) or 1, "accent")
    elif kind == "heart":
        pen.shape(_heart(ox, oy, 52 * k, angle=0.15 * math.sin(age * 6)), red, ink, 3 * k, amp=0.3)
    elif kind == "idea":
        pen.shape(circle(ox, oy - 8 * k, 24 * k, n=20), accent, ink, 3.5 * k, amp=0.3)
        pen.line([(ox - 10 * k, oy + 22 * k), (ox + 10 * k, oy + 22 * k)], 5 * k, ink, wob=False)
        pen.line([(ox - 8 * k, oy + 30 * k), (ox + 8 * k, oy + 30 * k)], 5 * k, ink, wob=False)
        for i in range(5):
            a = math.radians(-160 + i * 35)
            r0, r1 = 34 * k, (46 + 6 * math.sin(age * 9)) * k
            cy = oy - 8 * k
            ray = [(ox + math.cos(a) * r0, cy + math.sin(a) * r0), (ox + math.cos(a) * r1, cy + math.sin(a) * r1)]
            pen.line(ray, 4 * k, accent, wob=False)
    elif kind == "sweat":
        sx, sy = hx - facing * r * 0.95, hy - r * 0.35 + 10 * clamp01(age / duration)
        drop = [(sx, sy - 26 * k)] + circle(sx, sy, 13 * k, start=-30, sweep=240, n=14)
        pen.shape(drop, blue, ink, 2.5 * k, amp=0.2)
    elif kind == "anger":
        ax, ay = hx + facing * r * 0.75, hy - r * 0.85
        pulse = k * (1 + 0.12 * math.sin(age * 14))
        for qx, qy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            cx, cy = ax + qx * 11 * pulse, ay + qy * 11 * pulse
            start = math.degrees(math.atan2(-qy, -qx)) - 50
            pen.line(circle(cx, cy, 9 * pulse, start=start, sweep=100, n=8), 5 * pulse, red, wob=False)
    elif kind == "zzz":
        for i in range(3):
            phase = (age * 0.9 + i / 3) % 1
            size = (14 + 10 * i) * k * math.sin(math.pi * phase) ** 0.4
            zx, zy = ox + i * 22 * facing, oy - phase * 70 - i * 18
            zig = [(zx - size / 2, zy - size / 2), (zx + size / 2, zy - size / 2)]
            zig += [(zx - size / 2, zy + size / 2), (zx + size / 2, zy + size / 2)]
            pen.line(zig, 4.5, palette.get("dim", ink), wob=False)
    elif kind == "music":
        for i, (dx, dy) in enumerate(((0, 0), (34, -26))):
            nx, ny = ox + facing * dx * k, oy + dy * k + 5 * math.sin(age * 6 + i)
            pen.shape(circle(nx, ny, 11 * k, n=14, ry=8 * k), ink, None)
            pen.line(
                [(nx + 10 * k, ny), (nx + 10 * k, ny - 42 * k), (nx + 24 * k, ny - 30 * k)], 4.5 * k, ink, wob=False
            )
    elif kind == "dizzy":
        draw_particles(pen, "dizzy", age, duration, hx, hy - r * 1.15, 3, 7, palette, ink)
