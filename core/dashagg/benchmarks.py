"""Scaling a value against its benchmark bands."""

from __future__ import annotations

import numpy as np


def normalise(value: float, bands, best: str) -> float:
    """One metric as 0..100 against its benchmark bands [excellent, ok, weak]
 (from the metric's good direction). NaN in -> NaN out. Excellent and past
 -> 90+ (100 past a further step), weak and beyond -> 30 to 0."""
    try:
        great, ok, weak = (float(x) for x in bands)
    except (TypeError, ValueError):
        return np.nan
    v = float(value)
    if not np.isfinite(v):
        return np.nan
    step = abs(great - ok) or 1.0
    if best == "low":
        if v <= great:
            return min(100.0, 90.0 + (great - v) / step * 10.0)
        if v <= ok:
            return 60.0 + (ok - v) / step * 30.0
        step2 = abs(weak - ok) or step
        if v <= weak:
            return max(0.0, 30.0 + (weak - v) / step2 * 30.0)
        return max(0.0, 30.0 - (v - weak) / step2 * 30.0)
    if v >= great:
        return min(100.0, 90.0 + (v - great) / step * 10.0)
    if v >= ok:
        return 60.0 + (v - ok) / step * 30.0
    step2 = abs(weak - ok) or step
    if v >= weak:
        return max(0.0, 30.0 + (v - weak) / step2 * 30.0)
    return max(0.0, 30.0 - (weak - v) / step2 * 30.0)


def bench_of(bench: dict, key: str) -> tuple:
    """(bands, best) of one benchmark entry, with the default fallback."""
    m = (bench.get("metrics") or {}).get(key) or {}
    return (m.get("bands") or [0, 0, 0], m.get("best") or "high")
