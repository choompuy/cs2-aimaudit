"""The Dashboard's recompute queue: library matches whose cached summary is missing,
stale or belongs to another player are parsed on a background thread, one at a time.

A Streamlit run must not parse (the Dashboard reads only the per-match JSON cache);
the thread lives on through the reruns and the page just reads the jobs. It stops when
told to (the user left the Dashboard: app.main) or when the page stopped asking about
it (the browser tab was closed: no heartbeat for HEARTBEAT_S).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, replace
from typing import Callable

HEARTBEAT_S = 150.0

ACTIVE = ("queued", "running")
# a job's outcome, read by the page's status line
DONE_STATES = ("done", "noplayer", "skip", "error", "cancelled")


@dataclass
class Job:
    demo_id: str
    label: str  # what the status line calls it (the map)
    state: str = "queued"  # queued | running | done | noplayer | error | cancelled
    error: str = ""  # the exception text of a failed parse


class StatsQueue:
    """``analyze(demo_id, me_sid) -> "ok" | "noplayer" | "skip"`` recomputes one match's
    summary (never returns "error": it raises). Runs on the worker thread; `me_sid`
    is the queue's current player (the page sets it every run, so a profile switch
    mid-queue is picked up by the next job - the thread never touches Streamlit)."""

    def __init__(
        self,
        analyze: Callable[[str, "str | None"], str],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._analyze = analyze
        self._clock = clock
        self._lock = threading.RLock()
        self._jobs: dict[str, Job] = {}
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._seen = clock()
        self.player: str | None = None  # the sid the summaries are computed for

    def set_player(self, me_sid: str) -> None:
        """Remember whose summaries the queue computes (the page sets it every run,
        so a profile switch mid-queue is picked up by the next job)."""
        self.player = me_sid

    # ---------------------------------------------------------------- page side
    def add(self, demo_id: str, label: str) -> bool:
        """Queue a match; False when it is already waiting or running."""
        with self._lock:
            job = self._jobs.get(demo_id)
            if job is not None and job.state in ACTIVE:
                return False
            if not self.active():
                self._cancel.clear()
            self._jobs[demo_id] = Job(demo_id, label)
            self._seen = self._clock()
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._work, name="aimaudit-stats", daemon=True
                )
                self._thread.start()
            return True

    def jobs(self) -> list[Job]:
        """A snapshot, in queue order."""
        with self._lock:
            return [replace(j) for j in self._jobs.values()]

    def counts(self) -> dict[str, int]:
        """How many jobs sit in each state."""
        with self._lock:
            out = {s: 0 for s in ("queued", "running", "done", "noplayer", "skip",
                                  "error", "cancelled")}
            for j in self._jobs.values():
                out[j.state] = out.get(j.state, 0) + 1
            return out

    def active(self) -> bool:
        with self._lock:
            return any(j.state in ACTIVE for j in self._jobs.values())

    def signature(self) -> tuple:
        """What the page shows of the queue: a change asks for a full redraw."""
        with self._lock:
            return tuple((j.demo_id, j.state) for j in self._jobs.values())

    def touch(self) -> None:
        """The page is still there (see HEARTBEAT_S)."""
        self._seen = self._clock()

    def cancel(self) -> None:
        """Stop the running parse and drop the waiting ones."""
        with self._lock:
            self._cancel.set()
            for j in self._jobs.values():
                if j.state == "queued":
                    j.state = "cancelled"

    def wait(self, timeout: float | None = None) -> bool:
        """Block until the worker is idle (tests). True when it is."""
        t = self._thread
        if t is not None:
            t.join(timeout)
            return not t.is_alive()
        return True

    # -------------------------------------------------------------- worker side
    def _stopped(self) -> bool:
        if self._clock() - self._seen > HEARTBEAT_S:
            self._cancel.set()  # nobody is looking any more: the tab is gone
        return self._cancel.is_set()

    def _next(self) -> Job | None:
        with self._lock:
            if self._stopped():
                for j in self._jobs.values():
                    if j.state == "queued":
                        j.state = "cancelled"
                return None
            return next((j for j in self._jobs.values() if j.state == "queued"), None)

    def _work(self) -> None:
        while True:
            job = self._next()
            if job is None:
                return
            with self._lock:
                job.state = "running"
            try:
                out = self._analyze(job.demo_id, self.player)
                state = "done" if out == "ok" else (
                    out if out in DONE_STATES else "error"
                )
            except Exception as e:  # noqa: BLE001 - one broken demo must not stop the queue
                state, err = "error", f"{type(e).__name__}: {e}"
                with self._lock:
                    job.error = err[:200]
            with self._lock:
                job.state = state
