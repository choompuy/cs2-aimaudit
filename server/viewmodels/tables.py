"""Match grids as ui/tables.toml payloads: the rows each table needs, built from the
frames build_match_bundle already computed. The React DataTable only draws them."""

from __future__ import annotations

from typing import Any
from collections.abc import Callable
import base64
import os

import numpy as np
import pandas as pd

from core.nades import KINDS
from ui import icons, schema
from ui.fmt import short_name
import store

T = Callable[..., str]


def _col(frame: pd.DataFrame, name: str, fill=None) -> list:
    """A column as a list (``fill`` everywhere when the frame lacks it)."""
    return frame[name].tolist() if name in frame.columns else [fill] * len(frame)


def _div(a, b) -> list[float | None]:
    """a / b per row; None where b is 0 or unknown (the table shows a dash)."""
    out: list[float | None] = []
    for x, y in zip(a, b, strict=True):
        try:
            x, y = float(x), float(y)
        except (TypeError, ValueError):
            out.append(None)
            continue
        out.append(x / y if y and np.isfinite(x) and np.isfinite(y) else None)
    return out


def _teams(frame: pd.DataFrame, demo, account: str | None = None) -> tuple[pd.Series, dict[str, str]]:
    """Each row's starting team and the team names: team_<the user's account> for their
    team, team_<first player by name> for the other."""
    start = frame["sid"].astype(str).map(lambda s: demo.team_start.get(s, "?"))
    # leading punctuation must not decide the captain: "---Demo" would sort
    # before every letter and name the whole team after a decorative nick.
    folded = frame["player"].astype(str).str.casefold()
    stripped = folded.str.replace(r"^[\W_]+", "", regex=True)
    by_name = frame.assign(_team=start, _n=stripped.where(stripped != "", folded))
    captain = by_name.sort_values("_n").groupby("_team", sort=False)["player"].first()
    own = frame[frame["sid"].astype(str) == account]["player"] if account else []
    if len(own):
        captain[demo.team_start.get(account, "?")] = own.iloc[0]
    return start, {k: "team_" + short_name(p, 16) for k, p in captain.items()}


def _team_parts(team: pd.Series) -> list[dict[str, Any]]:
    """Row indices per team, T starters first (the page draws one table per team)."""
    order = ["T", "CT"] + sorted(set(team) - {"T", "CT"})
    return [{"team": k, "rows": [i for i, v in enumerate(team) if v == k]}
            for k in order if k in set(team)]


def _rank_images(ranks: dict) -> dict[int, str]:
    """Local competitive rank artwork, when installed."""
    images = {}
    levels = {r["new"] for r in ranks.values() if r and r.get("type") == 12
              and 1 <= r.get("new", 0) <= 18}
    for level in levels:
        path = os.path.join(store.data_dir(), "ranks", f"skillgroup{level}.svg")
        try:
            with open(path, "rb") as fh:
                images[level] = "data:image/svg+xml;base64," + base64.b64encode(fh.read()).decode("ascii")
        except OSError:
            continue
    return images


