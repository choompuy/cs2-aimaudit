from tools import fetch_map_artwork, fetch_radars, sync_assets
from tools.map_asset_source import BASE, COMMIT, UPSTREAM_BASE


def test_manifest_links_resolve_to_pinned_revision():
    assert len(COMMIT) == 40
    entry = {
        "radar_paths": [f"{UPSTREAM_BASE}/images/radars/de_test_radar_psd.png"],
        "thumb_paths": [f"{UPSTREAM_BASE}/images/thumbs/de_test_png.png"],
    }
    assert fetch_radars._radar_urls("de_test", entry) == {
        "": f"{BASE}/images/radars/de_test_radar_psd.png"
    }
    assert fetch_map_artwork._screen_names("de_test", entry) == ["de_test_png.png"]


def test_sync_passes_flags_to_each_loader(monkeypatch):
    calls = []
    for loader in (sync_assets.fetch_radars, sync_assets.fetch_map_artwork, sync_assets.fetch_ranks):
        monkeypatch.setattr(loader, "main", lambda flags: calls.append(flags) or 0)
    assert sync_assets.main(["--if-missing"]) == 0
    assert calls == [["--if-missing"]] * 3
