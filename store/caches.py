"""The disk caches: parsed demos (pickle, LRU byte budget), per-match summaries, the
storage report and the clear actions."""

from __future__ import annotations

import hashlib
import os
import re
import pickle

from store.jsonio import read_json, write_json
from store.library import _unlink_freed, link_id, list_demos
from store.paths import (
    PARSED_MAX_BYTES,
    data_dir,
    data_dir_is_fallback,
    demo_key,
    demos_dir,
    icons_dir, map_artwork_dir,
    log_note,
    matchstats_dir,
    parsed_dir,
    radars_dir,
    unpacked_dir,
)
import contextlib

__all__ = [
    "clear_cache", "clear_icons", "clear_map_artwork", "drop_matchstats", "parse_key", "prune_parsed",
    "read_gone_matchstats", "read_matchstats", "read_parsed", "storage_report", "write_matchstats",
    "write_parsed",
]


def parse_key(path: str) -> str | None:
    """Disk-cache key <id8>[-<suffix>]: a copy keys on its content id, an unpacked archive
    on its id plus name, a linked file on location + size + mtime, so a replaced file
    never gets a stale cache."""
    p = os.path.abspath(str(path))
    base = os.path.basename(p)
    folder = os.path.normcase(os.path.realpath(os.path.dirname(p)))
    marker = demo_key(base)
    if marker and folder == os.path.normcase(os.path.realpath(demos_dir())):
        return marker
    if marker and folder == os.path.normcase(os.path.realpath(unpacked_dir())):
        return f"{marker}-{hashlib.sha1(base.encode('utf-8')).hexdigest()[:6]}"
    try:
        st = os.stat(p)
    except OSError:
        return None
    return f"{link_id(os.path.realpath(p))[:8]}-{st.st_size:x}{st.st_mtime_ns:x}"


def _parsed_file(path: str, code_ver: str) -> str | None:
    key = parse_key(path)
    if not key:
        return None
    return os.path.join(parsed_dir(), f"{key}-{code_ver}.pkl")


def read_parsed(path: str, code_ver: str):
    """The cached parse of a library demo, or None (missing, stale, unreadable)."""
    f = _parsed_file(path, code_ver)
    if not f or not os.path.isfile(f):
        return None
    try:
        with open(f, "rb") as fh:
            obj = pickle.load(fh)  # our own file in our own data folder
    except Exception as e:  # noqa: BLE001 - truncated / from another build: reparse
        # pickle.load may raise anything
        log_note("cache", f"dropped unreadable parsed cache: {type(e).__name__}")
        _unlink_freed(f)
        return None
    with contextlib.suppress(OSError):
        os.utime(f)  # most recently used survives the pruning
    return obj


def write_parsed(path: str, code_ver: str, obj, max_bytes: int | None = None) -> bool:
    """Cache the parse of a library demo (atomic); older versions are dropped."""
    f = _parsed_file(path, code_ver)
    if not f:
        return False
    tmp = f + ".part"
    try:
        with open(tmp, "wb") as fh:
            pickle.dump(obj, fh, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, f)
    except (OSError, TypeError, pickle.PicklingError) as e:
        # a full disk / obj became unpicklable
        log_note("cache", f"parsed cache write failed: {type(e).__name__}")
        _unlink_freed(tmp)
        return False
    id8 = os.path.basename(f).split("-")[0]
    try:
        for other in os.listdir(parsed_dir()):
            full = os.path.join(parsed_dir(), other)
            if other.startswith(f"{id8}-") and full != f:
                _unlink_freed(full)
    except OSError:
        pass
    prune_parsed(PARSED_MAX_BYTES if max_bytes is None else max_bytes)
    return True


def prune_parsed(max_bytes: int) -> int:
    """Delete the least recently used parsed caches above `max_bytes`; bytes freed."""
    folder = parsed_dir()
    try:
        files = [
            (os.path.getmtime(p), os.path.getsize(p), p)
            for p in (os.path.join(folder, n) for n in os.listdir(folder))
            if p.endswith(".pkl")
        ]
    except OSError:
        return 0
    files.sort(reverse=True)  # newest first
    total, freed = 0, 0
    for _mt, size, p in files:
        total += size
        if total > max_bytes:
            freed += _unlink_freed(p)
    return freed


def _matchstats_file(path: str, code_ver: str, player: str = "") -> str | None:
    key = parse_key(path)
    if not key:
        return None
    # the user's own numbers have no suffix; another picked player gets a file of their own
    suffix = f".{player}" if player.isdigit() else ""
    return os.path.join(matchstats_dir(), f"{key}-{code_ver}{suffix}.json")


