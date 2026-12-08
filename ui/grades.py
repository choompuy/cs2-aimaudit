"""Shared benchmark grading for every statistics surface.

Grades are directional: each benchmark declares whether higher or lower is
better. They are qualitative reference bands, not player percentiles.
"""

from __future__ import annotations

import math

import theme


def classify(value, bench: dict, key: str) -> str | None:
    """Return great/good/ok/weak for a benchmarked value, else None."""
    try:
        value = float(value)
        metric = (bench.get("metrics") or {}).get(key) or {}
        great, ok, weak = (float(x) for x in metric.get("bands", ()))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    best = metric.get("best", "high")
    if best == "low":
        if value <= great:
            return "great"
        if value <= ok:
            return "good"
        if value > weak:
            return "weak"
        return "ok"
    if value >= great:
        return "great"
    if value >= ok:
        return "good"
    if value < weak:
        return "weak"
    return "ok"


def color(level: str | None) -> tuple[str, str]:
    """Return foreground/background token colours for a grade."""
    if level in ("great", "good"):
        return theme.tok("positive"), theme.tok("tint-positive")
    if level == "weak":
        return theme.tok("negative"), theme.tok("tint-negative")
    return theme.tok("text-primary"), theme.tok("surface-3")
