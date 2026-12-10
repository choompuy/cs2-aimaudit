"""The one value formatter: every number the app shows goes through here,
plus the display-name dictionaries (weapons, maps) and the RU/EN plural helper.

Rules:
- K/D and ratings: 2 decimals; percentages: 0-1 decimals; angles: 1 decimal;
 seconds: 2 decimals; money: integers.
- No raw float ever reaches the page: fmt_ratio/fmt_pct/fmt_deg/fmt_s/fmt_money
 are the only door, and they print '—' for NaN.
- Names: weapons and maps display through the dictionaries below - one place,
 no ad-hoc .title() calls left in the views.
- Plural: one helper for RU and EN, so "1 losses" never ships again .
"""

from __future__ import annotations

import math
import unicodedata

# ------------------------------------------------------------- the numbers
_NONE = "—"


def _num(v, nd: int, sign: bool = False, plus: bool = False) -> str:
    """The one float-to-string door: NaN/None -> the dash, else fixed decimals."""
    if v is None:
        return _NONE
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    if math.isnan(x) or math.isinf(x):
        return _NONE
    if sign:
        return f"{x:+.{nd}f}"
    return f"{x:.{nd}f}" + ("+" if plus and x > 0 else "")


def fmt_ratio(v, nd: int = 2) -> str:
    """K/D, ratings, per-round rates: 2 decimals by default."""
    return _num(v, nd)


def fmt_pct(v, nd: int = 0) -> str:
    """A percentage 0-100 with 0-1 decimals."""
    return _num(v, nd) + "%"


def fmt_deg(v, nd: int = 1) -> str:
    """An angle in degrees."""
    return _num(v, nd) + "°"


def fmt_s(v, nd: int = 2) -> str:
    """A duration in seconds."""
    return _num(v, nd) + " s"


def fmt_int(v) -> str:
    """A count (n, shots, rounds): integer, never 12.0."""
    if v is None:
        return _NONE
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    if math.isnan(x) or math.isinf(x):
        return _NONE
    return f"{x:.0f}"


def fmt_money(v) -> str:
    """A $ amount: integer dollars."""
    return "$" + fmt_int(v)


def fmt_signed(v, nd: int = 2, unit: str = "") -> str:
    """A delta with its sign: '+1.24', '-0.50'."""
    if v is None:
        return _NONE
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    if math.isnan(x) or math.isinf(x):
        return _NONE
    return f"{x:+.{nd}f}{unit}"


def fmt_val(v, nd: int = 2, unit: str = "") -> str:
    """A generic value with decimals and a unit (the views' escape hatch -
 prefer the named helpers above)."""
    return _num(v, nd) + unit


# --------------------------------------------------------------- the names
# version of its raw name.
_WEAPON_NAMES = {
    "ak47": "AK-47",
    "m4a4": "M4A4",
    "m4a1_silencer": "M4A1-S",
    "m4a1": "M4A4",
    "awp": "AWP",
    "ssg08": "SSG 08",
    "sg553": "SG 553",
    "aug": "AUG",
    "galilar": "Galil AR",
    "galil": "Galil AR",
    "famas": "FAMAS",
    "glock": "Glock-18",
    "glock18": "Glock-18",
    "usp_silencer": "USP-S",
    "usp": "USP-S",
    "hkp2000": "P2000",
    "p250": "P250",
    "elite": "Dual Berettas",
    "deagle": "Desert Eagle",
    "revolver": "R8 Revolver",
    "five-seven": "Five-SeveN",
    "fiveseven": "Five-SeveN",
    "cz75a": "CZ75-Auto",
    "tec9": "Tec-9",
    "mac10": "MAC-10",
    "mp9": "MP9",
    "mp7": "MP7",
    "mp5sd": "MP5-SD",
    "ump45": "UMP-45",
    "p90": "P90",
    "bizon": "PP-Bizon",
    "nova": "Nova",
    "xm1014": "XM1014",
    "mag7": "MAG-7",
    "sawedoff": "Sawed-Off",
    "m249": "M249",
    "negev": "Negev",
    "taser": "Zeus x27",
    "flashbang": "Flashbang",
    "smokegrenade": "Smoke",
    "hegrenade": "HE Grenade",
    "molotov": "Molotov",
    "incgrenade": "Incendiary",
    "decoy": "Decoy",
    "knife": "Knife",
    "knife_t": "Knife",
    "bayonet": "Knife",
}


def weapon_name(w) -> str:
    """The kill-feed display name of a weapon ('ak47' -> 'AK-47')."""
    if w is None:
        return ""
    raw = str(w)
    key = raw.lower().replace("weapon_", "")
    if key in _WEAPON_NAMES:
        return _WEAPON_NAMES[key]
    return raw.replace("_", " ").strip() or raw


def map_display(name) -> str:
    """The display name of a map; '' for empty, unknown names tidied."""
    if not name:
        return ""
    raw = str(name)
    if raw.startswith("de_"):
        raw = raw[3:]
    return raw.replace("_", " ").title()


# ----------------------------------------------------------------- plural
def plural(n: int, one: str, few: str, many: str) -> str:
    """The RU plural form of a noun for n: один матЧ / 2-4 матчА / 5+ матчЕЙ.
 EN callers pass the same string three times or use plural_en."""
    n = int(n)
    n100, n10 = n % 100, n % 10
    if n100 in (11, 12, 13, 14):
        return many
    if n10 == 1:
        return one
    if 2 <= n10 <= 4:
        return few
    return many


def plural_en(n: int, one: str, many: str) -> str:
    """The EN plural form: '1 loss' / '7 losses'."""
    return one if int(n) == 1 else many


def n_matches(n: int, lang: str) -> str:
    """'8 матчей' / '8 matches', pluralized ."""
    if lang == "ru":
        return f"{n} {plural(n, 'матч', 'матча', 'матчей')}"
    return f"{n} {plural_en(n, 'match', 'matches')}"


def n_losses(n: int, lang: str) -> str:
    """'1 loss' / '1 поражение' - the case the screenshot showed wrong."""
    if lang == "ru":
        return f"{n} {plural(n, 'поражение', 'поражения', 'поражений')}"
    return f"{n} {plural_en(n, 'loss', 'losses')}"


def n_wins(n: int, lang: str) -> str:
    if lang == "ru":
        return f"{n} {plural(n, 'победа', 'победы', 'побед')}"
    return f"{n} {plural_en(n, 'win', 'wins')}"


def n_duels(n: int, lang: str) -> str:
    if lang == "ru":
        return f"{n} {plural(n, 'дуэль', 'дуэли', 'дуэлей')}"
    return f"{n} {plural_en(n, 'duel', 'duels')}"


def n_ties(n: int, lang: str) -> str:
    if lang == "ru":
        return f"{n} {plural(n, 'ничья', 'ничьи', 'ничьих')}"
    return f"{n} {plural_en(n, 'tie', 'ties')}"


# ------------------------------------------------------------ player names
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