def read_gone_matchstats(entry: dict, code_ver: str) -> dict | None:
    """The cached summary of a LINKED demo whose file was deleted (e.g. in CS2): the
    key a linked file had is rebuilt from the size and time the library remembers."""
    path, size, mtime_ns = entry.get("path"), entry.get("size"), entry.get("mtime_ns")
    if not path or size is None or mtime_ns is None:
        return None
    key = f"{link_id(os.path.realpath(os.path.abspath(path)))[:8]}-{size:x}{mtime_ns:x}"
    return _read_stats_file(os.path.join(matchstats_dir(), f"{key}-{code_ver}.json"))


def read_matchstats(path: str, code_ver: str, player: str = "") -> dict | None:
    """The cached match summary (JSON), or None (missing, stale, broken)."""
    return _read_stats_file(_matchstats_file(path, code_ver, player))


def _read_stats_file(f: str | None) -> dict | None:
    if not f or not os.path.isfile(f):
        return None
    d = read_json(f)
    if not d:
        log_note("cache", "dropped unreadable match stats")
        _unlink_freed(f)
    return d or None


def write_matchstats(path: str, code_ver: str, d: dict, player: str = "") -> bool:
    """Cache the match summary (atomic); older code versions are dropped."""
    f = _matchstats_file(path, code_ver, player)
    if not f or not write_json(f, d):
        return False
    key = os.path.basename(f).split("-")[0]
    try:
        for other in os.listdir(matchstats_dir()):
            full = os.path.join(matchstats_dir(), other)
            current = os.path.basename(_matchstats_file(path, code_ver))[: -len("json")]
            if other.startswith(f"{key}-") and not other.startswith(current):
                _unlink_freed(full)
    except OSError:
        pass
    return True


def drop_matchstats(path: str, code_ver: str) -> bool:
    """Delete the cached match summary of one demo (the "me" changed: the
    next open recomputes it for the new player); True when a file went."""
    f = _matchstats_file(path, code_ver)
    if not f:
        return False
    return _unlink_freed(f) > 0


def dir_size(path: str) -> int:
    total = 0
    for root, _dirs, names in os.walk(path):
        for n in names:
            with contextlib.suppress(OSError):
                total += os.path.getsize(os.path.join(root, n))
    return total


def storage_report() -> dict:
    """Where things are and how big: for the Library and storage panel."""
    linked = [e for e in list_demos() if e["mode"] == "link" and e["status"] == "ok"]
    return {
        "data": data_dir(),
        "fallback": data_dir_is_fallback(),
        "demos_dir": demos_dir(),
        "linked_count": len(linked),
        "linked": sum(int(e.get("size") or 0) for e in linked),
        "demos": dir_size(demos_dir()),
        "parsed": dir_size(parsed_dir()),
        "unpacked": dir_size(unpacked_dir()),
        "radars": dir_size(radars_dir()),
        "icons": dir_size(icons_dir()),
        "map_artwork": dir_size(map_artwork_dir()),
    }


def clear_cache() -> int:
    """Delete the parsed, unpacked and match-summary caches (demos stay);
    returns the bytes freed."""
    freed = 0
    for folder in (parsed_dir(), unpacked_dir(), matchstats_dir()):
        try:
            for n in os.listdir(folder):
                freed += _unlink_freed(os.path.join(folder, n))
        except OSError:
            pass
    return freed


def clear_icons() -> int:
    """Delete the downloaded weapon / status icons (re-downloadable art,
    not cache); returns the bytes freed."""
    freed = 0
    try:
        for n in os.listdir(icons_dir()):
            freed += _unlink_freed(os.path.join(icons_dir(), n))
    except OSError:
        pass
    return freed


_ARTWORK_FILE = re.compile(r"(manifest\.json|[a-z0-9_]+-(icon|scene-\d)\.webp|\.fetch_failed|.*\.part)$")


def clear_map_artwork() -> int:
    """Delete the downloaded map icons and loading screens; returns the bytes freed.
    Only the downloader's own files: the folder can be pointed anywhere."""
    freed = 0
    try:
        for n in os.listdir(map_artwork_dir()):
            if _ARTWORK_FILE.match(n):
                freed += _unlink_freed(os.path.join(map_artwork_dir(), n))
    except OSError:
        pass
    return freed
