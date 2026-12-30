from core.roundstats import rating1
from server.services.library import _line


def test_library_line_derives_hltv_rating_from_cached_round_facts():
    stats = {
        "rounds": 24,
        "kills": 30,
        "deaths": 15,
        "assists": 5,
        "died_rounds": 15,
        "mk": [0, 5, 7, 3, 1, 0],
        "kast_rounds": 18,
        "kd": 2.0,
        "adr": 90.0,
        "hs_pct": 40.0,
    }

    line = _line(stats)

    assert line is not None
    assert line["rating"] == rating1(30, 15, 24, [5, 7, 3, 1, 0])
    assert line["kast"] == 75.0


def test_library_line_does_not_invent_rating_without_round_facts():
    line = _line({"rounds": 24, "kills": 20, "kast_rounds": 18})

    assert line is not None
    assert line["rating"] is None
