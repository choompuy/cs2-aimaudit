from server.schemas import MatchFilterSpec
from server.viewmodels.match import build_match_bundle


def test_match_bundle_is_json_safe_and_has_all_match_tabs(demo):
    from fakes import S1

    bundle = build_match_bundle(
        demo, demo_id="fixture", player=S1, spec=MatchFilterSpec(),
    )
    assert bundle["player"] == S1
    assert "weapons" in bundle["filter_options"]
    assert "classes" in bundle["filter_options"]
    assert set(bundle["tabs"]) == {
        "overview", "shooting", "duels", "utility", "map", "replay",
    }
    tabs = bundle["tabs"]
    assert tabs["shooting"]["shots"] >= 0
    assert tabs["replay"]["rounds"]
    assert tabs["utility"]["known"] is True
    overview = tabs["overview"]["table"]
    assert overview["rows"] and overview["tint"] is True
    assert {p["team"] for p in overview["parts"]} <= {"T", "CT", "?"}
    assert sum(len(p["rows"]) for p in overview["parts"]) == len(overview["rows"])
    assert any(not c["bs"] for c in overview["cols"]), "overview has an All-columns tail"
    duels = tabs["duels"]["table"]
    if duels:
        key = duels["rows"][0]["k"]
        assert set(tabs["duels"]["replay"][key]) == {"round", "tick", "victim"}
    utility = tabs["utility"]["table"]
    assert utility and all("kinds" in p for p in utility["parts"])


def test_match_bundle_tables_follow_the_language(demo):
    from fakes import S1

    en = build_match_bundle(demo, demo_id="fx-en", player=S1, lang="en")
    ru = build_match_bundle(demo, demo_id="fx-ru", player=S1, lang="ru")
    label = lambda b: [c["l"] for c in b["tabs"]["overview"]["table"]["cols"]]  # noqa: E731
    assert label(en) != label(ru)


def test_match_bundle_respects_round_side_and_result_filters(demo):
    from fakes import S1

    all_data = build_match_bundle(
        demo, demo_id="fixture-all", player=S1, spec=MatchFilterSpec(),
    )
    filtered = build_match_bundle(
        demo, demo_id="fixture-filtered", player=S1,
        spec=MatchFilterSpec(side="T", round_from=1, round_to=1, results=("kill",)),
    )
    assert filtered["filters"]["side"] == "T"
    assert filtered["counts"]["duels"] <= all_data["counts"]["duels"]


def test_replay_payload_adapter_imports_without_streamlit():
    import sys
    from types import SimpleNamespace

    import pytest
    from server.viewmodels.replay import build_replay_payload

    assert "streamlit" not in sys.modules
    with pytest.raises(ValueError, match="no_round_data"):
        build_replay_payload(SimpleNamespace(round_windows={}), 1)


def test_map_projection_normalizes_world_coordinates_without_radar(monkeypatch):
    import pandas as pd
    import server.viewmodels.match as match_vm

    monkeypatch.setattr(match_vm.core, "load_radar", lambda _name: None)
    points = pd.DataFrame({
        "my_x": [0.0, 100.0], "my_y": [0.0, 100.0], "my_z": [0.0, 0.0],
        "opp_x": [50.0, 150.0], "opp_y": [50.0, 150.0], "opp_z": [0.0, 0.0],
    })
    projected = match_vm._map_projection(points, "de_test")
    assert projected["radar_uri"] is None
    assert projected["has_lower"] is False
    assert projected["points"]["my_px"].between(50, 950).all()
    assert projected["points"]["opp_py"].between(50, 950).all()


def test_map_projection_uses_calibrated_radar_and_lower_levels(monkeypatch):
    import pandas as pd
    import server.viewmodels.match as match_vm

    radar = {"size": 1024, "pos_x": 0.0, "pos_y": 100.0, "scale": 1.0, "png": "radar.png", "lower": (0.0, 40.0)}
    monkeypatch.setattr(match_vm.core, "load_radar", lambda _name: radar)
    monkeypatch.setattr(match_vm.radar_image, "radar_uri", lambda _path: "data:image/png;base64,abc")
    points = pd.DataFrame({
        "my_x": [100.0], "my_y": [50.0], "my_z": [10.0],
        "opp_x": [200.0], "opp_y": [40.0], "opp_z": [80.0],
    })
    projected = match_vm._map_projection(points, "de_test")
    assert projected["radar_uri"].startswith("data:image/png")
    assert projected["has_lower"] is True
    assert bool(projected["points"].iloc[0]["my_lower"]) is True
    assert bool(projected["points"].iloc[0]["opp_lower"]) is False
    # pixel rows count from the top of the image: world y 50 under pos_y 100 is row 50
    row = projected["points"].iloc[0]
    assert (row["my_px"], row["my_py"]) == (100.0, 50.0)
    assert (row["opp_px"], row["opp_py"]) == (200.0, 60.0)


def test_match_bundle_is_cached_until_invalidated_or_the_file_changes(demo):
    from fakes import S1
    from server.viewmodels.match import invalidate_match_cache

    def build(revision):
        return build_match_bundle(demo, demo_id="fx-cache", revision=revision, player=S1)

    first = build(("fx-cache", 1, 1))
    assert build(("fx-cache", 1, 1)) is first
    assert build(("fx-cache", 2, 2)) is not first
    invalidate_match_cache()
    assert build(("fx-cache", 1, 1)) is not first




def test_recorded_result_follows_the_viewed_player_and_reaches_the_cache(demo, monkeypatch):
    from fakes import S1
    from server.viewmodels import match as view

    start = demo.team_start
    mate = next(s for s in start if s != S1 and start[s] == start[S1])
    enemy = next(s for s in start if start[s] != start[S1])
    record = {}
    monkeypatch.setattr(view.store, "get_demo", lambda demo_id: {"match": record})

    def result(player):
        bundle = build_match_bundle(demo, demo_id="fx-result", player=player)
        return bundle["tabs"]["overview"]["hero"]["result"]

    computed = result(S1)
    stated = "win" if computed != "win" else "loss"
    record.update(result=stated, extra={"account": S1})  # bound after the first build
    assert result(S1) == result(mate) == stated
    assert result(enemy) == ("loss" if stated == "win" else "win")


def test_the_account_is_the_default_player_and_names_its_team(demo, monkeypatch):
    from server.viewmodels import match as view

    sids = [str(s) for s in demo.players["sid"]]
    first = min(sids, key=lambda s: demo.names[s].casefold())
    enemy = next(s for s in sids if demo.team_start[s] != demo.team_start[first])
    account = max((s for s in sids if demo.team_start[s] == demo.team_start[enemy]), key=lambda s: demo.names[s].casefold())
    selected = {}
    monkeypatch.setattr(view.store, "read_accounts", lambda: selected)
    monkeypatch.setattr("sources.accounts.active_steam_id64", lambda: "")

    def bundle(name):
        return build_match_bundle(demo, demo_id=name, lang="en")

    other = bundle("fx-no-account")
    assert other["player"] == first and other["account"] is None

    selected["steam_id64"] = account
    own = bundle("fx-own-account")
    assert own["player"] == account
    names = {p["team"]: p["name"] for p in own["tabs"]["overview"]["table"]["parts"]}
    assert names[demo.team_start[account]] == f"team_{demo.names[account]}"
    assert [p["sid"] for p in own["roster"] if p["me"]] == [account]
    assert all("team" in r for r in own["tabs"]["replay"]["rounds"])
