"""
Fetch plumbing shared by tools/fetch_icons.py and tools/fetch_radars.py:
the fixed-UA https GET, the atomic .part write, and the launcher-mode
failure mark (`.fetch_failed`, retried no sooner than a day later).

Both fetchers run only on explicit user action (a button or the launcher
flag); the app itself never touches the network. `present()` stays in
each tool - what "the artifact set is complete" means differs between
the icon manifest and the radar calibration.
"""

from __future__ import annotations

import os
import sys
import time
import urllib.request
from collections.abc import Callable

USER_AGENT = "cs2-aimaudit"
RETRY_AFTER_S = 24 * 3600  # after a failed automatic download, wait this long
FAILED_MARK = ".fetch_failed"


def get(url: str, timeout: float = 60.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https host
        return resp.read()


def write(path: str, data: bytes) -> None:
    tmp = path + ".part"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def recently_failed(dest: str) -> bool:
    try:
        return time.time() - os.path.getmtime(os.path.join(dest, FAILED_MARK)) < RETRY_AFTER_S
    except OSError:
        return False


def mark_failed(dest: str, err: Exception | str) -> None:
    """Remember a launcher-mode failure so it is not retried for a day."""
    try:
        os.makedirs(dest, exist_ok=True)
        with open(os.path.join(dest, FAILED_MARK), "w", encoding="utf-8") as fh:
            fh.write(str(err))
    except OSError:
        pass


def clear_failed(dest: str) -> None:
    try:
        os.remove(os.path.join(dest, FAILED_MARK))
    except OSError:
        pass


def run(
    dest: str,
    *,
    what: str,
    if_missing: bool,
    opt_out: str,
    present: Callable[[], bool],
    download: Callable[[float], int],
) -> int:
    """One download of a map artifact set; `download(timeout)` returns the number of maps.

    Launcher mode (`if_missing`) never fails the start: it does nothing when the set is
    there, the `opt_out` variable is set or a download failed within a day."""
    if if_missing:
        if os.environ.get(opt_out) or present():
            return 0
        if recently_failed(dest):
            print(f"  {what}: the download failed recently; retrying tomorrow.")
            return 0
        print(f"  Downloading: {what.lower()}...")
    try:
        count = download(20 if if_missing else 60)
    except Exception as exc:  # noqa: BLE001 - one message for any failure
        print(f"{what}: download failed: {exc}", file=sys.stderr)
        if not if_missing:
            return 1
        mark_failed(dest, exc)
        return 0
    clear_failed(dest)
    print(f"  {what} ready: {count} maps in {dest}")
    return 0
