from server.viewmodels.localization import localize_dashboard_bundle


def test_dashboard_insights_are_localized_and_formatted_on_server():
    bundle = {
        "player": "76561198000000000",
        "data": {
            "focus": {
                "key": "dins_spray_heads", "kind": "spray_heads",
                "kw": {"hs": 54.2, "fa": 21.3, "err": 4.7, "n": 14},
                "chart": ["shooting", "first_acc"],
            },
            "insights": [
                {"key": "dins_spray_heads", "kind": "spray_heads", "kw": {"hs": 54.2, "fa": 21.3, "err": 4.7, "n": 14}},
                {"key": "dins_unused", "kind": "unused", "kw": {"v": 425.0, "n": 12}, "hint": "dhint_throw_nades"},
            ],
        },
    }
    localized = localize_dashboard_bundle(bundle, "ru")
    assert localized["localized"]["lang"] == "ru"
    assert "54%" in localized["localized"]["focus"]["text"]
    assert localized["localized"]["focus"]["sample_n"] == "14"
    assert len(localized["localized"]["insights"]) == 1
    assert localized["localized"]["insights"][0]["hint_text"]
    assert "425" in localized["localized"]["insights"][0]["text"]
    assert "localized" not in bundle
