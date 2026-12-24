import io
import json

import pytest
from PIL import Image

from server.services.map_images import map_images
from tools import fetch_map_artwork as fetch


def png():
    buffer = io.BytesIO()
    Image.new("RGBA", (32, 18), (255, 0, 0, 128)).save(buffer, "PNG")
    return buffer.getvalue()


def test_download_and_read_map_artwork(tmp_path, monkeypatch):
    base = fetch.BASE
    manifest = {"maps": {"de_dust2": {"thumb_paths": [
        f"{base}/images/thumbs/de_dust2_1_png.png",
        f"{base}/images/thumbs/de_dust2_png.png",
        "https://example.com/unrelated.png",
    ]}}}
    monkeypatch.setattr(fetch.fetchutil, "get", lambda url, timeout: (
        json.dumps(manifest).encode() if url.endswith("available.json") else png()
    ))
    assert fetch.download(tmp_path) == 1
    assert fetch.present(tmp_path)
    monkeypatch.setattr(fetch.store, "map_artwork_dir", lambda: str(tmp_path))
    result = map_images(["DE_DUST2"])
    art = result["images"]["de_dust2"]
    assert art["icon"].startswith("data:image/webp;base64,")
    assert art["background"].startswith("data:image/webp;base64,")
    assert "background" not in map_images(["de_dust2"], icons_only=True)["images"]["de_dust2"]


def test_missing_artwork_and_unknown_maps(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch.store, "map_artwork_dir", lambda: str(tmp_path))
    assert map_images(["de_dust2"])["status"] == "missing"
    (tmp_path / "manifest.json").write_text('{"version": 1, "maps": {}}')
    assert map_images(["../bad", "de_missing"]) == {"status": "ready", "images": {}}


def test_upstream_names_are_limited_to_the_requested_map():
    entry = {"thumb_paths": [
        f"{fetch.BASE}/images/thumbs/de_mirage_1_png.png",
        f"{fetch.BASE}/images/thumbs/de_dust2_png.png",
    ]}
    assert fetch._screen_names("de_dust2", entry) == ["de_dust2_png.png"]


def test_a_failed_image_keeps_the_rest_and_is_fetched_alone_next_time(tmp_path, monkeypatch):
    manifest = {"maps": {name: {} for name in ("de_dust2", "de_nuke")}}
    asked, broken = [], {"de_nuke"}

    def get(url, timeout):
        if url.endswith("available.json"):
            return json.dumps(manifest).encode()
        name = url.rsplit("/", 1)[1].removesuffix(".png")
        asked.append(name)
        if name in broken:
            raise OSError("reset")
        return png()

    monkeypatch.setattr(fetch.fetchutil, "get", get)
    with pytest.raises(OSError, match="1 images failed"):
        fetch.download(tmp_path, reuse=True)
    assert not fetch.present(tmp_path)
    monkeypatch.setattr(fetch.store, "map_artwork_dir", lambda: str(tmp_path))
    assert list(map_images(["de_dust2", "de_nuke"])["images"]) == ["de_dust2"]

    asked.clear()
    broken.clear()
    assert fetch.download(tmp_path, reuse=True) == 2
    assert asked == ["de_nuke"]
    assert fetch.present(tmp_path)


def test_clearing_artwork_leaves_other_files(tmp_path, monkeypatch):
    import store.caches

    monkeypatch.setattr(store.caches, "map_artwork_dir", lambda: str(tmp_path))
    ours = ["manifest.json", "de_nuke-icon.webp", "de_nuke-scene-2.webp", ".fetch_failed"]
    for name in [*ours, "holiday.webp", "notes.txt"]:
        (tmp_path / name).write_bytes(b"x")
    assert store.caches.clear_map_artwork() == len(ours)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["holiday.webp", "notes.txt"]


def test_one_loading_screen_per_map_with_the_next_as_a_stand_in(tmp_path, monkeypatch):
    base = f"{fetch.BASE}/images/thumbs/de_nuke"
    screens = [f"{base}_png.png", f"{base}_1_png.png", f"{base}_2_png.png"]
    manifest = {"maps": {"de_nuke": {"thumb_paths": screens}}}
    asked = []

    def get(url, timeout):
        if url.endswith("available.json"):
            return json.dumps(manifest).encode()
        asked.append(url)
        if url == screens[0]:
            raise OSError("reset")
        return png()

    monkeypatch.setattr(fetch.fetchutil, "get", get)
    assert fetch._screen_names("de_nuke", manifest["maps"]["de_nuke"])[0] == "de_nuke_png.png"
    assert fetch.download(tmp_path) == 1
    assert [url for url in asked if "thumbs" in url] == screens[:2]
    assert sorted(p.name for p in tmp_path.glob("*scene*")) == ["de_nuke-scene-1.webp"]
