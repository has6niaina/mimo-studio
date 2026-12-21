"""Small geometry helpers shared by the drawing modules."""

from __future__ import annotations

import math


def unit(dx: float, dy: float) -> tuple[float, float]:
    length = math.hypot(dx, dy) or 1.0
    return dx / length, dy / length


def mix(p, q, u: float):
    """The point at fraction ``u`` from ``p`` to ``q`` (beyond ``p`` when ``u`` < 0)."""
    return (p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u)


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def quad(p0, p1, p2, n: int = 10):
    """Points on a quadratic curve from ``p0`` to ``p2`` pulled toward ``p1``."""
    return [
        (
            (1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * p1[0] + u * u * p2[0],
            (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * p1[1] + u * u * p2[1],
        )
        for u in (i / n for i in range(n + 1))
    ]