def overview_table(summary: pd.DataFrame, demo, player: str, t: T, account: str | None = None) -> dict | None:
    if not len(summary):
        return None
    start, names = _teams(summary, demo, account)
    rating = summary["rating"] if "rating" in summary.columns else summary["kd_ratio"]
    ov = summary.assign(_team=start, _r=rating, _n=summary["player"].astype(str).str.casefold())
    ov = ov.sort_values(["_r", "kills", "_n"], ascending=[False, False, True],
                        na_position="last").reset_index(drop=True)
    bw_vals, bw_labels, bw_icons = icons.weapon_cells(ov["best_weapon"], t)
    dt_vals, dt_labels, dt_icons = icons.weapon_cells(ov["died_to"], t)
    won, att = _col(ov, "clutch_won", 0), _col(ov, "clutch_att", 0)
    ranks = getattr(demo, "ranks", None) or {}
    sids = ov["sid"].astype(str).tolist()
    player_ranks = [ranks.get(sid) for sid in sids]
    rows = {
        "player": [short_name(p) for p in ov["player"]],
        "match_rank": [str(r["new"]) if r else "—" for r in player_ranks],
        "rank_sort": [r["new"] if r else None for r in player_ranks],
        "player_raw": ov["player"].astype(str).tolist(),
        "team_raw": ov["_team"].tolist(),
        "kdr": _col(ov, "kd_ratio"),
        "clutch_wa": [f"{int(w)}/{int(a)}" if a else "—" for w, a in zip(won, att, strict=True)],
        "clutch_sort": [w / a if a else None for w, a in zip(won, att, strict=True)],
        "best_weapon": bw_vals, "best_weapon_disp": bw_labels,
        "died_to": dt_vals, "died_to_disp": dt_labels,
        **{k: _col(ov, k) for k in (
            "kills", "deaths", "rating", "assists", "adr", "kast", "mk_multi", "shots",
            "hits", "accuracy", "hs_hits", "hs_kills", "moving", "risky", "first_shot",
            "first_acc", "open_rate", "aim_err", "duration",
        )},
    }
    payload = schema.payload(
        "overview", rows, t=t, icons={**bw_icons, **dt_icons}, row_keys=sids,
        selected=sids.index(player) if player in sids else None, tint=True,
    )
    payload["parts"] = [{**p, "name": names.get(p["team"], p["team"])} for p in _team_parts(ov["_team"])]
    payload["players"] = {sid: ranks.get(sid) for sid in sids}
    payload["rank_images"] = _rank_images({sid: ranks[sid] for sid in sids if sid in ranks})
    return payload


def match_hero(summary: pd.DataFrame, demo, player: str, scores: dict, result: str | None = None, account: str | None = None) -> dict | None:
    """The match header: the player's result and score. `result` is the recorded
    outcome when the match is bound to a provider record; else the score decides."""
    if not len(summary):
        return None
    start, names = _teams(summary, demo, account)
    mine = demo.team_start.get(str(player)) if player else None
    other = next((k for k in scores if k != mine), None)
    own, opp = (scores.get(mine) or {}).get("score"), (scores.get(other) or {}).get("score")
    if result not in ("win", "loss", "tie"):
        result = None
        if own is not None and opp is not None:
            result = "win" if own > opp else "loss" if own < opp else "tie"

    return {"team": mine, "team_name": names.get(mine) if mine else None, "score": own,
            "opp": opp, "opp_name": names.get(other) if other else None, "result": result, "top": []}


def weapons_table(weapons: pd.DataFrame, t: T) -> dict | None:
    if not len(weapons):
        return None
    vals, labels, ic = icons.weapon_cells(weapons["weapon"], t)
    rows = {c: _col(weapons, c) for c in schema.columns("weapons")}
    rows.update(weapon=vals, weapon_disp=labels)
    return schema.payload("weapons", rows, t=t, icons=ic,
                          row_keys=weapons["weapon"].astype(str).tolist())


_FLAGS = (("low_conf", "flag_lowconf"), ("noscope", "flag_noscope"),
          ("thrusmoke", "flag_thrusmoke"), ("attackerblind", "flag_attackerblind"),
          ("penetrated", "flag_penetrated"))


