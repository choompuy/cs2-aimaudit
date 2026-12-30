"""Time spent alive in radar cells, sampled at a fixed interval."""

from __future__ import annotations

import math

import core
from core.ids import build_id_lookup, fix_ids
from ui import radar as radar_image


def movement_map(demo, player: str, spec) -> dict:
    radar = core.load_radar(str(demo.header.get("map_name") or ""))
    empty = {"cells": [], "seconds": 0, "radar_uri": None, "radar_size": 1000}
    if not radar or not player:
        return empty
    size = float(radar["size"])
    base = {"cells": [], "seconds": 0, "radar_uri": radar_image.radar_uri(radar["png"]), "radar_size": size,
            "lower_uri": radar_image.radar_uri(radar["lower_png"]) if radar.get("lower_png") else None}
    rate = float(demo.tickrate or 64)
    step = max(1, round(rate / 4))
    ticks, rounds = [], {}
    for number, (lo, hi) in sorted((demo.round_windows or {}).items()):
        if spec.round_from and number < spec.round_from or spec.round_to and number > spec.round_to:
            continue
        if spec.side != "All" and demo.side_at(number, player) != spec.side:
            continue
        for tick in range(int(lo), int(hi) + 1, step):
            ticks.append(tick)
            rounds[tick] = min(step, int(hi) - tick + 1) / rate
    if not ticks:
        return base
    from demoparser2 import DemoParser

    parser = DemoParser(demo.path)
    try:
        frame = parser.parse_ticks(["X", "Y", "Z", "is_alive"], ticks=ticks)
    except Exception:  # Older demos may lack alive-state samples.
        return base
    if frame is None or frame.empty or not {"steamid", "tick", "X", "Y", "Z", "is_alive"} <= set(frame.columns):
        return base
    lookup, names = build_id_lookup(parser.parse_player_info())
    frame = frame.copy()
    frame["steamid"] = fix_ids(frame["steamid"], lookup, frame["name"] if "name" in frame else None, names)
    frame = frame[(frame["steamid"].astype(str) == player) & frame["is_alive"].fillna(False).astype(bool)]
    frame = frame.dropna(subset=["X", "Y", "Z"]).drop_duplicates("tick")
    if frame.empty:
        return base
    xs, ys = core.world_to_radar(frame["X"], frame["Y"], radar)
    cells = {}
    bins = 80
    lower = core.on_lower_level(frame["Z"], radar)
    for x, y, tick, is_lower in zip(xs, ys, frame["tick"], lower, strict=True):
        if not math.isfinite(x) or not math.isfinite(y) or not (0 <= x < size and 0 <= y < size):
            continue
        key = (int(x / size * bins), int(y / size * bins), bool(is_lower))
        cells[key] = cells.get(key, 0) + rounds.get(int(tick), 0)
    base["cells"] = [{"x": (x + 0.5) * size / bins, "y": (y + 0.5) * size / bins, "seconds": seconds, "lower": low}
                     for (x, y, low), seconds in cells.items()]
    base["seconds"] = sum(cells.values())
    return base
