"""Small in-process job manager for explicit local import/download operations."""

from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any
from collections.abc import Callable


def _unpaused() -> threading.Event:
    event = threading.Event()
    event.set()
    return event


@dataclass
class Job:
    id: str
    kind: str
    status: str = "queued"
    progress: float = 0.0
    progress_done: int | None = None
    progress_total: int | None = None
    progress_unit: str | None = None
    paused: bool = False
    message: str = "Queued"
    title: str | None = None
    result: Any = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    cancel_event: threading.Event = field(default_factory=threading.Event)
    pause_event: threading.Event = field(default_factory=_unpaused)
    lock: threading.RLock = field(default_factory=threading.RLock)
    work: Callable | None = field(default=None, repr=False)

    def update(self, **values) -> None:
        with self.lock:
            for key, value in values.items():
                setattr(self, key, value)
            self.updated_at = time.time()

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "id": self.id, "kind": self.kind, "status": self.status,
                "progress": self.progress, "message": self.message,
                "progress_done": self.progress_done, "progress_total": self.progress_total,
                "progress_unit": self.progress_unit, "paused": self.paused,
                "title": self.title,
                "result": self.result, "error": self.error,
                "created_at": self.created_at, "updated_at": self.updated_at,
            }


class JobManager:
    def __init__(self, *, workers: int = 2, max_jobs: int = 64):
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="aimaudit-job")
        self._max_jobs = max_jobs
        self._jobs: dict[str, Job] = {}
        self._lock = threading.RLock()
        self._closed = False

    def submit(self, kind: str, work: Callable, *, title: str | None = None) -> str:
        with self._lock:
            if self._closed:
                raise RuntimeError("Job manager is closed")
            job = Job(id=uuid.uuid4().hex, kind=kind, title=title, work=work)
            self._jobs[job.id] = job
            self._trim()
            self._pool.submit(self._run, job, work)
            return job.id

    @staticmethod
    def _run(job: Job, work: Callable) -> None:
        job.update(status="running", message="Starting", progress=0.0)

        def progress(done: int, total: int | None = None, unit: str = "bytes") -> None:
            fraction = min(0.99, done / total) if total and total > 0 else job.progress
            job.update(
                progress=fraction,
                progress_done=done,
                progress_total=total,
                progress_unit=unit,
                message=(f"{done:,} / {total:,} {unit}" if total else f"{done:,} {unit}"),
            )

        # the cancel callable doubles as a pause gate: work polls it between
        # chunks/items, so a cleared pause_event stalls the job mid-flight
        def gate() -> bool:
            job.pause_event.wait()
            return job.cancel_event.is_set()

        try:
            result = work(progress, gate)
            if job.cancel_event.is_set():
                job.update(status="cancelled", message="Cancelled", progress=0.0)
            else:
                job.update(status="succeeded", message="Completed", progress=1.0, result=result)
        except Exception as exc:  # noqa: BLE001 - job errors are returned to the local UI
            from sources.model import DownloadCancelled

            if isinstance(exc, DownloadCancelled):
                job.update(status="cancelled", message="Cancelled", progress=0.0)
            else:
                job.update(status="failed", message="Failed", error=str(exc) or type(exc).__name__)

    def list(self, *, limit: int = 50) -> list[dict]:
        """Active jobs first (oldest queued first), then the most recently finished."""
        with self._lock:
            jobs = list(self._jobs.values())
        active = sorted(
            (job for job in jobs if job.status in {"queued", "running"}),
            key=lambda job: job.created_at,
        )
        done = sorted(
            (job for job in jobs if job.status not in {"queued", "running"}),
            key=lambda job: job.updated_at,
            reverse=True,
        )
        snapshots = []
        for job in (*active, *done)[:limit]:
            snapshot = job.snapshot()
            # results can be large (a full match list); the tray only polls status.
            # download/import results are tiny and carry the demo_id the UI links
            # to; refresh toasts show the match count, so keep just that field.
            if job.kind == "refresh_matches":
                result = snapshot.get("result")
                if isinstance(result, dict):
                    snapshot["result"] = {"count": result.get("count")}
            elif job.kind not in {"download_demo", "import_local_demo", "refresh_faceit", "install_helper"}:
                snapshot.pop("result", None)
            snapshots.append(snapshot)
        return snapshots

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(str(job_id))
        return job.snapshot() if job else None

    def retry(self, job_id: str) -> bool:
        """Re-run a finished job's stored work under the same id, so the UI's
        card/toast keeps tracking one object instead of spawning duplicates."""
        with self._lock:
            if self._closed:
                return False
            job = self._jobs.get(str(job_id))
            if job is None or job.status not in {"failed", "cancelled"} or job.work is None:
                return False
            work = job.work
        job.update(
            status="queued",
            progress=0.0,
            progress_done=None,
            progress_total=None,
            progress_unit=None,
            paused=False,
            message="Queued",
            error=None,
            result=None,
        )
        job.cancel_event.clear()
        job.pause_event.set()
        self._pool.submit(self._run, job, work)
        return True

    def pause(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(str(job_id))
        if job is None:
            return False
        with job.lock:
            if job.status not in {"queued", "running"} or job.paused:
                return False
            job.paused = True
            job.pause_event.clear()
            job.message = "Paused"
            job.updated_at = time.time()
        return True

    def resume(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(str(job_id))
        if job is None:
            return False
        with job.lock:
            if not job.paused:
                return False
            job.paused = False
            job.pause_event.set()
            job.message = "Resumed"
            job.updated_at = time.time()
        return True

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(str(job_id))
        if job is None or job.status not in {"queued", "running"}:
            return False
        job.cancel_event.set()
        job.pause_event.set()  # release a paused job so the gate can report the cancel
        job.update(message="Cancellation requested", paused=False)
        return True

    def _trim(self) -> None:
        if len(self._jobs) <= self._max_jobs:
            return
        completed = sorted(
            (job for job in self._jobs.values() if job.status not in {"queued", "running"}),
            key=lambda job: job.updated_at,
        )
        while len(self._jobs) > self._max_jobs and completed:
            self._jobs.pop(completed.pop(0).id, None)

    def close(self, wait: bool = True) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            for job in self._jobs.values():
                if job.status in {"queued", "running"}:
                    job.cancel_event.set()
                    job.pause_event.set()
        self._pool.shutdown(wait=wait, cancel_futures=True)