def duels_table(duels: pd.DataFrame, names: dict, t: T) -> dict | None:
    if not len(duels):
        return None
    first = {k: t(f"first_{k}") for k in ("me", "opponent", "simultaneous", "none")}
    vals, labels, ic = icons.weapon_cells(duels["weapon"], t)
    flags = [", ".join(t(key) for col, key in _FLAGS if col in duels and bool(r[col]))
             for _, r in duels.iterrows()]
    rows = {
        "round": _col(duels, "round"),
        "round_sec": _col(duels, "round_sec"),
        "result": [t("res_kill") if v == "kill" else t("res_death") for v in duels["result"]],
        "result_raw": duels["result"].astype(str).tolist(),
        "opponent": [names.get(str(s), str(s)) for s in duels["opponent"]],
        "weapon": vals, "weapon_disp": labels,
        "hs": ["✓" if v else "" for v in _col(duels, "headshot", False)],
        "hs_raw": [int(bool(v)) for v in _col(duels, "headshot", False)],
        "distance": _col(duels, "distance"),
        "zone": [z or "—" for z in _col(duels, "my_zone", "")],
        "first": [first.get(v, str(v)) for v in _col(duels, "first", "none")],
        "first_raw": [str(v) for v in _col(duels, "first", "none")],
        "aim_err": _col(duels, "my_err"),
        "my_shots": _col(duels, "my_shots"),
        "opp_shots": _col(duels, "opp_shots"),
        "duration": _col(duels, "duration_s"),
        "speed": _col(duels, "my_speed"),
        "errhw": _col(duels, "my_err_hw"),
        "side": _col(duels, "my_side"),
        "flags": flags,
        "tick": _col(duels, "tick"),
    }
    return schema.payload("duels", rows, t=t, icons={**ic, **icons.payload(["skull", "domination"])},
                          row_keys=[str(v) for v in rows["tick"]])


def utility_table(utility: pd.DataFrame, demo, player: str, t: T, account: str | None = None) -> dict | None:
    if not len(utility):
        return None
    start, names = _teams(utility, demo, account)
    ut = utility.assign(_team=start, _n=utility["player"].astype(str).str.casefold(),
                        _score=utility["util_dmg"] + 10 * utility["enemies_flashed"])
    ut = ut.sort_values(["_score", "thrown", "_n"], ascending=[False, False, True]).reset_index(drop=True)
    rows = {
        "player": [short_name(p) for p in ut["player"]],
        "player_raw": ut["player"].astype(str).tolist(),
        "team_raw": ut["_team"].tolist(),
        "u_thrown": _col(ut, "thrown"),
        **{f"u_{k}": _col(ut, k) for k in KINDS},
        "u_upr": _div(ut["thrown"], ut["rounds"]),
        "u_ef": _col(ut, "enemies_flashed"),
        "u_efpf": _div(ut["enemies_flashed"], ut["flash"]),
        "u_blind": _div(ut["enemy_blind_s"], ut["enemies_flashed"]),
        "u_fa": _col(ut, "flash_assists"),
        "u_tf": _col(ut, "team_flashed"),
        "u_tblind": _col(ut, "team_blind_s"),
        "u_ud": _col(ut, "util_dmg"),
        "u_he_dmg": _col(ut, "he_dmg"),
        "u_fire_dmg": _col(ut, "fire_dmg"),
        "u_he_avg": _div(ut["he_dmg"], ut["he"]),
        "u_tud": _col(ut, "team_util_dmg"),
        "u_unused_n": _col(ut, "unused"),
        "u_unused": _div(ut["unused_value"], ut["deaths_held"]),
    }
    sids = ut["sid"].astype(str).tolist()
    payload = schema.payload("utility", rows, t=t, row_keys=sids,
                             selected=sids.index(player) if player in sids else None, tint=True)
    parts = _team_parts(ut["_team"])
    for part in parts:
        part["name"] = names.get(part["team"], part["team"])
        part["kinds"] = {k: int(ut[k].iloc[part["rows"]].sum()) for k in KINDS}
    payload["parts"] = parts
    return payload


def name_duels(details: list[dict], names: dict, t: T) -> list[dict]:
    """The per-duel breakdown with player and weapon names in place of ids and codes."""
    if not details:
        return details
    codes = [d[key] or "" for d in details for key in ("weapon", "opp_weapon")]
    # a side that never fired has no weapon to name
    labels = iter([label if code else None for code, label in zip(codes, icons.weapon_cells(pd.Series(codes), t)[1], strict=True)])
    return [
        {**d, "name": names.get(d["opponent"], d["opponent"]), "weapon": next(labels), "opp_weapon": next(labels)}
        for d in details
    ]
