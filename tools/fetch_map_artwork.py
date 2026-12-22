#!/usr/bin/env python3
"""Download CS2 map icons and loading screens published by cs2-map-icons."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store  # noqa: E402
from tools import fetchutil  # noqa: E402
from tools.map_asset_source import BASE, NAME, MANIFEST_URL  # noqa: E402

MANIFEST_VERSION = 1


def _webp(data: bytes, icon: bool) -> bytes:
    with Image.open(io.BytesIO(data)) as image:
        image = image.convert("RGBA" if icon else "RGB")
        image.thumbnail((160, 160) if icon else (1280, 720))
        output = io.BytesIO()
        image.save(output, "WEBP", lossless=icon, quality=84, method=4)
        return output.getvalue()


def _screen_names(name: str, entry: dict) -> list[str]:
    """Use only the filenames belonging to this map in the upstream manifest."""
    pattern = re.compile(re.escape(name) + r"(?:_([1-9]))?_png\.png$")
    found = set()
    for url in entry.get("thumb_paths", []):
        if isinstance(url, str) and url.startswith(BASE + "/images/thumbs/"):
            filename = url.removeprefix(BASE + "/images/thumbs/")
            if pattern.fullmatch(filename):
                found.add(filename)
    return sorted(found, key=lambda filename: (filename != f"{name}_png.png", filename))[:4]


def download(dest: Path, timeout: float = 30) -> int:
    manifest = json.loads(fetchutil.get(MANIFEST_URL, timeout))
    maps = manifest.get("maps", {})
    if not isinstance(maps, dict) or not maps:
        raise ValueError("empty map manifest")
    dest.mkdir(parents=True, exist_ok=True)
    jobs = []
    result = {}
    for name, entry in maps.items():
        if not NAME.fullmatch(name) or not isinstance(entry, dict):
            continue
        record = {}
        # The upstream icon path is derived from the map name.
        icon_file = f"{name}-icon.webp"
        jobs.append((name, "icon", icon_file, f"{BASE}/images/{name}.png"))
        screens = _screen_names(name, entry)
        for index, filename in enumerate(screens):
            output = f"{name}-scene-{index + 1}.webp"
            jobs.append((name, "scene", output, f"{BASE}/images/thumbs/{filename}"))
        result[name] = record
    if not jobs:
        raise ValueError("no map artwork entries")

    def fetch(job):
        name, kind, filename, url = job
        try:
            data = _webp(fetchutil.get(url, timeout), kind == "icon")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return name, kind, None
            raise
        fetchutil.write(str(dest / filename), data)
        return name, kind, filename

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(fetch, job) for job in jobs]
        for future in as_completed(futures):
            name, kind, filename = future.result()
            if filename is None:
                continue
            if kind == "icon":
                result[name]["icon"] = filename
            else:
                result[name].setdefault("screens", []).append(filename)
    for record in result.values():
        if "screens" in record:
            record["screens"].sort()
    result = {name: record for name, record in result.items() if record}
    if not result:
        raise ValueError("no map artwork downloaded")
    data = {"version": MANIFEST_VERSION, "maps": result}
    fetchutil.write(str(dest / "manifest.json"), json.dumps(data).encode("utf-8"))
    return len(result)


def present(dest: Path) -> bool:
    try:
        manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
        maps = manifest["maps"]
        return (manifest["version"] == MANIFEST_VERSION and bool(maps)
                and all((not record.get("icon") or (dest / record["icon"]).is_file())
                        and all((dest / screen).is_file() for screen in record.get("screens", []))
                        for record in maps.values()))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=None)
    parser.add_argument("--if-missing", action="store_true")
    args = parser.parse_args(argv)
    dest = args.dest or Path(store.map_artwork_dir())
    if args.if_missing and (os.environ.get("AIMAUDIT_NO_MAP_ARTWORK")
                            or present(dest) or fetchutil.recently_failed(str(dest))):
        return 0
    try:
        count = download(dest, timeout=20 if args.if_missing else 60)
        fetchutil.clear_failed(str(dest))
        print(f"Map artwork ready: {count} maps in {dest}")
        return 0
    except Exception as exc:
        print(f"Map artwork download failed: {exc}", file=sys.stderr)
        if args.if_missing:
            fetchutil.mark_failed(str(dest), exc)
            return 0
        return 1


if __name__ == "__main__":
    sys.exit(main())
