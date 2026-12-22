#!/usr/bin/env python3
"""Download calibrated radar images from the same source as the map artwork."""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store  # noqa: E402
from tools import fetchutil  # noqa: E402
from tools.map_asset_source import BASE, NAME, MANIFEST_URL  # noqa: E402

_get = fetchutil.get
_write = fetchutil.write
FAILED_MARK = fetchutil.FAILED_MARK
SOURCE_MARK = ".radar-source.json"
SOURCE = {"version": 1, "manifest": MANIFEST_URL}


def present(dest: str) -> bool:
    try:
        root = Path(dest)
        source = json.loads((root / SOURCE_MARK).read_text(encoding="utf-8"))
        meta = json.loads((root / "map_data.json").read_text(encoding="utf-8"))
        return source == SOURCE and bool(meta) and all(
            NAME.fullmatch(name) and (root / f"{name}.png").is_file() for name in meta
        )
    except (OSError, ValueError, TypeError):
        return False


def _calibration(entry: dict) -> dict | None:
    info = entry.get("radar_info")
    if not isinstance(info, dict):
        return None
    try:
        values = {key: float(info[key]) for key in ("pos_x", "pos_y", "scale")}
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in values.values()) or values["scale"] <= 0:
        return None
    for key in ("rotate", "zoom", "verticalsections"):
        if info.get(key) is not None:
            values[key] = info[key]
    return values


def _radar_urls(name: str, entry: dict) -> dict[str, str]:
    urls = {}
    for url in entry.get("radar_paths", []):
        if not isinstance(url, str) or not url.startswith(BASE + "/images/radars/"):
            continue
        filename = url.removeprefix(BASE + "/images/radars/")
        match = re.fullmatch(re.escape(name) + r"(_lower)?_radar(?:_psd)?\.png", filename)
        if match:
            suffix = "_lower" if match[1] else ""
            urls[suffix] = url
    return urls


def download_radar_set(dest: str, timeout: float = 60) -> int:
    manifest = json.loads(_get(MANIFEST_URL, timeout))
    maps = manifest.get("maps")
    if not isinstance(maps, dict):
        raise ValueError("invalid map manifest")
    metadata = {}
    jobs = []
    for name, entry in maps.items():
        if not NAME.fullmatch(name) or not isinstance(entry, dict):
            continue
        calibration = _calibration(entry)
        urls = _radar_urls(name, entry)
        if not calibration or "" not in urls:
            continue
        if "_lower" not in urls and isinstance(calibration.get("verticalsections"), dict):
            calibration["verticalsections"] = {
                key: value for key, value in calibration["verticalsections"].items() if key != "lower"
            }
        metadata[name] = calibration
        for suffix, url in urls.items():
            jobs.append((f"{name}{suffix}.png", url))
    if not metadata:
        raise ValueError("no calibrated radars in the manifest")

    def fetch(job):
        filename, url = job
        data = _get(url, timeout)
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "PNG" or image.width != image.height:
                raise ValueError(f"invalid radar image: {filename}")
            image.verify()
        return filename, data

    # Download and validate the whole set before replacing any existing files.
    with ThreadPoolExecutor(max_workers=8) as pool:
        images = list(pool.map(fetch, jobs))
    os.makedirs(dest, exist_ok=True)
    for filename, data in images:
        _write(os.path.join(dest, filename), data)
    _write(os.path.join(dest, "map_data.json"), json.dumps(metadata).encode("utf-8"))
    _write(os.path.join(dest, SOURCE_MARK), json.dumps(SOURCE).encode("utf-8"))
    return len(metadata)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", default=None, help="radar folder (default: data/radars)")
    parser.add_argument("--if-missing", action="store_true")
    args = parser.parse_args(argv)
    dest = args.dest or os.environ.get("AIMAUDIT_RADAR_DIR") or store.radars_dir()
    if args.if_missing:
        if os.environ.get("AIMAUDIT_NO_RADARS") or present(dest):
            return 0
        if fetchutil.recently_failed(dest):
            print("  Radar download failed recently; retrying tomorrow.")
            return 0
        print("  Downloading calibrated CS2 Map Icons radars...")
    try:
        count = download_radar_set(dest, timeout=20 if args.if_missing else 60)
    except Exception as exc:
        print(f"Radar download failed: {exc}", file=sys.stderr)
        if args.if_missing:
            fetchutil.mark_failed(dest, exc)
            return 0
        return 1
    fetchutil.clear_failed(dest)
    print(f"  Radar images ready: {count} maps in {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
