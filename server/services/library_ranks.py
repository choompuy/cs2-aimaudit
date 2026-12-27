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
    if not (entry.get("path") or entry.get("file")):
        return None  # an entry that names no demo file has nothing to read
    source = store.demo_path(entry)
    key = store.parse_key(source)
    if not key or entry.get("status") == "missing":
        return None
    folder = Path(store.data_dir()) / "cache" / "library-ranks"
    return folder / (hashlib.sha256(f"v2:{key}".encode()).hexdigest() + ".json")


def read_ranks(entry: dict) -> dict | None:
    path = _path(entry)
    if path is None:
        return {}
    if not path.is_file():
        return None
    return store.read_json(str(path)).get("ranks", {})


def read_mode(entry: dict) -> str | None:
    """Mode reported by the demo's per-player competitive rank-type field."""
    path = _path(entry)
    if path is None or not path.is_file():
        return None
    return store.read_json(str(path)).get("mode")


def fingerprint(entry: dict) -> int | None:
    path = _path(entry)
    try:
        return path.stat().st_mtime_ns if path else None
    except OSError:
        return None


def _extract(entry: dict) -> tuple[dict, str | None]:
    from demoparser2 import DemoParser

    path = core.decompressed_demo(store.demo_path(entry), tag=entry["id"][:8])
    parser = DemoParser(path)
    info = parser.parse_player_info()
    _, lookup, names, _ = _parse_players(parser, info)
    ranks = _parse_ranks(parser, lookup, names)

    # The demo's comp_rank_type player property reports the ladder even when a
    # player has no established rank: 11 = Premier, 12 = Competitive, 7 = Wingman.
    mode = None
    try:
        state = parser.parse_ticks(["comp_rank_type"], ticks=[0, 1, 64, 128, 256])
    except Exception:  # noqa: BLE001 - older/partial demos can omit this prop
        state = None
    if state is not None and "comp_rank_type" in state.columns:
        values = set()
        for value in state["comp_rank_type"].dropna().tolist():
            try:
                rank_type = int(value)
                if rank_type in (7, 11, 12):
                    values.add(rank_type)
            except (TypeError, ValueError, OverflowError):
                continue
        if len(values) == 1:
            mode = {7: "Wingman", 11: "Premier", 12: "Competitive"}.get(next(iter(values)))

    # Some parser versions expose the same property in parse_player_info instead.
    for column in ("rank_type", "comp_rank_type", "rank_type_id"):
        if mode:
            break
        if column not in info.columns:
            continue
        values = set()
        for value in info[column].dropna().tolist():
            try:
                values.add(int(value))
            except (TypeError, ValueError, OverflowError):
                continue
        if len(values) == 1:
            mode = {7: "Wingman", 11: "Premier", 12: "Competitive"}.get(next(iter(values)))
        if mode:
            break
    if mode is None:
        observed = {rank.get("type") for rank in ranks.values() if rank.get("type") in (11, 12)}
        if len(observed) == 1:
            mode = "Premier" if next(iter(observed)) == 11 else "Competitive"
    return ranks, mode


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
                    ranks, mode = _extract(entry)
                    os.makedirs(path.parent, exist_ok=True)
                    store.write_json(str(path), {"ranks": ranks, "mode": mode})
                except Exception:  # One unreadable demo must not stop the remaining matches.
                    os.makedirs(path.parent, exist_ok=True)
                    store.write_json(str(path), {"ranks": {}, "mode": None})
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
