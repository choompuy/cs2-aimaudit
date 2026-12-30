from types import SimpleNamespace

from server.api import dashboard
from server.schemas import FilterSpec
from server.services import library_ranks


def test_rank_history_uses_selected_player_and_separates_rank_types(monkeypatch):
    matches = [
        {"demo_id": "a", "map": "mirage", "played_at": "2026-01-01", "kind": "manual"},
        {"demo_id": "b", "map": "nuke", "played_at": "2026-01-02", "kind": "competitive"},
        {"demo_id": "c", "map": "nuke", "played_at": "2026-01-03", "kind": "faceit"},
        {"demo_id": "d", "map": "nuke", "played_at": "2026-01-04", "kind": "premier"},
    ]
    monkeypatch.setattr(dashboard, "build_dashboard_bundle", lambda spec: {"player": "123", "matches": matches})
    monkeypatch.setattr("store.list_demos", lambda: [{"id": key} for key in "abcd"])
    monkeypatch.setattr(library_ranks, "schedule", lambda jobs, entries: True)
    ranks = {"a": {"type": 11, "new": 12000}, "b": {"type": 12, "new": 8},
             "c": {"type": 12, "new": 9}}
    monkeypatch.setattr(library_ranks, "read_ranks", lambda entry: {"123": ranks[entry["id"]]} if entry["id"] in ranks else {})
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(jobs=None)))
    result = dashboard.dashboard_ranks(request, None)
    assert result["pending"]
    assert [(row["demo_id"], row["kind"], row["value"]) for row in result["rows"]] == [
        ("a", "premier", 12000), ("b", "competitive", 8), ("d", "premier", 12000),
    ]
    assert result["rows"][-1]["inferred"]


def test_unranked_premier_match_uses_history_before_period(monkeypatch):
    import core.matchstats as matchstats

    matches = [{"demo_id": "current", "map": "cache", "played_at": "2026-12-18T13:00:00+00:00",
                "kind": "competitive"}]
    monkeypatch.setattr(dashboard, "build_dashboard_bundle", lambda spec: {"player": "123", "matches": matches})
    monkeypatch.setattr("store.list_demos", lambda: [{"id": "old"}, {"id": "current"}])
    monkeypatch.setattr("store.demo_path", lambda entry: entry["id"])
    monkeypatch.setattr(matchstats, "read_cached", lambda path: {"played_at": "2026-11-21T09:00:00+00:00"})
    monkeypatch.setattr(library_ranks, "schedule", lambda jobs, entries: False)
    monkeypatch.setattr(library_ranks, "read_ranks", lambda entry: {
        "123": {"type": 11, "new": 23682}
    } if entry["id"] == "old" else {"456": {"type": 11, "new": 22000}})
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(jobs=None)))
    row = dashboard.dashboard_ranks(request, None)["rows"][0]
    assert row["kind"] == "premier" and row["value"] == 23682 and row["inferred"]


def test_each_ladder_keeps_its_own_last_matches(monkeypatch):
    """Two newest matches being Premier must not empty the Competitive chart."""
    games = [("a", "mirage", "competitive"), ("b", "nuke", "competitive"), ("c", "nuke", "premier"), ("d", "nuke", "premier")]
    matches = [{"demo_id": key, "map": m, "kind": kind, "played_at": f"2026-01-0{i + 1}"} for i, (key, m, kind) in enumerate(games)]
    asked = []

    def bundle(spec):
        asked.append(spec.period)
        return {"player": "123", "matches": matches}

    monkeypatch.setattr(dashboard, "build_dashboard_bundle", bundle)
    monkeypatch.setattr("store.list_demos", lambda: [{"id": key} for key in "abcd"])
    monkeypatch.setattr(library_ranks, "schedule", lambda jobs, entries: False)
    types = {"a": 12, "b": 12, "c": 11, "d": 11}
    monkeypatch.setattr(library_ranks, "read_ranks", lambda entry: {"123": {"type": types[entry["id"]], "new": 5}})
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(jobs=None)))
    rows = dashboard.dashboard_ranks(request, FilterSpec(period="last_n", last_n=1))["rows"]
    assert asked == ["all"]  # the overall window is not applied to the ladders
    # competitive ranks are per map, so each map has its own newest one
    assert [row["demo_id"] for row in rows] == ["a", "b", "d"]


