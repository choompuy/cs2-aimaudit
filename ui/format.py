"""Value formatters shared by the pages; configure() sets the translator once per run.

The number rules and the display-name dictionaries live in ui/fmt.py:
this module keeps the run-configured helpers (the translator, the player-name
map) and routes map/weapon names through the single dictionaries, so 'de_dust2'
and 'Dust2' can never diverge between pages again."""

import unicodedata

import pandas as pd

from ui import fmt as _fmt

_WIDE = {0xFDFD: 11, 0xFDFA: 6, 0xFDFB: 6}
NAME_UNITS = 32


def _units(ch: str) -> int:
    o = ord(ch)
    if o in _WIDE:
        return _WIDE[o]
    if 0x12000 <= o <= 0x1254F:  # cuneiform
        return 4
    return 2 if unicodedata.east_asian_width(ch) in "WF" else 1


def short_name(name, limit: int = NAME_UNITS) -> str:
    """A player name for display: at most `limit` letter-widths (an ellipsis past
 that) and at most two stacked combining marks per letter (zalgo)."""
    out: list[str] = []
    used = marks = 0
    for ch in str(name):
        if unicodedata.combining(ch):
            marks += 1
            if marks <= 2:
                out.append(ch)
            continue
        marks = 0
        u = _units(ch)
        if used + u > limit:
            return "".join(out).rstrip() + "…"
        out.append(ch)
        used += u
    return "".join(out)

# set per run by configure()
t = None
name_of: dict = {}


def configure(translator, names: dict) -> None:
    """Inject the run's translator and player-name map."""
    global t, name_of
    t = translator
    name_of = names


def fmt_result(v: str) -> str:
    return t("res_kill") if v == "kill" else t("res_death")


def fmt_first(v: str) -> str:
    return {
        "me": t("first_me"),
        "opponent": t("first_opponent"),
        "simultaneous": t("first_simultaneous"),
        "none": t("first_none"),
    }.get(v, str(v))


def pct(v) -> str:
    return f"{v:.0f}%" if pd.notna(v) else t("none_val")


def num(v, nd: int = 1) -> str:
    return f"{v:.{nd}f}" if pd.notna(v) else t("none_val")


def map_name(name: str | None) -> str:
    """'de_dust2' -> 'Dust2' - one spelling everywhere (ui.fmt.map_display)."""
    return _fmt.map_display(name)


def weapon_name(w) -> str:
    """'Ak47' -> 'AK-47' - the kill-feed name (ui.fmt.weapon_name)."""
    return _fmt.weapon_name(w)
