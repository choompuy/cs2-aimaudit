"""Looking at another player on the Dashboard keeps the user's own numbers."""

import core.aggregate as aggregate
import store


def test_another_players_stats_are_kept_beside_the_users_own(monkeypatch, tmp_path):
    monkeypatch.setattr(store.caches, "matchstats_dir", lambda: str(tmp_path))
    monkeypatch.setattr(store.caches, "parse_key", lambda path: "key")
    store.write_matchstats("demo.dem", "v1", {"me_sid": "1"})
    store.write_matchstats("demo.dem", "v1", {"me_sid": "2"}, "2")
    assert store.read_matchstats("demo.dem", "v1")["me_sid"] == "1"
    assert store.read_matchstats("demo.dem", "v1", "2")["me_sid"] == "2"
    store.write_matchstats("demo.dem", "v2", {"me_sid": "1"})  # older versions go
    assert sorted(p.name for p in tmp_path.iterdir()) == ["key-v2.json"]


def test_players_who_show_up_again_can_be_picked():
    roster = {"1": "me", "2": "mate", "3": "once"}
    stats = {
        "a": {"me_sid": "1", "me_name": "me", "rounds": 24, "roster": roster},
        "b": {"me_sid": "1", "me_name": "me", "rounds": 24, "roster": {"1": "me", "2": "mate"}},
    }
    entries = [{"id": key, "name": key} for key in stats]
    own = aggregate.build_frames(entries, "1", lambda e: stats[e["id"]])
    assert list(own.players) == ["1", "2"]
    # "3" played one match only: the other is not waiting to be computed for them
    assert aggregate.build_frames(entries, "3", lambda e: stats[e["id"]]).pending == ["a"]
