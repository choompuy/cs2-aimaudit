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
    assert bundle["tabs"]["overview"]["players"]
    assert bundle["tabs"]["shooting"]["shots"] >= 0
    assert isinstance(bundle["tabs"]["duels"]["rows"], list)
    assert bundle["tabs"]["replay"]["rounds"]
    assert bundle["tabs"]["utility"]["known"] is True
    if bundle["tabs"]["utility"]["players"]:
        assert "player" in bundle["tabs"]["utility"]["players"][0]
    if bundle["tabs"]["duels"]["rows"]:
        assert "opponent_name" in bundle["tabs"]["duels"]["rows"][0]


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
