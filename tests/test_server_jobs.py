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


def test_job_manager_lists_active_first_then_recent():
    manager = JobManager(workers=2)
    release = threading.Event()

    def slow(_progress, _cancel):
        release.wait(2)
        return None

    def quick(_progress, _cancel):
        return {"ok": True}

    try:
        first_id = manager.submit("slow", slow)
        done_id = manager.submit("quick", quick)
        second_id = manager.submit("slow", slow)
        for _ in range(200):
            if manager.get(done_id)["status"] == "succeeded":
                break
            time.sleep(0.005)

        ids = [job["id"] for job in manager.list()]
        # active jobs keep their submission order, finished ones come last
        assert ids[:2] == [first_id, second_id]
        assert ids[2] == done_id
    finally:
        release.set()
        manager.close()


def test_job_manager_retry_reruns_the_same_job():
    manager = JobManager(workers=1)
    calls = []

    def flaky(_progress, _cancel):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return {"ok": True}

    def wait_status(job_id, wanted):
        for _ in range(200):
            if manager.get(job_id)["status"] == wanted:
                return
            time.sleep(0.005)
        raise AssertionError(f"job never reached {wanted}")

    try:
        job_id = manager.submit("flaky", flaky)
        wait_status(job_id, "failed")
        assert manager.retry(job_id) is True
        wait_status(job_id, "succeeded")
        job = manager.get(job_id)
        assert job["result"] == {"ok": True}
        assert job["error"] is None
        assert len(calls) == 2
        # a succeeded job cannot be retried
        assert manager.retry(job_id) is False
    finally:
        manager.close()


def test_job_manager_pause_stalls_until_resume():
    manager = JobManager(workers=1)
    ticks = []

    def work(_progress, cancel):
        for _ in range(50):
            if cancel():
                return "cancelled"
            ticks.append(1)
            time.sleep(0.01)
        return "done"

    try:
        job_id = manager.submit("pause", work)
        for _ in range(200):
            if manager.get(job_id)["status"] == "running":
                break
            time.sleep(0.005)
        assert manager.pause(job_id) is True
        assert manager.get(job_id)["paused"] is True
        time.sleep(0.05)
        stalled = len(ticks)
        time.sleep(0.05)
        assert len(ticks) == stalled
        assert manager.resume(job_id) is True
        for _ in range(300):
            if manager.get(job_id)["status"] == "succeeded":
                break
            time.sleep(0.005)
        assert manager.get(job_id)["status"] == "succeeded"
    finally:
        manager.close()


def test_job_manager_cancel_releases_a_paused_job():
    manager = JobManager(workers=1)
    started = threading.Event()

    def work(_progress, cancel):
        started.set()
        while not cancel():
            time.sleep(0.002)
        return None

    try:
        job_id = manager.submit("pause-cancel", work)
        assert started.wait(1)
        assert manager.pause(job_id) is True
        time.sleep(0.02)
        assert manager.get(job_id)["status"] == "running"
        assert manager.cancel(job_id) is True
        for _ in range(200):
            if manager.get(job_id)["status"] == "cancelled":
                break
            time.sleep(0.005)
        assert manager.get(job_id)["status"] == "cancelled"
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
