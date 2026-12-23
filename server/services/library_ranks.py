"""Cache rank events from local demos for the Matches page."""

import hashlib
import os
import threading
from pathlib import Path

import core
import store
from core.loader import _parse_ranks
from core.phases import _parse_players

_lock = threading.Lock()
_running: set[str] = set()


def _path(entry: dict) -> Path | None:
    source = store.demo_path(entry)
    key = store.parse_key(source)
    if not key or entry.get("status") == "missing":
        return None
    folder = Path(store.data_dir()) / "cache" / "library-ranks"
    return folder / (hashlib.sha256(f"v1:{key}".encode()).hexdigest() + ".json")


def read_ranks(entry: dict) -> dict | None:
    path = _path(entry)
    if path is None:
        return {}
    if not path.is_file():
        return None
    return store.read_json(str(path)).get("ranks", {})


def fingerprint(entry: dict) -> int | None:
    path = _path(entry)
    try:
        return path.stat().st_mtime_ns if path else None
    except OSError:
        return None


def _extract(entry: dict) -> dict:
    from demoparser2 import DemoParser

    path = core.decompressed_demo(store.demo_path(entry), tag=entry["id"][:8])
    parser = DemoParser(path)
    _, lookup, names, _ = _parse_players(parser)
    return _parse_ranks(parser, lookup, names)


def schedule(jobs, entries: list[dict]) -> bool:
    """Fill missing rank metadata in one background job. Return whether to poll."""
    todo = []
    with _lock:
        for entry in entries:
            path = _path(entry)
            if path and not path.is_file() and str(path) not in _running:
                todo.append((entry, path))
        if not todo:
            return bool(_running)
        _running.update(str(path) for _, path in todo)

    def work(progress, cancelled):
        try:
            for i, (entry, path) in enumerate(todo):
                if cancelled():
                    break
                progress(i, len(todo), "matches")
                try:
                    ranks = _extract(entry)
                    os.makedirs(path.parent, exist_ok=True)
                    store.write_json(str(path), {"ranks": ranks})
                except Exception:  # One unreadable demo must not stop the remaining matches.
                    os.makedirs(path.parent, exist_ok=True)
                    store.write_json(str(path), {"ranks": {}})
        finally:
            with _lock:
                _running.difference_update(str(path) for _, path in todo)

    try:
        jobs.submit("library-ranks", work)
    except RuntimeError:
        with _lock:
            _running.difference_update(str(path) for _, path in todo)
        return False
    return True
