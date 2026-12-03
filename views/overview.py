"""The Overview page: both teams, by team (a score line and a table per team) or by
players (one table, the team as the row colour). The tables share one sort."""

import re

import streamlit as st

import core
import state
from context import get_round_outcomes

from ui import icons
from ui import schema
from ui.format import short_name

# the team colours: the stripe tones of tables.toml [table.overview] (T starters
# warning, CT starters info), as Streamlit markdown colours
_SIDE_MD = {"T": "yellow", "CT": "blue"}


def _md(s: str) -> str:
    """A player-made name as literal markdown text (team_x must not turn italic)."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|~<>:$])", r"\\\1", s)


def _col(frame, name: str, fill=None):
    """A summary column as an array (``fill`` everywhere when the summary lacks it)."""
    if name in frame.columns:
        return frame[name].to_numpy()
    return [fill] * len(frame)


def _scope_rounds(demo, f) -> set[int] | None:
    """The rounds the Rounds filter keeps (None: all of them)."""
    if f.rounds is None and not f.rounds_set:
        return None
    rs = {r for r in demo.sides if isinstance(r, int)}
    if f.rounds is not None:
        lo, hi = f.rounds
        rs = {r for r in rs if lo <= r <= hi}
    if f.rounds_set:
        rs &= set(f.rounds_set)
    return rs


def _score_line(t, team: str, name: str, sc: dict, opp: int) -> None:
    """[score] team_name ............ [CT 5] → [T 3]: the rounds the team won in the
    current filter, then per side stretch (halves, overtimes) in round order."""
    won = sc["score"]
    num = f":green[{won}]" if won > opp else str(won)
    parts = " → ".join(
        f":{_SIDE_MD.get(side, 'gray')}-badge[{side} · {n}]" for side, n in sc["parts"]
    )
    with st.container(
        horizontal=True, vertical_alignment="center", key=f"ov_head_{team}"
    ):
        st.markdown(f"#### {num} &nbsp; {_md(name)}")
        st.space("stretch")
        if parts:
            st.markdown(parts, help=t("ov_parts_help"), width="content")


def render(ctx) -> None:
    """Draw the Overview page."""
    t = ctx.t
    me = ctx.me
    summary = ctx.summary
    filters = ctx.filters
    demo = ctx.demo
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader(t("ov_title"), help=t("ov_caption"))
        mode = st.segmented_control(
            t("ov_mode"),
            ["team", "players"],
            default="team",
            format_func=lambda v: t(f"ov_mode_{v}"),
            key="ov_mode",
            required=True,
            label_visibility="collapsed",
            persist_state="session",
        )
        ov_full = st.toggle(t("all_columns"), key="ov_full", persist_state="session")
    if filters.side or filters.rounds or filters.rounds_set:
        st.caption(t("ov_scope_note"))

    # the two teams for the whole match (not the side of the moment), the T starters
    # first; each is named after its first player by name, like team_<captain> on
    # FACEIT. Inside a team (and in the one-table mode) the best Rating comes first:
    # the table's unsorted order (a third header click returns to it)
    start = summary["sid"].map(lambda s: demo.team_start.get(s, "?"))
    team_order = ["T", "CT"] + sorted(set(start) - {"T", "CT"})
    rating = (
        summary["rating"] if "rating" in summary.columns
        else summary["kd_ratio"]
    )
    ov = summary.assign(
        _team=start,
        _n=summary["player"].astype(str).str.casefold(),
        _t=start.map(
            lambda x: team_order.index(x) if x in team_order else len(team_order)
        ),
        _r=rating,
    )
    captain = ov.sort_values("_n").groupby("_team", sort=False)["player"].first()
    ov = (
        ov.sort_values(["_r", "kills", "_n"], ascending=[False, False, True], na_position="last")
        .reset_index(drop=True)
    )
    team_name = {k: "team_" + short_name(p, 16) for k, p in captain.items()}
    outcomes = get_round_outcomes(ctx.path, ctx.mtime)
    winners = {n: o["winner"] for n, o in outcomes.items() if o["winner"]}
    scores = core.team_scores(
        demo, winners, _scope_rounds(demo, filters), filters.side
    )

    bw_vals, bw_labels, bw_icons = icons.weapon_cells(ov["best_weapon"])
    dt_vals, dt_labels, dt_icons = icons.weapon_cells(ov["died_to"])
    cells = {
        "player": [short_name(p) for p in ov["player"]],
        "player_raw": ov["player"].astype(str).to_numpy(),
        "team_raw": ov["_team"].to_numpy(),
        "kdr": ov["kd_ratio"].to_numpy(),
        "kills": ov["kills"].to_numpy(),
        "deaths": ov["deaths"].to_numpy(),
        # the scoreboard's round columns (core.roundstats; follow Side / Rounds)
        "rating": _col(ov, "rating"),
        "assists": _col(ov, "assists"),
        "adr": _col(ov, "adr"),
        "kast": _col(ov, "kast"),
        "mk_multi": _col(ov, "mk_multi"),
        "clutch_wa": [
            f"{int(w)}/{int(a)}" if a else "—"
            for w, a in zip(_col(ov, "clutch_won", 0), _col(ov, "clutch_att", 0), strict=True)
        ],
        "clutch_sort": [
            w / a if a else None
            for w, a in zip(_col(ov, "clutch_won", 0), _col(ov, "clutch_att", 0), strict=True)
        ],
        "shots": ov["shots"].to_numpy(),
        "hits": ov["hits"].to_numpy(),
        "accuracy": ov["accuracy"].to_numpy(),
        "hs_hits": ov["hs_hits"].to_numpy(),
        "hs_kills": ov["hs_kills"].to_numpy(),
        "moving": ov["moving"].to_numpy(),
        "risky": ov["risky"].to_numpy(),
        "first_shot": ov["first_shot"].to_numpy(),
        "first_acc": ov["first_acc"].to_numpy(),
        "open_rate": ov["open_rate"].to_numpy(),
        "aim_err": ov["aim_err"].to_numpy(),
        "duration": ov["duration"].to_numpy(),
        "best_weapon": bw_vals,
        "died_to": dt_vals,
        "best_weapon_disp": bw_labels,
        "died_to_disp": dt_labels,
    }
    every = {**bw_icons, **dt_icons}

    def _table(rows_idx: list[int], key: str) -> None:
        sids = [ov["sid"][i] for i in rows_idx]

        def _pick(i):
            """Grid row click -> select that player (callback, runs before widgets)."""
            if 0 <= i < len(sids):
                state.ME.set(sids[i])

        schema.table(
            "overview",
            {k: [v[i] for i in rows_idx] for k, v in cells.items()},
            key=key,
            selected=sids.index(me) if me in sids else None,
            on_click=_pick,
            all_columns=ov_full,
            icons=every,
            # one scale and one sort for every part of the page
            scale_rows=cells,
            sync="overview",
            tint=True,  # the team colour on the player cell
        )

    teams = [k for k in team_order if k in set(ov["_team"])]
    if mode == "players":
        # who is who: the two teams and the score, in their row colours
        if set(teams) == {"T", "CT"}:
            a, b = teams
            st.markdown(
                f":{_SIDE_MD[a]}-badge[{_md(team_name[a])}] "
                f"**{scores[a]['score']} : {scores[b]['score']}** "
                f":{_SIDE_MD[b]}-badge[{_md(team_name[b])}]"
            )
        _table(list(range(len(ov))), "ov_grid")
    else:
        for team in teams:
            idx = [i for i, k in enumerate(ov["_team"]) if k == team]
            if team in scores:
                other = next((k for k in scores if k != team), team)
                _score_line(t, team, team_name[team], scores[team], scores[other]["score"])
            else:
                st.markdown(f"#### {_md(team_name[team])}")
            _table(idx, f"ov_grid_{team}")
    st.caption(t("ov_click_hint"))
