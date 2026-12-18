"""Small in-process job manager for explicit local import/download operations."""

from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any
from collections.abc import Callable


@dataclass
class Job:
    id: str
    kind: str
    status: str = "queued"
    progress: float = 0.0
    message: str = "Queued"
    result: Any = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    cancel_event: threading.Event = field(default_factory=threading.Event)
    lock: threading.RLock = field(default_factory=threading.RLock)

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

    def submit(self, kind: str, work: Callable) -> str:
        with self._lock:
            if self._closed:
                raise RuntimeError("Job manager is closed")
            job = Job(id=uuid.uuid4().hex, kind=kind)
            self._jobs[job.id] = job
            self._trim()
            self._pool.submit(self._run, job, work)
            return job.id

    @staticmethod
    def _run(job: Job, work: Callable) -> None:
        job.update(status="running", message="Starting", progress=0.0)

        def progress(done: int, total: int | None = None, unit: str = "bytes") -> None:
            fraction = min(0.99, done / total) if total and total > 0 else job.progress
            job.update(progress=fraction, message=(f"{done:,} / {total:,} {unit}" if total else f"{done:,} {unit}"))

        try:
            result = work(progress, job.cancel_event.is_set)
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

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(str(job_id))
        return job.snapshot() if job else None

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(str(job_id))
        if job is None or job.status not in {"queued", "running"}:
            return False
        job.cancel_event.set()
        job.update(message="Cancellation requested")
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
        self._pool.shutdown(wait=wait, cancel_futures=True)