def test_faceit_unranked_carries_last_level(monkeypatch):
    """FACEIT level 0 means unranked: the last known level carries forward
    and the row is marked inferred, like a missing Valve rank update."""
    from datetime import UTC, datetime

    import sources
    from sources.model import DemoState, MatchRecord

    matches = [
        {"demo_id": "f1", "map": "mirage", "played_at": "2026-01-01", "kind": "faceit"},
        {"demo_id": "f2", "map": "nuke", "played_at": "2026-01-02", "kind": "faceit"},
    ]
    entries = [
        {"id": "f1", "match": {"provider": "faceit", "match_id": "m1"}},
        {"id": "f2", "match": {"provider": "faceit", "match_id": "m2"}},
    ]
    levels = {
        "f1": {"levels": {"123": 7}, "elo": {"123": 2100}},
        "f2": {"levels": {"123": 0}, "elo": {"123": 2050}},
    }
    record = MatchRecord(
        provider="faceit", match_id="m3",
        played_at=datetime(2026, 1, 3, tzinfo=UTC), map_name="ancient",
        mode="FACEIT", score=(13, 9), result="win", demo=DemoState.READY,
        page_url="https://www.faceit.com/en/cs2/room/m3",
        extra={"account": "123", "level": 0},
    )
    monkeypatch.setattr(dashboard, "build_dashboard_bundle", lambda spec: {"player": "123", "matches": matches})
    monkeypatch.setattr("store.list_demos", lambda: entries)
    monkeypatch.setattr("store.read_accounts", lambda: {"faceit_steam_id64": "123"})
    monkeypatch.setattr(library_ranks, "schedule", lambda jobs, entries: False)
    monkeypatch.setattr(library_ranks, "read_faceit", lambda entry: levels.get(entry["id"], {}))
    monkeypatch.setattr(library_ranks, "read_ranks", lambda entry: {})
    monkeypatch.setattr(sources, "read_cache", lambda provider: [record] if provider == "faceit" else [])
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(jobs=None)))
    rows = dashboard.dashboard_ranks(request, FilterSpec(period="all"))["rows"]
    assert [(row["demo_id"], row["value"], row["inferred"]) for row in rows] == [
        ("f1", 7, False), ("f2", 7, True), (None, 7, True),
    ]
    assert rows[-1]["page_url"] == "https://www.faceit.com/en/cs2/room/m3"


def test_rankless_head_backfills_first_known_and_zero_without_any(monkeypatch):
    """Matches before the first rank update take the first known rank; a ladder
    with no rank data at all plots as 0. Applies to Valve ladders too."""
    import sources

    matches = [
        {"demo_id": "p1", "map": "nuke", "played_at": "2026-01-01", "kind": "premier"},
        {"demo_id": "p2", "map": "nuke", "played_at": "2026-01-02", "kind": "premier"},
        {"demo_id": "p3", "map": "nuke", "played_at": "2026-01-03", "kind": "premier"},
        {"demo_id": "c1", "map": "mirage", "played_at": "2026-01-01", "kind": "competitive"},
        {"demo_id": "c2", "map": "mirage", "played_at": "2026-01-02", "kind": "competitive"},
    ]
    monkeypatch.setattr(dashboard, "build_dashboard_bundle", lambda spec: {"player": "123", "matches": matches})
    monkeypatch.setattr("store.list_demos", lambda: [{"id": key} for key in "p1 p2 p3 c1 c2".split()])
    monkeypatch.setattr(library_ranks, "schedule", lambda jobs, entries: False)
    monkeypatch.setattr(library_ranks, "read_faceit", lambda entry: {})

    def ranks(entry):
        if entry["id"] == "p2":
            return {"123": {"type": 11, "new": 15000}}
        return {}

    monkeypatch.setattr(library_ranks, "read_ranks", ranks)
    monkeypatch.setattr(library_ranks, "read_mode", lambda entry: None)
    monkeypatch.setattr(sources, "read_cache", lambda provider: [])
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(jobs=None)))
    rows = dashboard.dashboard_ranks(request, FilterSpec(period="all"))["rows"]
    by_id = {row["demo_id"]: row for row in rows}
    # premier: head backfills the first known rank, the tail carries it forward
    assert (by_id["p1"]["value"], by_id["p1"]["inferred"]) == (15000, True)
    assert (by_id["p2"]["value"], by_id["p2"]["inferred"]) == (15000, False)
    assert (by_id["p3"]["value"], by_id["p3"]["inferred"]) == (15000, True)
    # competitive: no rank anywhere -> 0
    assert (by_id["c1"]["value"], by_id["c1"]["inferred"]) == (0, True)
    assert (by_id["c2"]["value"], by_id["c2"]["inferred"]) == (0, True)
