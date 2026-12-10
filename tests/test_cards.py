"""Focused regression tests for the HTML KPI sparkline renderer."""

from ui.cards import _spark


def test_sparkline_empty_data_is_omitted():
    assert _spark([], "#a8c978") == ""
    assert _spark([None, "bad"], "#a8c978") == ""


def test_sparkline_single_point_renders_a_marker():
    svg = _spark([1.25], "#a8c978")
    assert "<svg" in svg
    assert "<circle" in svg
    assert "1.250" in svg


def test_sparkline_constant_series_does_not_divide_by_zero():
    svg = _spark([2, 2, 2], "#78a9c8")
    assert "<polyline" in svg
    assert "NaN" not in svg
    assert "Infinity" not in svg


def test_sparkline_filters_non_finite_values_and_escapes_attributes():
    svg = _spark([1, float("nan"), 3], '" onload="alert(1)')
    assert "NaN" not in svg
    assert 'onload="alert(1)"' not in svg
    assert "&quot;" in svg


def test_sparkline_tooltips_include_the_source_date_and_value():
    svg = _spark([1.0, 2.0], "#a8c978", ["01.12.26", "02.12.26"])
    assert "01.12.26: 1.000" in svg
    assert "02.12.26: 2.000" in svg
