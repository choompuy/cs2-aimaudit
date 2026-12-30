"""Server-side adapter for the existing, language-neutral 2D replay payload builder."""

from __future__ import annotations

import core
import i18n
import theme
from ui.roundrep import round_payload

_LABEL_KEYS = (
    "play", "pause", "restart", "duel_prev", "duel_next", "speed",
    "time", "dead", "shot", "hit", "lvl0", "lvl1", "howto", "players",
    "players_hide", "players_show", "duels", "no_duels",
    "locked", "rounds", "round", "won_ct", "won_t", "leg_ct", "leg_t",
    "view_reset", "round_prev", "round_next", "eye_hide", "eye_show",
    "eye_all", "eye_none", "u_s", "out_unknown", "duels_hide", "duels_show",
    "out_inferred", "why_bomb", "why_defuse", "why_elim", "why_time",
    "why_surrender", "why_hostage", "why_draw", "why_other",
    "b_plant", "b_defuse", "b_boom", "duel_panel", "first_killer",
    "first_victim", "first_sim", "role_killer", "role_victim",
    "tel_speed", "tel_turn", "tel_err", "tel_dist", "tel_first",
    "tel_shots", "tel_leg_speed", "tel_leg_err", "tel_leg_shot",
    "leg_move", "tel_moving", "tel_standing", "tel_leg_thr",
    "pt_player", "pt_weapon", "pt_armor", "pt_hp", "pt_money", "pt_helmet",
    "pt_money_t", "pt_kit", "pt_bomb", "pt_defusing", "pt_blind",
    "pt_kills", "pt_deaths", "duel", "full", "full_exit", "labels",
    "labels_hide", "labels_show", "howto_title",
)


def _labels(lang: str, data: dict) -> dict[str, str]:
    t = i18n.make_t(lang if lang in i18n.STR else "en")
    return {
        **{key: t(f"rr_{key}") for key in _LABEL_KEYS},
        "exit": t("rr_exit_duel"),
        "hs": t("col_hs"),
        **{f"k_{key}": t(f"k_{key}") for key in (data.get("keys") or [])},
        **{f"n_{key}": t(f"ut_kind_{key}") for key in ("flash", "smoke", "he", "molotov", "decoy")},
        "wallbang": t("icon_wallbang"),
        "noscope": t("icon_noscope"),
        "smoke_kill": t("icon_smoke_kill"),
        "flashed_kill": t("icon_flashed_kill"),
    }


def _colors() -> dict[str, str]:
    return {
        "ct": theme.tok("side-ct"), "t": theme.tok("side-t"),
        "dead": theme.tok("negative"), "hit": theme.tok("text-primary"),
        "flash": theme.tok("text-primary"), "good": theme.tok("positive"),
        "bad": theme.tok("negative"), "warn": theme.tok("warning"),
        "bg": theme.tok("bg-app"), "grid": theme.tok("text-secondary"),
        "text": theme.tok("text-primary"), "text2": theme.tok("text-secondary"),
        "acc": theme.tok("accent"), "bomb": theme.tok("text-primary"),
    }


def build_replay_payload(
    demo, round_no: int, *, lang: str = "en", threshold: float = 40.0,
    selected_tick: int | None = None, selected_victim: str | None = None,
) -> dict:
    """Build the exact payload contract consumed by the existing 2D replay renderer."""
    windows = demo.round_windows or {}
    if int(round_no) not in windows:
        raise ValueError("no_round_data")
    data = core.round_replay_data(demo, int(round_no))
    outcomes = core.round_outcomes(demo)
    data["info"] = {**(data.get("info") or {}), **outcomes.get(int(round_no), {})}
    duels_all = core.build_duels(demo, 3.0)
    duels = core.round_duels(duels_all, windows[int(round_no)], demo.tickrate)
    selected = next((
        index for index, duel in enumerate(duels)
        if selected_tick is not None and selected_victim
        and int(duel.get("tick", -1)) == int(selected_tick)
        and str(duel.get("victim", "")) == str(selected_victim)
    ), -1)
    rounds = [
        {"n": int(n), "win": outcome.get("winner"), "why": outcome.get("reason")}
        for n, outcome in sorted(outcomes.items())
    ]
    t = i18n.make_t(lang if lang in i18n.STR else "en")
    weapon_labels = {
        key.removeprefix("weapon_"): t(key)
        for key in i18n.STR[lang if lang in i18n.STR else "en"]
        if key.startswith("weapon_")
    }
    return round_payload(
        data,
        names=demo.names,
        side_of=lambda sid: demo.side_at(int(round_no), sid),
        radar=core.load_radar(str(demo.header.get("map_name") or "")),
        duels=duels,
        rounds=rounds,
        thr=threshold,
        sel=selected,
        labels=_labels(lang, data),
        colors=_colors(),
        weapon_labels=weapon_labels,
    )
