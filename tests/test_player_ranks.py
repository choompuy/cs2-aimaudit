import pandas as pd

from core.loader import _parse_ranks
from sources import steam_profile


def test_rank_updates_use_latest_supported_rank():
    class Parser:
        def parse_event(self, name):
            assert name == "rank_update"
            return pd.DataFrame([
                dict(tick=2, user_steamid=123, rank_type_id=11, rank_old=10000,
                     rank_new=10500, rank_change=500, num_wins=12),
                dict(tick=1, user_steamid=123, rank_type_id=11, rank_old=9900,
                     rank_new=10000, rank_change=100, num_wins=11),
                dict(tick=3, user_steamid=456, rank_type_id=12, rank_old=8,
                     rank_new=7, rank_change=0, num_wins=20),
            ])

    ranks = _parse_ranks(Parser(), {123.0: ["123"], 456.0: ["456"]}, {})
    assert ranks["123"] == dict(type=11, old=10000, new=10500, change=500, wins=12)
    assert ranks["456"]["new"] == 7


def test_missing_rank_event():
    class Parser:
        def parse_event(self, name):
            raise ValueError("missing")

    assert _parse_ranks(Parser(), {}, {}) == {}


def test_rank_event_without_rows_can_be_a_list():
    class Parser:
        def parse_event(self, name):
            return []

    assert _parse_ranks(Parser(), {}, {}) == {}


def test_public_avatar_lookup(monkeypatch):
    class Transport:
        def _once(self, url, **kwargs):
            if "/miniprofile/" in url:
                return 200, {}, b'{"avatar_url":"https://avatars.fastly.steamstatic.com/test.jpg"}'
            return 200, {}, b"image"

    steam_profile.avatar_image.cache_clear()
    monkeypatch.setattr(steam_profile, "_check_offline", lambda: None)
    monkeypatch.setattr(steam_profile, "HttpTransport", Transport)
    assert steam_profile.avatar_image("76561198000000000") == b"image"
    steam_profile.avatar_image.cache_clear()
