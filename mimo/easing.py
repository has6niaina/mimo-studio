"""Small interpolation helpers shared by the whole engine."""

from __future__ import annotations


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
