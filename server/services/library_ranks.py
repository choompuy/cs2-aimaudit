"""Cache rank events from local demos for the Matches page."""

import hashlib
import os
import threading
import time
from pathlib import Path

import core
import store
from core.loader import _parse_ranks
from core.phases import _parse_players

_lock = threading.Lock()
_running: set[str] = set()
# an empty FACEIT lookup (API hiccup, missing key at the time) is retried
# hourly; populated results are kept as the match-time snapshot.
_FACEIT_RETRY = 3600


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


def read_faceit(entry: dict) -> dict:
    """FACEIT skill levels / ELO of the match's players, when the demo is one."""
    path = _path(entry)
    if path is None or not path.is_file():
        return {}
    data = store.read_json(str(path)).get("faceit")
    return data if isinstance(data, dict) else {}


def fingerprint(entry: dict) -> int | None:
    path = _path(entry)
    try:
        return path.stat().st_mtime_ns if path else None
    except OSError:
        return None


def _extract(entry: dict) -> tuple[dict, str | None, dict | None, float | None]:
    from demoparser2 import DemoParser

    path = core.decompressed_demo(store.demo_path(entry), tag=entry["id"][:8])
    parser = DemoParser(path)
    info = parser.parse_player_info()
    players, lookup, names, header = _parse_players(parser, info)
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

    # FACEIT demos carry no rank_update events; the match UUID in the file
    # name (or the "FACEIT.com" server name) links them to the FACEIT API,
    # which knows the players' skill levels and ELO. `faceit` stays None for
    # non-FACEIT demos and is a (possibly empty) dict for FACEIT ones, so the
    # scheduler can tell "not a FACEIT demo" from "lookup found nothing".
    faceit = None
    faceit_at = None
    try:
        from server.services import faceit as faceit_svc

        sids = players["sid"].astype(str).tolist()
        teams = dict(zip(sids, players["team"].astype(str), strict=True))
        info_faceit = faceit_svc.match_info(
            entry["id"], sids, (header or {}).get("server_name"), teams,
        )
        # unlinked FACEIT demos (server name only, no match UUID) can never
        # produce levels/ELO, so they are stored as non-FACEIT entries.
        if info_faceit is not None and info_faceit.get("match_id"):
            if info_faceit.get("configured"):
                faceit_at = time.time()
            faceit = {
                "levels": info_faceit.get("levels") or {},
                "elo": info_faceit.get("elo") or {},
            }
    except Exception:  # noqa: BLE001 - FACEIT data is optional enrichment
        faceit = None
    return ranks, mode, faceit, faceit_at


def _faceit_stale(entry: dict, path: Path) -> bool:
    """Whether an existing rank cache should be re-extracted for FACEIT data.

    Only runs while a FACEIT API key is configured: caches from before FACEIT
    support are refreshed once for demos that can link to a FACEIT match, and
    a lookup that found no players is retried hourly (API hiccup or the key
    was missing back then). Populated results are kept as the match-time
    snapshot and never re-fetched.
    """
    from sources.faceit import api_key

    if not api_key():
        return False
    try:
        data = store.read_json(str(path))
    except Exception:  # noqa: BLE001 - an unreadable cache is simply stale
        return True
    if "faceit" not in data:
        from server.services.faceit import demo_match_id

        return demo_match_id(entry.get("id") or "") is not None
    faceit = data.get("faceit")
    if not isinstance(faceit, dict) or faceit.get("levels") or faceit.get("elo"):
        return False
    try:
        age = time.time() - float(data.get("faceit_at") or 0)
    except (TypeError, ValueError):
        return True
    return age >= _FACEIT_RETRY


def schedule(jobs, entries: list[dict]) -> bool:
    """Fill missing rank metadata in one background job. Return whether to poll."""
    todo = []
    with _lock:
        for entry in entries:
            path = _path(entry)
            if not path or str(path) in _running:
                continue
            if not path.is_file() or _faceit_stale(entry, path):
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
                    ranks, mode, faceit, faceit_at = _extract(entry)
                    os.makedirs(path.parent, exist_ok=True)
                    store.write_json(
                        str(path),
                        {"ranks": ranks, "mode": mode, "faceit": faceit, "faceit_at": faceit_at},
                    )
                except Exception:  # One unreadable demo must not stop the remaining matches.
                    os.makedirs(path.parent, exist_ok=True)
                    store.write_json(
                        str(path),
                        {"ranks": {}, "mode": None, "faceit": None, "faceit_at": None},
                    )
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
