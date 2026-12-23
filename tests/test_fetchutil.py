import pytest

from tools import fetchutil


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.delenv("AIMAUDIT_NO_X", raising=False)

    def call(*, if_missing, present=False, fails=False):
        calls = []

        def download(timeout):
            calls.append(timeout)
            if fails:
                raise OSError("offline")
            return 1

        code = fetchutil.run(
            str(tmp_path), what="Set", if_missing=if_missing, opt_out="AIMAUDIT_NO_X",
            present=lambda: present, download=download,
        )
        return code, calls

    return call


def test_launcher_mode_never_fails_and_waits_after_a_failure(run):
    assert run(if_missing=True, fails=True) == (0, [20])
    assert run(if_missing=True) == (0, [])


def test_a_manual_run_reports_failure_and_ignores_the_wait(run):
    assert run(if_missing=True, fails=True) == (0, [20])
    assert run(if_missing=False, fails=True) == (1, [60])
    assert run(if_missing=False) == (0, [60])
    assert run(if_missing=True) == (0, [20])


def test_launcher_mode_skips_a_present_or_opted_out_set(run, monkeypatch):
    assert run(if_missing=True, present=True) == (0, [])
    monkeypatch.setenv("AIMAUDIT_NO_X", "1")
    assert run(if_missing=True) == (0, [])
