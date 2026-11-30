"""downloads.DownloadQueue: order, analysis, errors, stop, the heartbeat."""

import threading

import downloads
from sources import model as sm


def _queue(fetch, analyzed=None, clock=None):
    return downloads.DownloadQueue(
        fetch,
        lambda entry: (analyzed if analyzed is not None else []).append(entry["name"]),
        **({"clock": clock} if clock else {}),
    )


def test_queue_runs_in_order_and_analyzes():
    seen, analyzed = [], []
    go = threading.Event()

    def fetch(rec, progress, cancel):
        go.wait(5)  # "a" is still running while it is clicked again
        seen.append(rec)
        progress(5, 10)
        return {"name": f"{rec}.dem", "id": f"id-{rec}"}

    q = _queue(fetch, analyzed)
    assert q.add("a", "A", "A label") and q.add("b", "B", "B label")
    assert not q.add("a", "A", "again"), "a waiting / running row is not queued twice"
    go.set()
    assert q.wait(10)
    assert q.get("a").demo_id == "id-A", "a finished job knows its library id (the dock opens it)"
    assert seen == ["A", "B"] and analyzed == ["A.dem", "B.dem"]
    assert [j.state for j in q.jobs()] == ["done", "done"] and not q.active()
    assert [k for k, _ in q.pop_events()] == ["done", "done"] and q.pop_events() == []
    q.clear_finished()
    assert q.jobs() == []


def test_queue_error_does_not_stop_the_rest():
    def fetch(rec, progress, cancel):
        if rec == "bad":
            raise sm.NetworkError("down")
        return {"name": rec}

    q = _queue(fetch)
    q.add("x", "bad", "x")
    q.add("y", "good", "y")
    assert q.wait(10)
    x, y = q.get("x"), q.get("y")
    assert x.state == "error" and x.error[0] == "src_err_net"
    assert y.state == "done"


def test_cancel_stops_the_running_and_drops_the_waiting():
    started = threading.Event()

    def fetch(rec, progress, cancel):
        started.set()
        while not cancel():
            threading.Event().wait(0.01)
        raise sm.DownloadCancelled("stop")

    q = _queue(fetch)
    q.add("a", "A", "a")
    q.add("b", "B", "b")
    assert started.wait(5)
    q.cancel()
    assert q.wait(5)
    assert [j.state for j in q.jobs()] == ["cancelled", "cancelled"] and not q.active()
    # a new click starts a fresh queue
    q2_seen = []
    q._fetch = lambda rec, progress, cancel: q2_seen.append(rec) or {"name": rec}
    assert q.add("a", "A", "a") and q.wait(5) and q.get("a").state == "done" and q2_seen == ["A"]


def test_no_heartbeat_stops_the_queue():
    now = [0.0]
    started = threading.Event()

    def fetch(rec, progress, cancel):
        started.set()
        while not cancel():
            threading.Event().wait(0.01)
        raise sm.DownloadCancelled("stop")

    q = _queue(fetch, clock=lambda: now[0])
    q.add("a", "A", "a")
    assert started.wait(5)
    now[0] += downloads.HEARTBEAT_S + 1  # the tab is gone: nobody touches the queue
    assert q.wait(5) and q.get("a").state == "cancelled"


def test_guard_script_survives_streamlit_sanitizer():
    """st.html runs its body through DOMPurify (SAFE_FOR_XML): a "<" followed by a
    letter or "/" anywhere inside the script (even in a comment) drops the WHOLE
    script, and with it the leave warning and the delete questions."""
    import json
    import re

    from views import matches as mv

    body = mv._GUARD % {"active": "false", "msg": json.dumps("x"), "ask": json.dumps({"del_": "q"})}
    inner = body.split("<script>", 1)[1].rsplit("</script>", 1)[0]
    assert not re.search(r"<[/\w!?]", inner), "the guard script must not contain '<tag'-like text"
