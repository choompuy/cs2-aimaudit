"""What "the last N matches" counts: per mode, and per map for the map blocks."""

from server.schemas import FilterSpec
from server.viewmodels.dashboard import build_dashboard_bundle

BENCH = {"version": 2, "metrics": {}, "text": {}}


def _library(games):
    entries, stats = [], {}
    for index, (map_name, mode) in enumerate(games):
        key = f"d{index}"
        entries.append({"id": key, "name": key, "file": f"{key}.dem", "match": {"provider": "steam", "mode": mode}})
        stats[key] = {"me_sid": "1", "me_name": "me", "map": map_name, "rounds": 24, "result": "win",
                      "kills": 20, "deaths": 10, "played_at": f"2026-12-{index + 1:02d}T12:00:00+00:00"}
    return entries, stats


def _bundle(games, **filters):
    entries, stats = _library(games)
    spec = FilterSpec(period="last_n", last_n=2, **filters)
    return build_dashboard_bundle(spec, entries=entries, player="1", stats_of=lambda e: stats[e["id"]], benchmarks=BENCH)


GAMES = [("de_inferno", "Premier"), ("de_inferno", "Premier"), ("de_dust2", "Premier"), ("de_dust2", "Competitive"),
         ("de_dust2", "Premier"), ("de_nuke", "Wingman")]


def test_every_map_gets_its_own_last_matches():
    bundle = _bundle(GAMES)
    assert bundle["counts"]["matches"] == 2  # the overall window: the two newest 5v5
    assert {row["map"]: row["n"] for row in bundle["by_map"]} == {"de_inferno": 2, "de_dust2": 2}
    assert len(bundle["map_matches"]) == 4
    assert bundle["scope"] == {"kinds": ["competitive", "premier"], "last_n": 2, "from": "2026-12-04", "to": "2026-12-05"}


def test_the_last_matches_are_counted_inside_the_picked_mode():
    bundle = _bundle(GAMES, kinds=("premier",))
    assert [row["demo_id"] for row in bundle["matches"]] == ["d2", "d4"]
    assert _bundle(GAMES, kinds=("wingman",))["counts"]["matches"] == 1
    assert {k["id"]: k["count"] for k in bundle["filter_options"]["kinds"]} == {"premier": 4, "competitive": 1, "wingman": 1}
