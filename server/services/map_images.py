"""Read downloaded map artwork from the local data folder."""

from __future__ import annotations

import base64
import json
import re
from functools import lru_cache
from pathlib import Path

import store

_NAME = re.compile(r"^[a-z0-9_]{1,80}$")


@lru_cache(maxsize=512)
def _uri(path: str, modified: int, size: int) -> str | None:
    try:
        return "data:image/webp;base64," + base64.b64encode(Path(path).read_bytes()).decode("ascii")
    except OSError:
        return None


def _image(folder: Path, filename: str) -> str | None:
    if not re.fullmatch(r"[a-z0-9_]+-(?:icon|scene-[1-4])\.webp", filename):
        return None
    try:
        path = folder / filename
        stat = path.stat()
        return _uri(str(path), stat.st_mtime_ns, stat.st_size)
    except OSError:
        return None


def map_images(names: list[str], icons_only: bool = False) -> dict:
    folder = Path(store.map_artwork_dir())
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        maps = manifest["maps"]
    except (OSError, ValueError, KeyError, TypeError):
        return {"status": "missing", "images": {}}
    images = {}
    for name in sorted({n.lower() for n in names if _NAME.fullmatch(n.lower())})[:100]:
        record = maps.get(name)
        if not isinstance(record, dict):
            continue
        art = {}
        icon = _image(folder, f"{name}-icon.webp") if record.get("icon") else None
        if icon:
            art["icon"] = icon
        listed = record.get("screens", [])
        scenes = [] if icons_only else [f"{name}-scene-{i}.webp" for i in range(1, 5)]
        scene = next((uri for f in scenes if f in listed and (uri := _image(folder, f))), None)
        if scene:
            art["background"] = scene

        if art:
            images[name] = art
    return {"status": "ready", "images": images}
