"""Small interpolation helpers shared by the whole engine."""

from __future__ import annotations

import math


def clamp01(u: float) -> float:
    return max(0.0, min(1.0, u))


def ease(u: float) -> float:
    """Smoothstep: slow in, slow out."""
    u = clamp01(u)
    return u * u * (3 - 2 * u)


def ease_out(u: float) -> float:
    """Fast start, gentle landing (cubic)."""
    u = clamp01(u)
    return 1 - (1 - u) ** 3


def ease_in(u: float) -> float:
    """Gentle start, fast end (cubic)."""
    u = clamp01(u)
    return u**3


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def lerp_pt(p, q, u: float) -> tuple[float, float]:
    return (lerp(p[0], q[0], u), lerp(p[1], q[1], u))


def progress(t: float, t0: float, t1: float) -> float:
    """Progress 0..1 of time ``t`` inside the interval [t0, t1]."""
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return clamp01((t - t0) / (t1 - t0))


def linear(u: float) -> float:
    return clamp01(u)


def ease_back(u: float, overshoot: float = 1.70158) -> float:
    """Ends past the target, then settles back (good for things that pop or land)."""
    u = clamp01(u) - 1
    return 1 + u * u * ((overshoot + 1) * u + overshoot)


def ease_elastic(u: float) -> float:
    """Springy: overshoots and wobbles a few times before resting."""
    u = clamp01(u)
    if u in (0.0, 1.0):
        return u
    return 2 ** (-10 * u) * math.sin((u * 10 - 0.75) * (2 * math.pi / 3)) + 1


def ease_bounce(u: float) -> float:
    """Falls and bounces on the target, like a dropped ball."""
    u = clamp01(u)
    n, d = 7.5625, 2.75
    if u < 1 / d:
        return n * u * u
    if u < 2 / d:
        u -= 1.5 / d
        return n * u * u + 0.75
    if u < 2.5 / d:
        u -= 2.25 / d
        return n * u * u + 0.9375
    u -= 2.625 / d
    return n * u * u + 0.984375


EASINGS = {
    "smooth": ease,
    "linear": linear,
    "in": ease_in,
    "out": ease_out,
    "back": ease_back,
    "elastic": ease_elastic,
    "bounce": ease_bounce,
}


def by_name(name: str | None, default=ease):
    """An easing function from its name in a scene file (``"back"``, ``"bounce"`` ...)."""
    return EASINGS.get(name, default) if name else default
