"""Directional benchmark grades shared by all statistics views."""

from ui.grades import classify


BENCH = {
    "metrics": {
        "higher": {"best": "high", "bands": [80, 60, 40]},
        "lower": {"best": "low", "bands": [10, 20, 40]},
    }
}


def test_high_is_better_grades():
    assert classify(85, BENCH, "higher") == "great"
    assert classify(65, BENCH, "higher") == "good"
    assert classify(50, BENCH, "higher") == "ok"
    assert classify(30, BENCH, "higher") == "weak"


def test_low_is_better_grades():
    assert classify(8, BENCH, "lower") == "great"
    assert classify(15, BENCH, "lower") == "good"
    assert classify(30, BENCH, "lower") == "ok"
    assert classify(50, BENCH, "lower") == "weak"


def test_missing_invalid_and_non_finite_values_have_no_grade():
    assert classify(None, BENCH, "higher") is None
    assert classify(float("nan"), BENCH, "higher") is None
    assert classify(50, BENCH, "unknown") is None
    assert classify(50, {"metrics": {"higher": {"bands": [1, 2]}}}, "higher") is None


def test_grade_colours_follow_good_neutral_bad_semantics():
    from ui.grades import color

    good, _ = color("good")
    neutral, _ = color("ok")
    bad, _ = color("weak")
    import theme

    assert good == theme.tok("positive")
    assert neutral == theme.tok("text-primary")
    assert bad == theme.tok("negative")
