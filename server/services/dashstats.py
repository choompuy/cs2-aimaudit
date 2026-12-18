"""Background fill of the per-match summary cache the Dashboard aggregates read.

A library match whose summary is missing, stale or computed for another player is
"pending" in the Dashboard bundle. One job parses those demos one at a time; a
demo that fails or lacks the player is remembered so it is not retried until the
server restarts (the Matches page shows why).
"""

from __future__ import annotations

import threading
from collections.abc import Callable

import core
import core.matchstats as matchstats
import store
from core.loader import load_demo_cached


def analyze(demo_id: str, me_sid: str) -> str:
    """Parse one library demo and cache its summary: "ok" | "noplayer" | "skip"."""
    entry = store.get_demo(demo_id)
    if entry is None or entry.get("status") == "missing":
        return "skip"
    path = core.decompressed_demo(store.demo_path(entry), tag=entry["id"][:8])
    demo, _ = load_demo_cached(path)
    if me_sid not in set(demo.players["sid"]):
        return "noplayer"
    matchstats.ensure(demo, entry, me_sid)
    return "ok"


class StatsQueue:
    """At most one recompute job at a time; ids that did not produce a summary
    are skipped by later runs for the same player."""

    def __init__(self, analyze_one: Callable[[str, str], str] = analyze):
        self._analyze = analyze_one
        self._lock = threading.Lock()
        self._job_id: str | None = None
        self._tried: dict[str, set[str]] = {}

    def start(self, jobs, pending: list[str], player: str) -> str | None:
        """The running job's id, a new job's id, or None when nothing is left to do."""
        with self._lock:
            current = jobs.get(self._job_id) if self._job_id else None
            if current and current["status"] in {"queued", "running"}:
                return self._job_id
            tried = self._tried.setdefault(player, set())
            todo = [demo_id for demo_id in pending if demo_id not in tried]
            if not todo:
                return None
            self._job_id = jobs.submit("dashboard-stats", self._work(todo, player, tried))
            return self._job_id

    def _work(self, todo: list[str], player: str, tried: set[str]):
        def work(progress, cancelled) -> dict:
            outcome = {"ok": 0, "noplayer": 0, "skip": 0, "error": 0}
            for done, demo_id in enumerate(todo):
                if cancelled():
                    break
                progress(done, len(todo), "matches")
                try:
                    state = self._analyze(demo_id, player)
                except Exception:  # noqa: BLE001 - one bad demo must not stop the queue
                    state = "error"
                outcome[state] = outcome.get(state, 0) + 1
                if state != "ok":
                    with self._lock:
                        tried.add(demo_id)
            return outcome

        return work
