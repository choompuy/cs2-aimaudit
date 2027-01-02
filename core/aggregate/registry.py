"""The metric registry and the thresholds shared by every aggregate."""

from __future__ import annotations


#        "per_round" -> sum(num) / sum(rounds)
METRICS: dict[str, dict] = {
    "kd": {"label": "m_kd", "help": "m_kd_help", "kind": "ratio", "best": "high", "fmt": "{:.2f}", "unit": ""},
    "adr": {"label": "col_adr", "help": "col_adr_help", "kind": "wmean", "by": "rounds", "best": "high", "fmt": "{:.0f}", "unit": ""},
    "hs_pct": {"label": "col_hs_kills", "help": "col_hs_kills_help", "kind": "pct", "num": "hs_kills", "den": "kills", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "accuracy": {"label": "m_acc", "help": "m_acc_help", "kind": "pct", "num": "hits", "den": "shots", "best": "high", "fmt": "{:.1f}", "unit": "%"},
    "open_win_pct": {"label": "m_open_rate", "help": "m_open_rate_help", "kind": "pct", "num": "open_wins", "den": "open_attempts", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "first_acc": {"label": "m_first_acc", "help": "m_first_acc_help", "kind": "pct", "num": "first_hits", "den": "first_shots", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "win_rate": {"label": "dash_win_rate", "help": "dash_win_rate_help", "kind": "pct", "num": "wins", "den": "n", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "aim_err": {"label": "m_err", "help": "m_err_help", "kind": "duel_median", "col": "err", "best": "low", "fmt": "{:.1f}", "unit": "°"},
    "duration": {"label": "m_dur", "help": "m_dur_help", "kind": "duel_median", "col": "dur", "best": "low", "fmt": "{:.2f}", "unit": "s"},
    "rating": {"label": "dash_rating", "help": "dash_rating_help", "kind": "rating", "best": "high", "fmt": "{:.2f}", "unit": ""},
    "kast": {"label": "dash_kast", "help": "dash_kast_help", "kind": "pct", "num": "kast_rounds", "den": "rounds", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "kpr": {"label": "dash_kpr", "help": "dash_kpr_help", "kind": "per_round", "num": "kills", "best": "high", "fmt": "{:.2f}", "unit": ""},
    "round_win": {"label": "dash_round_win", "help": "dash_round_win_help", "kind": "pct", "num": "rounds_won", "den": "rounds", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "mk_pct": {"label": "dash_mk_pct", "help": "dash_mk_pct_help", "kind": "pct", "num": "mk_multi", "den": "rounds", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "clutch_pct": {"label": "dash_clutch_pct", "help": "dash_clutch_pct_help", "kind": "pct", "num": "clutch_won", "den": "clutch_att", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "traded_pct": {"label": "dash_traded_pct", "help": "dash_traded_pct_help", "kind": "pct", "num": "traded_deaths", "den": "deaths", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "cs_pct": {"label": "dash_cs_pct", "help": "dash_cs_pct_help", "kind": "pct", "num": "still_shots", "den": "speed_shots", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "onhead": {"label": "m_onhead", "help": "m_onhead_help", "kind": "duel_pct", "col": "oh", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "settle": {"label": "m_settle", "help": "m_settle_help", "kind": "list_median", "col": "settle", "best": "low", "fmt": "{:.0f}", "unit": " ms"},
    "flick": {"label": "m_swing_med", "help": "m_swing_med_help", "kind": "list_median", "col": "flick", "best": "low", "fmt": "{:.0f}", "unit": " ct"},
    "apr": {"label": "dash_apr", "help": "dash_apr_help", "kind": "per_round", "num": "assists", "best": "high", "fmt": "{:.2f}", "unit": ""},
}


MIN_N_DUELS = 15


MIN_N_MATCHES = 4  # matches before a map verdict


MIN_WINDOW_MATCHES = 3


BANDS = (
    ("close", 0.0, 500.0),
    ("mid", 500.0, 1500.0),
    ("long", 1500.0, float("inf")),
)


ERR_BINS = (
    ("e1", 0.0, 1.0),
    ("e13", 1.0, 3.0),
    ("e36", 3.0, 6.0),
    ("e6", 6.0, float("inf")),
)


ERR_BAD_DEG = 3.0


CS_SPEED = 80.0


ISO_ZONE = 600.0


PLACE_MIN_N = 5  # duels a place needs before its record is called good or bad


_SIDES = ("CT", "T")
