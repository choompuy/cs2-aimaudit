import os

import store
from core import matchstats


def test_a_deleted_linked_demo_keeps_its_cached_statistics(tmp_path, monkeypatch):
    monkeypatch.setenv("AIMAUDIT_DATA_DIR", str(tmp_path / "data"))
    demo = tmp_path / "match730_1.dem"
    demo.write_bytes(b"PBDEMS2\0" + b"x" * 64)
    entry = store.add_link(str(demo))
    stats = {"version": matchstats.STATS_VERSION, "me_sid": "1", "map": "de_dust2"}
    assert store.write_matchstats(str(demo), matchstats.PARSE_VERSION, stats)

    os.remove(demo)
    gone = next(e for e in store.list_demos() if e["id"] == entry["id"])
    assert gone["status"] == "missing"
    assert matchstats.cached_stats(gone)["map"] == "de_dust2"
    # without the remembered size / time there is nothing to find it by
    assert matchstats.cached_stats({**gone, "size": None}) is None


def test_a_deleted_demo_still_counts_on_the_dashboard(tmp_path):
    from core import aggregate

    gone = {"id": "gone", "name": "g", "status": "missing", "path": "x.dem", "match": {}}
    stats = {"version": matchstats.STATS_VERSION, "me_sid": "1", "map": "de_dust2"}
    frames = aggregate.build_frames([gone], "1", lambda _e: dict(stats))
    assert len(frames.matches) == 1 and frames.missing == ["gone"] and frames.pending == []
    nothing = aggregate.build_frames([gone], "1", lambda _e: None)
    assert len(nothing.matches) == 0 and nothing.missing == ["gone"] and nothing.pending == []
