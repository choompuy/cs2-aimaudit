"""World coordinates -> radar pixels, shared by the match map tab and the
per-map dashboard page. One projection, one radar calibration source."""

from __future__ import annotations

import pandas as pd

import core
from ui import radar as radar_image


def project_points(points: pd.DataFrame, map_name: str) -> dict:
    """Project world coordinates into the same radar pixel space as the legacy Map page."""
    if points.empty:
        return {"points": points, "radar_uri": None, "radar_size": 1000, "has_lower": False}
    radar = core.load_radar(map_name)
    projected = points.copy()
    if radar:
        size = float(radar["size"])
        my_x, my_y = core.world_to_radar(projected["my_x"], projected["my_y"], radar)
        opp_x, opp_y = core.world_to_radar(projected["opp_x"], projected["opp_y"], radar)
        projected["my_px"] = my_x
        projected["my_py"] = my_y  # world_to_radar is already y-down, like the SVG
        projected["opp_px"] = opp_x
        projected["opp_py"] = opp_y
        projected["my_lower"] = core.on_lower_level(projected["my_z"], radar)
        projected["opp_lower"] = core.on_lower_level(projected["opp_z"], radar)
        radar_uri = radar_image.radar_uri(radar["png"])
        return {"points": projected, "radar_uri": radar_uri, "radar_size": size,
                "has_lower": bool(radar.get("lower"))}

    xs = pd.concat([projected["my_x"], projected["opp_x"]], ignore_index=True).dropna().astype(float)
    ys = pd.concat([projected["my_y"], projected["opp_y"]], ignore_index=True).dropna().astype(float)
    if xs.empty or ys.empty:
        return {"points": projected, "radar_uri": None, "radar_size": 1000, "has_lower": False}
    span = max(float(xs.max() - xs.min()), float(ys.max() - ys.min()), 1.0) * 1.1
    pad_x = (span - float(xs.max() - xs.min())) / 2
    pad_y = (span - float(ys.max() - ys.min())) / 2
    for who in ("my", "opp"):
        x, y = projected[f"{who}_x"].astype(float), projected[f"{who}_y"].astype(float)
        projected[f"{who}_px"] = 50 + (x - float(xs.min()) + pad_x) / span * 900
        projected[f"{who}_py"] = 950 - (y - float(ys.min()) + pad_y) / span * 900
        projected[f"{who}_lower"] = False
    return {"points": projected, "radar_uri": None, "radar_size": 1000.0, "has_lower": False}
