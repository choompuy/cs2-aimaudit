"""Regression guards for the v3.1 dashboard crash pass 2:
1. scatter_quadrants(hover="map") selected the map column TWICE, so
 r["map"] was a Series and map_name's `if not name` blew up with "The
 truth value of a Series is ambiguous" - and customdata was never wired
 into the hovertemplate anyway.
2. kpi_grid did float(delta) on the FORMATTED chip string ('+0 ms',
 '-1%', '+0.0°') -> ValueError: could not convert string to float.
3. loss_causes(by="w") fell through to the ungrouped branch (by only
 accepted "map"/"s"), so the weapon frame had no 'w' column and
 _loss_split's groupby('w') raised KeyError: 'w'.
4. inject_density drew its CSS through st.html - a sandboxed iframe that
 never reaches the page - so the Компактно/Комфортно toggle did nothing.
"""

from types import SimpleNamespace

import pandas as pd
import pytest
import streamlit as st

import core.dashagg as dsg
import views.dash_common as dc
import ui.cards as ucards
import ui.layout as ulayout
from tests.test_dashv2 import _duel, _view_of


# ------------------------------------------------ 1: the utility scatter
def _scatter_df():
    return pd.DataFrame(
        {
            "map": ["de_dust2", "de_mirage", "de_nuke", "de_dust2"],
            "per_round": [1.0, 2.0, 3.0, None],
            "per_flash": [1.5, 2.5, 3.5, 9.0],
        }
    )


def test_scatter_quadrants_hover_map_does_not_crash():
    """hover="map" (the dash_utility call) must not select the map column
 twice; the hover names the map instead of being dead customdata."""
    fig = dc.scatter_quadrants(
        lambda k, **kw: k, _scatter_df(), "per_round", "per_flash",
        2.0, 2.5, "x", "y", ("a", "b", "c", "d"), hover="map",
    )
    trace = fig.data[0]
    assert list(trace.customdata) == ["Dust2", "Mirage", "Nuke"]
    assert "%{customdata}" in trace.hovertemplate


def test_scatter_quadrants_hover_other_column():
    """A non-map hover column keeps the [map name, hover value] pairs."""
    df = _scatter_df()
    df["kills"] = [10, 20, 30, 40]
    fig = dc.scatter_quadrants(
        lambda k, **kw: k, df, "per_round", "per_flash",
        2.0, 2.5, "x", "y", ("a", "b", "c", "d"), hover="kills",
    )
    trace = fig.data[0]
    assert list(trace.customdata) == [["Dust2", 10], ["Mirage", 20], ["Nuke", 30]]
    assert "%{customdata[0]}" in trace.hovertemplate


# ---------------------------------------------------- 2: the KPI arrows
def _tile(delta, delta_num=None, **kw):
    base = {
        "label": "x", "value_str": "1", "unit": "", "delta": delta,
        "delta_num": delta_num, "delta_good": None, "spark": [],
        "good_up": True, "note": "", "tip": "",
    }
    base.update(kw)
    return base


@pytest.fixture()
def cap_html(monkeypatch):
    out = []
    monkeypatch.setattr(ucards.st, "html", out.append)
    return out


def test_kpi_grid_formatted_delta_strings(monkeypatch, cap_html):
    """The exact crash shapes: '+0 ms', '-1%', '+0.0°' as chip values."""
    monkeypatch.setattr(ucards.st, "markdown", lambda *a, **k: None)
    ucards.kpi_grid([_tile("+0 ms"), _tile("-1%"), _tile("+0.0°")])
    html = "".join(cap_html)
    assert "▲" not in html
    assert html.count("≈") == 2 and html.count("▼") == 1


def test_kpi_grid_delta_num_wins(monkeypatch, cap_html):
    """delta_num (set by kpi_dict) beats re-parsing the chip string."""
    monkeypatch.setattr(ucards.st, "markdown", lambda *a, **k: None)
    ucards.kpi_grid([_tile("+2.5°", delta_num=2.5), _tile("-0.5", delta_num=-0.5)])
    html = "".join(cap_html)
    assert html.count("▲") == 1 and html.count("▼") == 1 and "≈" not in html


def test_kpi_dict_emits_delta_num():
    """kpi_dict passes BOTH the chip string and its number."""
    t = lambda k, **kw: k  # noqa: E731
    tl = dc.kpi_dict(t, "cs_pct", 55.0, delta=3.0, bench_key="", bench=None)
    assert tl["delta_num"] == 3.0 and tl["delta"] not in (None, 3.0)
    tl = dc.kpi_dict(t, "cs_pct", 55.0, delta=None, bench_key="", bench=None)
    assert tl["delta"] is None and tl["delta_num"] is None


