"""The Dashboard's recompute queue: library matches whose cached summary is missing,
stale or belongs to another player are parsed on a background thread, one at a time.

The Dashboard reads only the per-match JSON cache; the worker thread and its
heartbeat live in jobqueue.JobQueue.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from jobqueue import HEARTBEAT_S, JobQueue  # noqa: F401 - HEARTBEAT_S: the page's contract

ACTIVE = ("queued", "running")
# a job's outcome, read by the page's status line
DONE_STATES = ("done", "noplayer", "skip", "error", "cancelled")


@dataclass
class Job:
    demo_id: str
    label: str  # what the status line calls it (the map)
    state: str = "queued"  # queued | running | done | noplayer | error | cancelled
    error: str = ""  # the exception text of a failed parse


class StatsQueue(JobQueue):
    """``analyze(demo_id, me_sid) -> "ok" | "noplayer" | "skip"`` recomputes one match's
    summary (never returns "error": it raises). Runs on the worker thread; `me_sid`
    is the queue's current player (the page sets it every run, so a profile switch
    mid-queue is picked up by the next job - the thread never touches Streamlit)."""

    ACTIVE = ACTIVE
    THREAD_NAME = "aimaudit-stats"

    def __init__(
        self,
        analyze: Callable[[str, "str | None"], str],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(clock)
        self._analyze = analyze
        self.player: str | None = None  # the sid the summaries are computed for

    def set_player(self, me_sid: str) -> None:
        """Remember whose summaries the queue computes."""
        self.player = me_sid

    def add(self, demo_id: str, label: str) -> bool:
        """Queue a match; False when it is already waiting or running."""
        return self._submit(demo_id, Job(demo_id, label))

    def counts(self) -> dict[str, int]:
        """How many jobs sit in each state."""
        with self._lock:
            out = {s: 0 for s in ("queued", "running") + DONE_STATES}
            for j in self._jobs.values():
                out[j.state] = out.get(j.state, 0) + 1
            return out

    def _run(self, job: Job) -> None:
        self._set(job, state="running")
        try:
            out = self._analyze(job.demo_id, self.player)
            state = "done" if out == "ok" else (out if out in DONE_STATES else "error")
        except Exception as e:  # noqa: BLE001 - one broken demo must not stop the queue
            state = "error"
            self._set(job, error=f"{type(e).__name__}: {e}"[:200])
        self._set(job, state=state)
