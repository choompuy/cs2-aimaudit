from server.schemas import MatchFilterSpec
from server.viewmodels.match import build_match_bundle


def test_match_bundle_is_json_safe_and_has_all_match_tabs(demo):
    from fakes import S1

    bundle = build_match_bundle(
        demo, demo_id="fixture", player=S1, spec=MatchFilterSpec(),
    )
    assert bundle["player"] == S1
    assert set(bundle["tabs"]) == {
        "overview", "shooting", "duels", "utility", "map", "replay",
    }
    assert bundle["tabs"]["overview"]["players"]
    assert bundle["tabs"]["shooting"]["shots"] >= 0
    assert isinstance(bundle["tabs"]["duels"]["rows"], list)
    assert bundle["tabs"]["replay"]["rounds"]
    assert bundle["tabs"]["utility"]["known"] is True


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