# ------------------------------------------------- 3: the weapon split
def test_loss_causes_by_weapon():
    """by="w" returns the frame GROUPED by weapon with a 'w' column."""
    rows = (
        [_duel(res="death", first="opp", fl=True, err=9.0, spd=300, w="ak47")] * 3
        + [_duel(res="death", first="me", err=9.0, spd=30, w="ak47")] * 3
        + [_duel(res="death", first="me", err=9.0, spd=30, w="deagle")] * 4
        + [_duel(res="kill", first="me", err=1.0, spd=30, w="ak47")] * 2
    )
    g = dsg.loss_causes(_view_of(rows, matches_n=1), by="w")
    assert "w" in g.columns, g.columns.tolist()
    per = g.groupby("w")["share"].sum()
    assert set(per.index) == {"ak47", "deagle"}
    assert (per - 100.0).abs().max() < 1e-9, "each weapon's shares sum to 100%"


def test_loss_causes_by_weapon_without_column():
    """A duel pool without the weapon column: the ungrouped frame, never a
 KeyError in the caller (dash_duels._loss_split guards the column)."""
    from types import SimpleNamespace

    row = _duel(res="death", first="me", err=9.0, spd=30)
    row.pop("w")
    g = dsg.loss_causes(SimpleNamespace(duels=pd.DataFrame([row])), by="w")
    assert "w" not in g.columns  # the guard in _loss_split handles this
    assert "cause" in g.columns and len(g) == 1


# ----------------------------------------------- 4: the density mode
@pytest.fixture()
def cap_markdown(monkeypatch):
    out = []
    monkeypatch.setattr(ulayout.st, "markdown", lambda body, **kw: out.append(body))
    monkeypatch.setattr(
        ulayout.st, "html",
        lambda *a, **k: pytest.fail("st.html never reaches the page DOM"),
    )
    return out


def test_inject_density_is_always_compact(cap_markdown):
    """Compact is the one and only density mode: every run draws the compact
 rules straight into the page - never through the
 sandboxed st.html iframe, and there is no toggle left to break."""
    ulayout.inject_density()
    body = "".join(cap_markdown)
    assert "stVerticalBlock" in body and "0.75rem" in body
    assert "<script>" not in body


# ------------------------------------------- 5: the settle tick grid
class _ShootingD:
    """Just what _flick_block reads: the summary, the view's match frame."""

    def __init__(self, tickrate):
        self.s = {"cur": {"flick": 3.0, "settle": 15.0}, "delta": {}}
        self.v = SimpleNamespace(
            matches=pd.DataFrame(
                {
                    "flick": [[2.0, 4.0], [6.0], [1.0]],
                    "settle": [[10.0, 16.0], [12.0], [15.6]],
                    "tickrate": tickrate if tickrate is not None else [None] * 3,
                }
            )
        )


@pytest.fixture()
def fake_streamlit(monkeypatch):
    """Streamlit no-ops outside a run context: capture, never render."""
    from tests.fakes import FakeParser  # noqa: F401 - conftest patches core

    class _CM:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class _ST:
        def __getattr__(self, name):
            return lambda *a, **k: _CM()

    import views.dash_shooting as ds

    monkeypatch.setattr(ds, "st", _ST())
    return ds


def test_flick_block_tickrate_series(fake_streamlit, monkeypatch):
    """The crash: matches.get('tickrate') returns the COLUMN (a Series), and
 the old `tr or []` raised 'The truth value of a Series is ambiguous'."""
    import ui.cards as ucards

    seen = []
    monkeypatch.setattr(ucards.st, "html", seen.append)
    ds = fake_streamlit
    ds._flick_block(lambda k, **kw: k, _ShootingD([64.0, 64.0, 128.0]))
    assert seen, "the KPI grid drew"


def test_flick_block_tickrate_missing(fake_streamlit, monkeypatch):
    """No tickrate column at all: the 64-tick default, still no crash."""
    import ui.cards as ucards

    seen = []
    monkeypatch.setattr(ucards.st, "html", seen.append)
    d = _ShootingD(None)
    d.v.matches = d.v.matches.drop(columns=["tickrate"])
    ds = fake_streamlit
    ds._flick_block(lambda k, **kw: k, d)
    assert seen, "the KPI grid drew"
