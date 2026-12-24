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
from tools.map_asset_source import BASE, NAME, MANIFEST_URL, asset_path  # noqa: E402

MANIFEST_VERSION = 2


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
        filename = asset_path(url, "images/thumbs")
        if filename and pattern.fullmatch(filename):
            found.add(filename)
    return sorted(found, key=lambda filename: (filename != f"{name}_png.png", filename))[:4]


def download(dest: Path, timeout: float = 30, reuse: bool = False) -> int:
    """Fetch every map's artwork; with `reuse`, only the files that are not there yet.

    A failed image does not lose the rest: the manifest lists what there is, is
    marked incomplete, and the error is raised so the download is tried again."""
    manifest = json.loads(fetchutil.get(MANIFEST_URL, timeout))
    maps = manifest.get("maps", {})
    if not isinstance(maps, dict) or not maps:
        raise ValueError("empty map manifest")
    dest.mkdir(parents=True, exist_ok=True)
    if reuse:
        try:
            previous = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
            reuse = previous.get("source") == MANIFEST_URL
        except (OSError, ValueError, TypeError):
            reuse = False
    jobs = []
    result = {}
    for name, entry in maps.items():
        if not NAME.fullmatch(name) or not isinstance(entry, dict):
            continue
        record = {}
        # The upstream icon path is derived from the map name.
        icon_file = f"{name}-icon.webp"
        jobs.append((name, "icon", icon_file, [f"{BASE}/images/{name}.png"]))
        # one loading screen per map is shown; the later ones stand in when it is not there
        urls = [f"{BASE}/images/thumbs/{filename}" for filename in _screen_names(name, entry)]
        if urls:
            jobs.append((name, "scene", f"{name}-scene-1.webp", urls))
        result[name] = record
    if not jobs:
        raise ValueError("no map artwork entries")

    failed: list[str] = []

    def fetch(job):
        name, kind, filename, urls = job
        if reuse and (dest / filename).is_file():
            return name, kind, filename
        error = None
        for url in urls:
            try:
                fetchutil.write(str(dest / filename), _webp(fetchutil.get(url, timeout), kind == "icon"))
                return name, kind, filename
            except Exception as exc:  # noqa: BLE001 - reported once, after the others
                if not (isinstance(exc, urllib.error.HTTPError) and exc.code == 404):
                    error = exc
        if error is not None:
            failed.append(f"{filename}: {error}")
        return name, kind, filename if (dest / filename).is_file() else None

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
    data = {"version": MANIFEST_VERSION, "source": MANIFEST_URL, "maps": result, "complete": not failed}
    fetchutil.write(str(dest / "manifest.json"), json.dumps(data).encode("utf-8"))
    if failed:
        raise OSError(f"{len(failed)} images failed, first: {failed[0]}")
    return len(result)


def present(dest: Path) -> bool:
    try:
        manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
        maps = manifest["maps"]
        return (manifest["version"] == MANIFEST_VERSION and manifest.get("source") == MANIFEST_URL
                and bool(maps) and manifest.get("complete", True)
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
    return fetchutil.run(
        str(dest),
        what="Map artwork",
        if_missing=args.if_missing,
        opt_out="AIMAUDIT_NO_MAP_ARTWORK",
        present=lambda: present(dest),
        download=lambda timeout: download(dest, timeout, reuse=args.if_missing),
    )


if __name__ == "__main__":
    sys.exit(main())
