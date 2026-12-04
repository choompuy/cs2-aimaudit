"""The Utility page: the grenades of both teams. Per team a share bar of what it threw
(flashes, smokes, HEs, molotovs, decoys) and a table per player: throws, flashes,
grenade damage, utility left unused at death (core.utility). The tables share one
sort and one scale, like the Overview."""

import html

import numpy as np
import streamlit as st

import core
import state
from context import memo
from core.nades import KINDS

from ui import icons, schema
from ui.format import short_name
from views.overview import _SIDE_MD, _md


def _div(a, b):
    """a / b per row; None where b is 0 or unknown (the table shows a dash)."""
    out = []
    for x, y in zip(a, b, strict=True):
        try:
            out.append(float(x) / float(y) if y and np.isfinite(y) and np.isfinite(x) else None)
        except (TypeError, ValueError):
            out.append(None)
    return out


# the kill-feed silhouette of every kind (ui.icons keys; the CT incendiary counts as
# a molotov)
_KIND_ICON = {
    "flash": "flashbang",
    "smoke": "smokegrenade",
    "he": "hegrenade",
    "molotov": "molotov",
    "decoy": "decoy",
}


def _kind_mark(t, k: str) -> str:
    """The kind's icon (tinted by CSS), or its name when the icon set is missing."""
    ic = icons.icon(_KIND_ICON[k])
    if not ic:
        return html.escape(t(f"ut_kind_{k}"))
    w = 1.05 * ic["w"] / ic["h"]  # rem, at the CSS height
    return f'<i style="--ic:url({ic["uri"]});width:{w:.2f}rem"></i>'


def _share_bar(t, counts: dict[str, int]) -> None:
    """One stacked bar of the kinds a team threw: the kind's icon and count on every
    part, the name and share in its tooltip."""
    total = sum(counts.values())
    if not total:
        st.caption(t("ut_none"))
        return
    parts = "".join(
        f'<span class="aa-nade-{k}" style="flex:{n} 1 0" '
        f'title="{html.escape(t(f"ut_kind_{k}"))}: {n} · {100 * n / total:.0f}%">'
        f"{_kind_mark(t, k)}{n}</span>"
        for k, n in counts.items()
        if n
    )
    st.html(f'<div class="aa-nades-bar">{parts}</div>')


def _head(t, title_md: str, total: int, key: str) -> None:
    """team_x ............ 155 thrown (title_md: markdown, may be empty)"""
    with st.container(horizontal=True, vertical_alignment="center", key=key):
        if title_md:
            st.markdown(title_md, width="content")
        st.space("stretch")
        st.caption(t("ut_total", n=total), width="content")


def _table_of(ctx):
    return core.utility_table(ctx.demo, ctx.filters)


def render(ctx) -> None:
    """Draw the Utility page."""
    t = ctx.t
    me = ctx.me
    demo = ctx.demo
    filters = ctx.filters
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader(t("ut_title"), help=t("ut_caption"))
        mode = st.segmented_control(
            t("ov_mode"),
            ["team", "players"],
            default="team",
            format_func=lambda v: t(f"ov_mode_{v}"),
            key="ut_mode",
            required=True,
            label_visibility="collapsed",
            persist_state="session",
        )
        full = st.toggle(t("all_columns"), key="ut_full", persist_state="session")
    if filters.side or filters.rounds or filters.rounds_set:
        st.caption(t("ut_scope_note"))
    if not core.utility_known(demo):
        st.info(t("ut_unknown"))
        return

    ut = memo(ctx, "utility", _table_of)
    names = ctx.name_of or {}
    ut = ut.assign(
        player=ut["sid"].map(lambda s: str(names.get(s, s))),
        _team=ut["sid"].map(lambda s: demo.team_start.get(s, "?")),
    )
    ut = ut.assign(_n=ut["player"].str.casefold())
    team_order = ["T", "CT"] + sorted(set(ut["_team"]) - {"T", "CT"})
    # the team names of the Overview: team_<first player by name>
    captain = ut.sort_values("_n").groupby("_team", sort=False)["player"].first()
    team_name = {k: "team_" + short_name(p, 16) for k, p in captain.items()}
    # the most useful first: grenade damage + enemies flashed, then the throws
    ut = ut.assign(_score=ut["util_dmg"] + 10 * ut["enemies_flashed"]).sort_values(
        ["_score", "thrown", "_n"], ascending=[False, False, True]
    ).reset_index(drop=True)

    cells = {
        "player": [short_name(p) for p in ut["player"]],
        "player_raw": ut["player"].to_numpy(),
        "team_raw": ut["_team"].to_numpy(),
        "u_thrown": ut["thrown"].to_numpy(),
        **{f"u_{k}": ut[k].to_numpy() for k in KINDS},
        "u_upr": _div(ut["thrown"], ut["rounds"]),
        "u_ef": ut["enemies_flashed"].to_numpy(),
        "u_efpf": _div(ut["enemies_flashed"], ut["flash"]),
        "u_blind": _div(ut["enemy_blind_s"], ut["enemies_flashed"]),
        "u_fa": ut["flash_assists"].to_numpy(),
        "u_tf": ut["team_flashed"].to_numpy(),
        "u_tblind": ut["team_blind_s"].to_numpy(),
        "u_ud": ut["util_dmg"].to_numpy(),
        "u_he_dmg": ut["he_dmg"].to_numpy(),
        "u_fire_dmg": ut["fire_dmg"].to_numpy(),
        "u_he_avg": _div(ut["he_dmg"], ut["he"]),
        "u_tud": ut["team_util_dmg"].to_numpy(),
        "u_unused_n": ut["unused"].to_numpy(),
        "u_unused": _div(ut["unused_value"], ut["deaths_held"]),
    }

    def _table(rows_idx: list[int], key: str) -> None:
        sids = [ut["sid"][i] for i in rows_idx]

        def _pick(i):
            """Grid row click -> select that player (callback, runs before widgets)."""
            if 0 <= i < len(sids):
                state.ME.set(sids[i])

        schema.table(
            "utility",
            {k: [v[i] for i in rows_idx] for k, v in cells.items()},
            key=key,
            selected=sids.index(me) if me in sids else None,
            on_click=_pick,
            all_columns=full,
            scale_rows=cells,
            sync="utility",
            tint=True,
        )

    teams = [k for k in team_order if k in set(ut["_team"])]

    def _counts(idx) -> dict[str, int]:
        return {k: int(ut[k].iloc[idx].sum()) for k in KINDS}

    if mode == "players":
        who = ""
        if set(teams) == {"T", "CT"}:
            # who is who: the two teams in their row colours
            who = " · ".join(f":{_SIDE_MD[k]}-badge[{_md(team_name[k])}]" for k in teams)
        allc = _counts(list(range(len(ut))))
        _head(t, who, sum(allc.values()), "ut_head_all")
        _share_bar(t, allc)
        _table(list(range(len(ut))), "ut_grid")
    else:
        for team in teams:
            idx = [i for i, k in enumerate(ut["_team"]) if k == team]
            cnt = _counts(idx)
            _head(t, f"#### {_md(team_name[team])}", sum(cnt.values()), f"ut_head_{team}")
            _share_bar(t, cnt)
            _table(idx, f"ut_grid_{team}")
    st.caption(t("ut_hint"))
