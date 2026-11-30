"""
The Matches page's download queue: one per browser session, worked off by a
background thread.

A Streamlit run must not hold a download: any click reruns the script, which stops the
run (and a flag left in the session started the download over). The thread lives on
through the reruns; the page only reads the jobs. It stops when told to (the user
left the page: app.main) or when the page stopped asking about it (the browser tab
was closed: no heartbeat for HEARTBEAT_S).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, replace
from typing import Callable

from sources import model as sm

# the page's queue panel touches the queue every second while it works; a closed tab
# stops touching it. Generous: a hidden tab's timers slow down to one a minute.
HEARTBEAT_S = 150.0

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


class DownloadQueue:
    """
    ``fetch(rec, progress, cancel) -> entry`` downloads one demo into the library,
    ``analyze(entry)`` parses it (never raises). Both run on the worker thread.
    """

    def __init__(
        self,
        fetch: Callable[..., dict],
        analyze: Callable[[dict], None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._analyze = analyze
        self._clock = clock
        self._lock = threading.RLock()
        self._jobs: dict[str, Job] = {}
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._events: list[tuple[str, Job]] = []
        self._seen = clock()

    # ---------------------------------------------------------------- page side
    def add(self, key: str, rec, label: str, note: str = "") -> bool:
        """Queue a row; False when it is already waiting or running."""
        with self._lock:
            job = self._jobs.get(key)
            if job is not None and job.state in ACTIVE:
                return False
            if not self.active():
                self._cancel.clear()
            self._jobs[key] = Job(key, rec, label, note)
            self._seen = self._clock()
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._work, name="aimaudit-downloads", daemon=True
                )
                self._thread.start()
            return True

    def jobs(self) -> list[Job]:
        """A snapshot, in queue order."""
        with self._lock:
            return [replace(j) for j in self._jobs.values()]

    def get(self, key: str) -> Job | None:
        with self._lock:
            j = self._jobs.get(key)
            return replace(j) if j is not None else None

    def active(self) -> bool:
        with self._lock:
            return any(j.state in ACTIVE for j in self._jobs.values())

    def signature(self) -> tuple:
        """What the table shows of the queue: a change asks for a full redraw."""
        with self._lock:
            return tuple((j.key, j.state) for j in self._jobs.values())

    def touch(self) -> None:
        """The page is still there (see HEARTBEAT_S)."""
        self._seen = self._clock()

    def cancel(self) -> None:
        """Stop the running download and drop the waiting ones."""
        with self._lock:
            self._cancel.set()
            for j in self._jobs.values():
                if j.state == "queued":
                    j.state = "cancelled"

    def clear_finished(self) -> None:
        with self._lock:
            self._jobs = {k: j for k, j in self._jobs.items() if j.state in ACTIVE}

    def pop_events(self) -> list[tuple[str, Job]]:
        """("done" | "error", job) since the last call, for the page's toasts."""
        with self._lock:
            out, self._events = self._events, []
            return out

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

    def _set(self, job: Job, **kw) -> None:
        with self._lock:
            for k, v in kw.items():
                setattr(job, k, v)

    def _work(self) -> None:
        while True:
            job = self._next()
            if job is None:
                return
            self._set(job, state="downloading", done=0, total=None)

            def _progress(done: int, total, _job=job) -> None:
                self._set(_job, done=int(done), total=total)

            try:
                entry = self._fetch(job.rec, _progress, self._stopped)
            except sm.DownloadCancelled:
                self._set(job, state="cancelled")
                continue
            except sm.ProviderError as e:
                self._set(job, state="error", error=(e.key, e.kw))
                with self._lock:
                    self._events.append(("error", replace(job)))
                continue
            except Exception as e:  # noqa: BLE001 - one bad job must not stop the queue
                self._set(
                    job, state="error", error=("src_err_generic", {"err": str(e)})
                )
                with self._lock:
                    self._events.append(("error", replace(job)))
                continue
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
