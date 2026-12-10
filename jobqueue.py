"""The worker-thread queue behind both background jobs: the Matches downloads
(downloads.py) and the Dashboard recompute (aggqueue.py).

A Streamlit run must not hold a long job: any click reruns the script and stops the
run. The thread lives on through the reruns; the page only reads the jobs. It stops
when told to (the user left the page: app.main) or when the page stopped asking about
the queue (the browser tab was closed: no heartbeat for HEARTBEAT_S).

A subclass sets ACTIVE (the states that count as waiting/running), THREAD_NAME, and
implements ``_run(job)`` (one job, on the worker thread; it sets the job's final state).
"""

from __future__ import annotations

import threading
import time
from dataclasses import replace
from typing import Callable

# the page touches the queue every second while it works; a closed tab stops touching
# it. Generous: a hidden tab's timers slow down to one a minute.
HEARTBEAT_S = 150.0


class JobQueue:
    ACTIVE: tuple[str, ...] = ("queued",)
    THREAD_NAME = "aimaudit-jobs"

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.RLock()
        self._jobs: dict = {}
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._seen = clock()

    # ---------------------------------------------------------------- page side
    def _submit(self, key: str, job) -> bool:
        """Queue a job; False when its key is already waiting or running."""
        with self._lock:
            cur = self._jobs.get(key)
            if cur is not None and cur.state in self.ACTIVE:
                return False
            if not self.active():
                self._cancel.clear()
            self._jobs[key] = job
            self._seen = self._clock()
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._work, name=self.THREAD_NAME, daemon=True
                )
                self._thread.start()
            return True

    def jobs(self) -> list:
        """A snapshot, in queue order."""
        with self._lock:
            return [replace(j) for j in self._jobs.values()]

    def active(self) -> bool:
        with self._lock:
            return any(j.state in self.ACTIVE for j in self._jobs.values())

    def signature(self) -> tuple:
        """What the page shows of the queue: a change asks for a full redraw."""
        with self._lock:
            return tuple((k, j.state) for k, j in self._jobs.items())

    def touch(self) -> None:
        """The page is still there (see HEARTBEAT_S)."""
        self._seen = self._clock()

    def cancel(self) -> None:
        """Stop the running job and drop the waiting ones."""
        with self._lock:
            self._cancel.set()
            self._drop_queued()

    def wait(self, timeout: float | None = None) -> bool:
        """Block until the worker is idle (tests). True when it is."""
        t = self._thread
        if t is not None:
            t.join(timeout)
            return not t.is_alive()
        return True

    # -------------------------------------------------------------- worker side
    def _drop_queued(self) -> None:
        for j in self._jobs.values():
            if j.state == "queued":
                j.state = "cancelled"

    def _stopped(self) -> bool:
        if self._clock() - self._seen > HEARTBEAT_S:
            self._cancel.set()  # nobody is looking any more: the tab is gone
        return self._cancel.is_set()

    def _next(self):
        with self._lock:
            if self._stopped():
                self._drop_queued()
                return None
            return next((j for j in self._jobs.values() if j.state == "queued"), None)

    def _set(self, job, **kw) -> None:
        with self._lock:
            for k, v in kw.items():
                setattr(job, k, v)

    def _work(self) -> None:
        while (job := self._next()) is not None:
            self._run(job)

    def _run(self, job) -> None:  # pragma: no cover - the subclass's
        raise NotImplementedError
