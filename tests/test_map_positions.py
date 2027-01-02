"""The per-map positions payload: same window as the map cards, no demo parse."""

from server.schemas import FilterSpec
from server.viewmodels.dashboard import build_map_positions, invalidate_dashboard_cache

ME = "76561111111111111"
FOE = "76561111111111112"


def _duel(**kw):
    row = {
        "r": 1, "res": "kill", "w": "ak47", "c": "rifle", "s": "T", "d": 800.0,
        "t": 1234, "o": FOE, "pl": "Banana", "opl": "Site",
        "kx": 100.0, "ky": 200.0, "kz": 0.0, "vx": 300.0, "vy": 400.0, "vz": 0.0,
        "first": "me", "hs": True, "op": False, "tr": False, "td": False, "bp": False,
        "fl": False, "spd": 0.0, "err": 1.5, "iso": 900.0, "rsec": 30.0,
        "hg": {"head": [1, 40.0]}, "ihg": {"chest": [2, 60.0]},
    }
    row.update(kw)
    return row


def _stats(map_name, played, duels, result="win"):
    return {
        "version": 7, "map": map_name, "me_sid": ME, "me_name": "Me",
        "played_at": played, "result": result, "score": [13, 9], "rounds": 22,
        "roster": {ME: "Me", FOE: "Foe"},
        "duels": duels,
    }


def _library():
    entries = [{"id": mid, "path": f"/nonexistent/{mid}.dem"} for mid in ("a", "b", "c", "d")]
    stats = {
        "a": _stats("de_inferno", "2026-12-01T10:00:00", [_duel(t=100)]),
        "b": _stats("de_inferno", "2026-12-05T10:00:00", [_duel(t=200, res="death", o=FOE)]),
        "c": _stats("de_inferno", "2026-12-10T10:00:00", [_duel(t=300)]),
        "d": _stats("de_mirage", "2026-12-12T10:00:00", [_duel(t=400)]),
    }
    return entries, lambda entry: stats.get(entry["id"])


def _positions(spec=None, map_name="de_inferno"):
    invalidate_dashboard_cache()
    entries, stats_of = _library()
    return build_map_positions(
        spec or FilterSpec(period="all"), map_name,
        entries=entries, player=ME, stats_of=stats_of,
    )


def test_positions_cover_only_the_map_and_project_points():
    out = _positions()
    assert out["map"] == "de_inferno"
    assert out["counts"]["matches"] == 3
    assert [m["demo_id"] for m in out["matches"]] == ["a", "b", "c"]
    assert len(out["points"]) == 3
    point = out["points"][0]
    assert point["demo_id"] == "a" and point["tick"] == 100 and point["round"] == 1
    assert point["opponent"] == FOE and point["place"] == "Banana" and point["opp_place"] == "Site"
    assert point["result"] == "kill" and point["weapon_key"] == "ak47"
    assert point["hits"] == {"head": [1, 40.0]} and point["taken"] == {"chest": [2, 60.0]}
    assert point["my_px"] is not None and point["opp_px"] is not None
    assert point["zone"] == "Banana" and point["my_side"] == "T"
    assert out["radar_size"] > 0 and out["has_positions"] is True
    assert out["thresholds"]["place_min_n"] > 0
    assert isinstance(out["weapon_icons"], dict)  # empty when no weapon art is installed


def test_positions_respect_the_per_map_last_n_window():
    out = _positions(FilterSpec(period="last_n", last_n=2))
    # the last two inferno matches only - the mirage one and the oldest inferno one are out
    assert [m["demo_id"] for m in out["matches"]] == ["b", "c"]
    assert [p["tick"] for p in out["points"]] == [200, 300]


def test_positions_follow_the_side_filter():
    out = _positions(FilterSpec(period="all", side="CT"))
    # every fake duel was played on T: nothing left
    assert out["counts"]["duels"] == 0 and out["points"] == []


def test_positions_without_player_is_empty():
    invalidate_dashboard_cache()
    entries, stats_of = _library()
    out = build_map_positions(FilterSpec(period="all"), "de_inferno",
                              entries=entries, player="", stats_of=stats_of)
    assert out["points"] == [] and out["player"] is None
