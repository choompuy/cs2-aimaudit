import bz2

from sources import accounts
from sources.steam import SteamProvider
from sources.model import MatchRecord, SteamConfig


def test_loginusers_most_recent_first():
    text = '"users" { "76561198000000001" { "PersonaName" "a" "Timestamp" "9" } "76561198000000002" { "PersonaName" "b" "MostRecent" "1" } }'
    assert [a["name"] for a in accounts.parse_loginusers(text)] == ["b", "a"]


def test_demo_saved_under_cs2_name(tmp_path):
    class Transport:
        def download(self, url, dest, **_):
            with open(dest, "wb") as fh:
                fh.write(bz2.compress(b"DEMO"))

    record = MatchRecord(
        provider="steam", match_id="7", played_at=None, map_name=None, mode=None, score=None, result=None,
        demo="ready", demo_ref="http://replay129.valve.net/730/003_55.dem.bz2", page_url=None,
        extra={"info": "CAc="},
    )
    path = SteamProvider(SteamConfig(), transport=Transport())._fetch_into(record, str(tmp_path))
    assert path.endswith("match730_003_55_129.dem")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["match730_003_55_129.dem", "match730_003_55_129.dem.info"]
    assert (tmp_path / "match730_003_55_129.dem").read_bytes() == b"DEMO"
