import threading
import time

from server.services.jobs import JobManager


def test_job_manager_tracks_progress_and_result():
    manager = JobManager(workers=1)
    finished = threading.Event()

    def work(progress, _cancel):
        progress(5, 10)
        finished.set()
        return {"ok": True}

    try:
        job_id = manager.submit("test", work)
        assert finished.wait(1)
        for _ in range(100):
            job = manager.get(job_id)
            if job["status"] == "succeeded":
                break
            time.sleep(0.005)
        assert job["status"] == "succeeded"
        assert job["progress"] == 1.0
        assert job["result"] == {"ok": True}
    finally:
        manager.close()


def test_job_manager_cancellation_is_visible():
    manager = JobManager(workers=1)
    started = threading.Event()

    def work(_progress, cancel):
        started.set()
        while not cancel():
            time.sleep(0.002)
        return None

    try:
        job_id = manager.submit("cancel", work)
        assert started.wait(1)
        assert manager.cancel(job_id) is True
        for _ in range(100):
            job = manager.get(job_id)
            if job["status"] == "cancelled":
                break
            time.sleep(0.005)
        assert job["status"] == "cancelled"
        assert manager.cancel(job_id) is False
    finally:
        manager.close()
