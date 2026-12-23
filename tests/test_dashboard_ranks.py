from types import SimpleNamespace

from server.api import dashboard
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
