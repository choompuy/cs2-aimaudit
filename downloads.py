"""
The Matches page's download queue: one per browser session, worked off by a
background thread (the thread and its heartbeat live in jobqueue.JobQueue).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from typing import Callable

from jobqueue import HEARTBEAT_S, JobQueue  # noqa: F401 - HEARTBEAT_S: the page's contract
from sources import model as sm

ACTIVE = ("queued", "downloading", "analyzing")


@dataclass
class Job:
    key: str  # the table row key
    rec: object  # sources.model.MatchRecord
    label: str  # what the panel calls it (the map)
    note: str = ""  # and what tells two of a map apart (the date)
    state: str = "queued"  # queued | downloading | analyzing | done | error | cancelled
    done: int = 0  # bytes so far
    total: int | None = None  # bytes in all (None: the server did not say)
    error: tuple | None = None  # (i18n key, kwargs) of a failure
    name: str = ""  # the library file name, once downloaded
    demo_id: str = ""  # and its library id: the dock opens the match by it


class DownloadQueue(JobQueue):
    """
    ``fetch(rec, progress, cancel) -> entry`` downloads one demo into the library,
    ``analyze(entry)`` parses it (never raises). Both run on the worker thread.
    """

    ACTIVE = ACTIVE
    THREAD_NAME = "aimaudit-downloads"

    def __init__(
        self,
        fetch: Callable[..., dict],
        analyze: Callable[[dict], None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(clock)
        self._fetch = fetch
        self._analyze = analyze
        self._events: list[tuple[str, Job]] = []

    def add(self, key: str, rec, label: str, note: str = "") -> bool:
        """Queue a row; False when it is already waiting or running."""
        return self._submit(key, Job(key, rec, label, note))

    def get(self, key: str) -> Job | None:
        with self._lock:
            j = self._jobs.get(key)
            return replace(j) if j is not None else None

    def clear_finished(self) -> None:
        with self._lock:
            self._jobs = {k: j for k, j in self._jobs.items() if j.state in ACTIVE}

    def pop_events(self) -> list[tuple[str, Job]]:
        """("done" | "error", job) since the last call, for the page's toasts."""
        with self._lock:
            out, self._events = self._events, []
            return out

    def _fail(self, job: Job, error: tuple) -> None:
        self._set(job, state="error", error=error)
        with self._lock:
            self._events.append(("error", replace(job)))

    def _run(self, job: Job) -> None:
        self._set(job, state="downloading", done=0, total=None)

        def _progress(done: int, total) -> None:
            self._set(job, done=int(done), total=total)

        try:
            entry = self._fetch(job.rec, _progress, self._stopped)
        except sm.DownloadCancelled:
            self._set(job, state="cancelled")
            return
        except sm.ProviderError as e:
            self._fail(job, (e.key, e.kw))
            return
        except Exception as e:  # noqa: BLE001 - one bad job must not stop the queue
            self._fail(job, ("src_err_generic", {"err": str(e)}))
            return
        self._set(
            job,
            state="analyzing",
            name=str(entry.get("name") or ""),
            demo_id=str(entry.get("id") or ""),
        )
        self._analyze(entry)
        self._set(job, state="done")
        with self._lock:
            self._events.append(("done", replace(job)))
