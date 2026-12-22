import io
import json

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
    result = map_images(["DE_DUST2"], gallery=True)
    art = result["images"]["de_dust2"]
    assert art["icon"].startswith("data:image/webp;base64,")
    assert art["background"] == art["screens"][0]
    assert len(art["screens"]) == 2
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
