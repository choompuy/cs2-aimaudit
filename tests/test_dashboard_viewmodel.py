from datetime import date

import numpy as np
import pandas as pd

from server.schemas import FilterSpec
from server.viewmodels.dashboard import _clean, _period, _apply_exact_distance


def test_clean_converts_numpy_pandas_and_non_finite_values():
    value = {
        "nan": np.float64(np.nan),
        "inf": np.float64(np.inf),
        "array": np.array([1, 2]),
        "frame": pd.DataFrame([{"x": 1.0}, {"x": np.nan}]),
        "date": pd.Timestamp("2026-01-02"),
    }
    assert _clean(value) == {
        "nan": None,
        "inf": None,
        "array": [1, 2],
        "frame": [{"x": 1.0}, {"x": None}],
        "date": "2026-01-02T00:00:00",
    }


def test_period_contract():
    assert _period(FilterSpec(period="all")) == (None, None, None)
    assert _period(FilterSpec(period="last_n", last_n=12))[0] == 12
    assert _period(FilterSpec(period="dates", date_from=date(2026, 1, 1), date_to=date(2026, 1, 2))) == (
        None, date(2026, 1, 1), date(2026, 1, 2)
    )


def test_exact_distance_only_filters_duel_frames():
    from core.aggregate import View

    matches = pd.DataFrame({"kills": [1, 2]})
    view = View(
        matches=matches, previous=matches.copy(),
        duels=pd.DataFrame({"d": [10, 50, 100]}),
        duels_prev=pd.DataFrame({"d": [5, 55, 105]}),
        base=matches.copy(), weapons=pd.DataFrame(),
    )
    filtered = _apply_exact_distance(view, FilterSpec(period="all", distance_min=20, distance_max=80))
    assert filtered.duels["d"].tolist() == [50]
    assert filtered.duels_prev["d"].tolist() == [55]
    assert filtered.matches.equals(view.matches)


def test_filter_options_are_derived_from_unfiltered_frames():
    from types import SimpleNamespace
    from server.viewmodels.dashboard import _filter_options

    frames = SimpleNamespace(
        matches=pd.DataFrame({"map": ["de_mirage", "de_ancient", "de_mirage"]}),
        weapons=pd.DataFrame({"w": ["ak47", "awp"]}),
        duels=pd.DataFrame({"w": ["m4a1", "awp"]}),
    )
    options = _filter_options(frames)
    assert options["maps"] == ["de_ancient", "de_mirage"]
    assert options["weapons"] == ["ak47", "awp", "m4a1"]
    assert "rifle" in options["classes"]


def test_bundle_cache_key_follows_benchmark_edits():
    from server.viewmodels.dashboard import build_dashboard_bundle, invalidate_dashboard_cache

    invalidate_dashboard_cache()
    spec = FilterSpec(period="all")
    build = lambda bench: build_dashboard_bundle(  # noqa: E731
        spec, entries=[], player="1", stats_of=lambda _: None, benchmarks=bench
    )
    first = build({"version": 1, "metrics": {}})
    assert build({"version": 1, "metrics": {}}) is first
    assert build({"version": 1, "metrics": {"rating": {"bands": [2, 1, 0]}}}) is not first
