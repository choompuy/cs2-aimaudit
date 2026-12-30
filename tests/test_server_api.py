"""Contract tests for the first FastAPI migration slice."""

import time

from fastapi.testclient import TestClient

from server.app import create_app
from server.schemas import FilterSpec


def client():
    app = create_app(token="test-token")
    return TestClient(app, base_url="http://127.0.0.1")


def test_health_and_version_are_public():
    with client() as c:
        assert c.get("/api/health").json()["status"] == "ok"
        assert c.get("/api/version").json()["api_version"] == "1"


def test_api_requires_token_and_rejects_foreign_host():
    with client() as c:
        assert c.get("/api/library").status_code == 401
        assert c.get("/api/library", headers={"X-AimAudit-Token": "test-token", "Host": "evil.example"}).status_code == 400


def test_i18n_falls_back_to_english():
    with client() as c:
        response = c.get("/api/i18n/xx", headers={"X-AimAudit-Token": "test-token"})
        assert response.status_code == 200
        assert response.json()["lang"] == "en"


def test_library_etag_and_data_version():
    with client() as c:
        headers = {"X-AimAudit-Token": "test-token"}
        first = c.get("/api/library", headers=headers)
        assert first.status_code == 200
        assert first.headers["cache-control"] == "no-cache"
        assert first.headers["x-data-version"] == first.json()["signature"]
        second = c.get("/api/library", headers={**headers, "If-None-Match": first.headers["etag"]})
        assert second.status_code == 304


def test_filter_spec_validation_and_core_adapter():
    spec = FilterSpec(period="all", side="CT", weapons=("ak47",), distance_min=5)
    core_filter = spec.core_filters()
    assert core_filter.side == "CT"
    assert core_filter.weapons == {"ak47"}
    assert FilterSpec(period="all").core_filters().empty()


def test_filter_query_contract():
    with client() as c:
        response = c.get(
            "/api/filters?period=30d&side=T&weapons=ak47&weapons=m4a1",
            headers={"X-AimAudit-Token": "test-token"},
        )
        assert response.status_code == 200
        assert response.json()["period"] == "30d"
        assert response.json()["weapons"] == ["ak47", "m4a1"]


def test_ttl_lru_cache_expires_and_evicts_oldest():
    from server.services.cache import TTLCache

    now = [10.0]
    cache = TTLCache(maxsize=2, ttl=5, clock=lambda: now[0])
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a") == 1  # a becomes most recently used
    cache.set("c", 3)
    assert cache.get("b") is None
    assert cache.get("a") == 1
    now[0] += 6
    assert cache.get("a") is None


def test_demo_cache_accepts_library_ids_not_paths():
    from server.services.cache import DemoLRU

    cache = DemoLRU(maxsize=3, workers=1)
    try:
        import pytest

        with pytest.raises(KeyError):
            cache.submit("not-a-library-id")
    finally:
        cache.close()


def test_dashboard_bundle_returns_empty_state_without_saved_player(monkeypatch):
    # the machine's own Steam login must not leak into the test
    monkeypatch.setattr("sources.accounts.active_steam_id64", lambda: "")
    with client() as c:
        response = c.get(
            "/api/dashboard/bundle?period=all",
            headers={"X-AimAudit-Token": "test-token"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["player"] is None
        assert body["counts"] == {"matches": 0, "rounds": 0, "duels": 0}
        assert body["unsupported_filters"] == ["exclude_multi_target"]


def test_dashboard_tab_rejects_unknown_tab():
    with client() as c:
        response = c.get(
            "/api/dashboard/not-a-tab",
            headers={"X-AimAudit-Token": "test-token"},
        )
        assert response.status_code == 422


def test_match_filter_contract_validates_round_and_distance_ranges():
    import pytest
    from pydantic import ValidationError
    from server.schemas import MatchFilterSpec

    spec = MatchFilterSpec(side="CT", round_from=3, round_to=8, results=("kill",))
    assert spec.round_from == 3
    assert spec.results == ("kill",)
    with pytest.raises(ValidationError):
        MatchFilterSpec(round_from=8, round_to=3)
    with pytest.raises(ValidationError):
        MatchFilterSpec(round_from=2)
    with pytest.raises(ValidationError):
        MatchFilterSpec(distance_min=100, distance_max=20)


def test_match_replay_route_rejects_invalid_round_before_parsing(monkeypatch):
    from concurrent.futures import Future
    from types import SimpleNamespace

    app = create_app(token="test-token")
    demo = SimpleNamespace(round_windows={1: (10, 20)})
    future = Future()
    future.set_result(demo)
    monkeypatch.setattr(app.state.demo_cache, "submit", lambda _demo_id: future)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        response = c.get(
            "/api/matches/demo-id/replay/2",
            headers={"X-AimAudit-Token": "test-token"},
        )
    assert response.status_code == 404


def test_match_bundle_reports_unparsable_demo_as_422(monkeypatch):
    from concurrent.futures import Future

    app = create_app(token="test-token")
    future = Future()
    future.set_exception(Exception("UnknownFile"))
    monkeypatch.setattr(app.state.demo_cache, "submit", lambda _demo_id: future)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        response = c.get(
            "/api/matches/broken-id/bundle",
            headers={"X-AimAudit-Token": "test-token"},
        )
    assert response.status_code == 422
    assert response.json()["message"] == "Demo file could not be parsed"


def test_match_bundle_endpoint_uses_demo_cache(monkeypatch):
    from concurrent.futures import Future
    import server.api.matches as match_api

    demo = object()
    app = create_app(token="test-token")
    future = Future()
    future.set_result(demo)
    monkeypatch.setattr(app.state.demo_cache, "submit", lambda _demo_id: future)
    monkeypatch.setattr(
        match_api, "build_match_bundle",
        lambda received, **kwargs: {"demo": received is demo, "filters": kwargs["spec"].model_dump(mode="json")},
    )
    with TestClient(app, base_url="http://127.0.0.1") as c:
        response = c.get(
            "/api/matches/demo-id/bundle?side=CT&round_from=2&round_to=5&results=kill",
            headers={"X-AimAudit-Token": "test-token"},
        )
    assert response.status_code == 200
    assert response.json()["demo"] is True
    assert response.json()["filters"]["side"] == "CT"
    assert response.json()["filters"]["results"] == ["kill"]


def test_session_token_bootstrap_requires_local_browser_origin():
    with client() as c:
        denied = c.get("/api/session")
        assert denied.status_code == 403
        denied_cross_site = c.get(
            "/api/session",
            headers={"Origin": "https://example.com", "Sec-Fetch-Site": "cross-site"},
        )
        assert denied_cross_site.status_code == 403
        allowed = c.get(
            "/api/session",
            headers={"Origin": "http://127.0.0.1:5173", "Sec-Fetch-Site": "same-origin"},
        )
        allowed_without_origin = c.get("/api/session", headers={"Sec-Fetch-Site": "same-origin"})
        allowed_without_fetch_metadata = c.get("/api/session", headers={"Origin": "http://127.0.0.1:5173"})
        assert allowed.status_code == 200
        assert allowed_without_origin.status_code == 200
        assert allowed_without_fetch_metadata.status_code == 200
        assert allowed.json()["token"] == "test-token"


def test_match_replay_payload_endpoint_returns_not_found_for_unknown_round(monkeypatch):
    from concurrent.futures import Future
    from types import SimpleNamespace

    app = create_app(token="test-token")
    future = Future()
    future.set_result(SimpleNamespace(round_windows={}))
    monkeypatch.setattr(app.state.demo_cache, "submit", lambda _demo_id: future)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        response = c.get(
            "/api/matches/demo-id/replay/3/payload?lang=ru",
            headers={"X-AimAudit-Token": "test-token"},
        )
    assert response.status_code == 404


def test_match_replay_payload_forwards_locale_and_duel_selection(monkeypatch):
    from concurrent.futures import Future
    from types import SimpleNamespace
    import server.viewmodels.replay as replay_vm

    app = create_app(token="test-token")
    future = Future()
    future.set_result(SimpleNamespace(round_windows={1: (10, 20)}))
    monkeypatch.setattr(app.state.demo_cache, "submit", lambda _demo_id: future)
    monkeypatch.setattr(
        replay_vm, "build_replay_payload",
        lambda _demo, round_no, **kwargs: {"round": round_no, **kwargs},
    )
    with TestClient(app, base_url="http://127.0.0.1") as c:
        response = c.get(
            "/api/matches/demo-id/replay/1/payload?lang=ru&tick=17&victim=7656119",
            headers={"X-AimAudit-Token": "test-token"},
        )
    assert response.status_code == 200
    assert response.json() == {
        "round": 1, "lang": "ru", "selected_tick": 17, "selected_victim": "7656119",
    }


def test_filter_query_contract_supports_multi_select_and_date_ranges():
    with client() as c:
        response = c.get(
            "/api/filters?period=dates&date_from=2026-01-01&date_to=2026-01-31"
            "&maps=de_mirage&maps=de_ancient&weapons=ak47&weapons=awp"
            "&classes=rifle&side=CT&duel_type=opening&distance_min=100&distance_max=1500",
            headers={"X-AimAudit-Token": "test-token"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["maps"] == ["de_mirage", "de_ancient"]
    assert body["weapons"] == ["ak47", "awp"]
    assert body["classes"] == ["rifle"]
    assert body["date_from"] == "2026-01-01"
    assert body["duel_type"] == "opening"
    assert body["distance_max"] == 1500


def test_settings_get_and_account_update(monkeypatch):
    import store

    accounts = {"version": 1, "share_codes": [{"code": "existing"}]}
    monkeypatch.setattr(store, "read_accounts", lambda: dict(accounts))
    monkeypatch.setattr(store, "write_accounts", lambda value: accounts.update(value) or True)
    with client() as c:
        headers = {"X-AimAudit-Token": "test-token"}
        response = c.get("/api/settings", headers=headers)
        assert response.status_code == 200
        assert "storage" in response.json()
        saved = c.put(
            "/api/settings/accounts",
            headers=headers,
            json={"steam_id64": "76561198000000000", "replays_dir": "D:/CS2/replays"},
        )
    assert saved.status_code == 200
    assert accounts["steam_id64"] == "76561198000000000"
    assert accounts["share_codes"] == [{"code": "existing"}]


def test_settings_rejects_invalid_steam_id():
    with client() as c:
        response = c.put(
            "/api/settings/accounts",
            headers={"X-AimAudit-Token": "test-token"},
            json={"steam_id64": "1234", "replays_dir": ""},
        )
    assert response.status_code == 422


def test_demo_upload_is_streamed_to_library(monkeypatch):
    import store

    captured = {}
    monkeypatch.setattr(store, "add_demo", lambda file, name: captured.update({"bytes": file.read(), "name": name}) or {"id": "demo123", "name": "fixture", "size": len(captured["bytes"])})
    with client() as c:
        response = c.post(
            "/api/settings/library/upload?filename=fixture.dem",
            headers={"X-AimAudit-Token": "test-token", "Content-Type": "application/octet-stream"},
            content=b"demo-payload",
        )
    assert response.status_code == 200
    assert captured == {"bytes": b"demo-payload", "name": "fixture.dem"}
    assert response.json()["id"] == "demo123"


def test_demo_upload_rejects_unsupported_extension():
    with client() as c:
        response = c.post(
            "/api/settings/library/upload?filename=notes.txt",
            headers={"X-AimAudit-Token": "test-token", "Content-Type": "application/octet-stream"},
            content=b"not a demo",
        )
    assert response.status_code == 415


def test_library_delete_requires_existing_demo_and_removes_it(monkeypatch):
    import store

    monkeypatch.setattr(store, "get_demo", lambda demo_id: {"id": demo_id})
    monkeypatch.setattr(store, "delete_demo", lambda demo_id: 321)
    with client() as c:
        response = c.delete("/api/library/demo123", headers={"X-AimAudit-Token": "test-token"})
    assert response.status_code == 200
    assert response.json() == {"freed_bytes": 321, "demo_id": "demo123"}


def test_library_delete_returns_404_for_unknown_demo(monkeypatch):
    import store

    monkeypatch.setattr(store, "get_demo", lambda _demo_id: None)
    with client() as c:
        response = c.delete("/api/library/missing", headers={"X-AimAudit-Token": "test-token"})
    assert response.status_code == 404


def test_import_status_without_share_code(monkeypatch):
    import sources.steam as steam
    import sources.inbox as inbox

    monkeypatch.setattr(steam, "helper_installed", lambda: False)
    monkeypatch.setattr(inbox, "cs2_replays_dirs", lambda _override="": [])
    with client() as c:
        headers = {"X-AimAudit-Token": "test-token"}
        status = c.get("/api/import/status", headers=headers)
        removed_endpoint = c.post("/api/import/share-code", headers=headers, json={"code": "bad-code"})
    assert status.status_code == 200
    assert status.json()["helper_installed"] is False
    assert removed_endpoint.status_code in (404, 405)


def test_job_endpoint_returns_not_found_for_unknown_job():
    with client() as c:
        response = c.get("/api/jobs/not-a-job", headers={"X-AimAudit-Token": "test-token"})
    assert response.status_code == 404


def test_refresh_import_runs_as_background_job(monkeypatch):
    import sources

    monkeypatch.setattr(sources, "list_matches", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(sources, "write_cache", lambda *_args, **_kwargs: None)
    with client() as c:
        headers = {"X-AimAudit-Token": "test-token"}
        started = c.post("/api/import/refresh", headers=headers)
        assert started.status_code == 200
        job_id = started.json()["job_id"]
        job = None
        for _ in range(100):
            response = c.get(f"/api/jobs/{job_id}", headers=headers)
            job = response.json()
            if job["status"] in {"succeeded", "failed", "cancelled"}:
                break
            import time
            time.sleep(0.005)
    assert job["status"] == "succeeded"
    assert job["result"]["count"] == 0


def test_dashboard_bundle_returns_server_localized_insights(monkeypatch):
    import server.api.dashboard as dashboard_api

    monkeypatch.setattr(
        dashboard_api, "build_dashboard_bundle",
        lambda _spec: {"player": "76561198000000000", "data": {
            "focus": {"key": "dins_unused", "kind": "unused", "kw": {"v": 425.0, "n": 12}},
            "insights": [],
        }},
    )
    with client() as c:
        response = c.get("/api/dashboard/bundle?lang=ru", headers={"X-AimAudit-Token": "test-token"})
    assert response.status_code == 200
    assert response.json()["localized"]["lang"] == "ru"
    assert "гранат" in response.json()["localized"]["focus"]["text"]


def test_fastapi_serves_built_react_spa_and_assets(tmp_path, monkeypatch):
    import server.app as server_app

    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id='root'>AimAudit</div>", encoding="utf-8")
    (assets / "app.js").write_text("window.aimaudit = true;", encoding="utf-8")
    monkeypatch.setattr(server_app, "_web_dist_dir", lambda: dist)
    app = server_app.create_app(token="test-token")
    with TestClient(app, base_url="http://127.0.0.1") as c:
        root = c.get("/")
        deep_link = c.get("/match/demo/overview")
        asset = c.get("/assets/app.js")
        api_missing = c.get("/api/not-found", headers={"X-AimAudit-Token": "test-token"})
    assert root.status_code == 200 and "AimAudit" in root.text
    assert deep_link.status_code == 200 and "AimAudit" in deep_link.text
    assert asset.status_code == 200 and "aimaudit" in asset.text
    assert api_missing.status_code == 404


def test_stats_queue_runs_once_and_skips_failed_demos():
    """The Dashboard recompute: one job at a time; ids that gave no summary are not retried."""
    from server.services.dashstats import StatsQueue
    from server.services.jobs import JobManager

    seen: list[str] = []

    def analyze(demo_id, player):
        seen.append(demo_id)
        if demo_id == "bad":
            raise ValueError("broken demo")
        return "noplayer" if demo_id == "other" else "ok"

    jobs = JobManager(workers=1)
    queue = StatsQueue(analyze)
    job_id = queue.start(jobs, ["a", "bad", "other"], "me")
    deadline = time.monotonic() + 5
    while jobs.get(job_id)["status"] in {"queued", "running"} and time.monotonic() < deadline:
        time.sleep(0.01)
    job = jobs.get(job_id)
    assert job["status"] == "succeeded"
    assert job["result"] == {"ok": 1, "noplayer": 1, "skip": 0, "error": 1}
    assert seen == ["a", "bad", "other"]

    assert queue.start(jobs, ["bad", "other"], "me") is None  # both remembered
    assert queue.start(jobs, ["bad"], "someone-else") is not None  # per player
    jobs.close(wait=True)


def test_accounts_endpoint_lists_and_sets_active(monkeypatch):
    import store

    saved = {"version": 1, "steam_id64": "76561198000000001"}
    monkeypatch.setattr(store, "read_accounts", lambda: dict(saved))
    monkeypatch.setattr(store, "write_accounts", lambda value: saved.update(value) or True)
    monkeypatch.setattr(
        "server.api.accounts.local_accounts",
        lambda: [{"steam_id64": "76561198000000002", "name": "Alt"}],
    )
    monkeypatch.setattr("server.api.accounts.active_steam_id64", lambda: "")
    with client() as c:
        headers = {"X-AimAudit-Token": "test-token"}
        body = c.get("/api/accounts", headers=headers).json()
        # no stored choice → falls back to the configured SteamID64
        assert body["active"] == "76561198000000001"
        assert {a["steam_id64"] for a in body["accounts"]} == {
            "76561198000000001",
            "76561198000000002",
        }
        put = c.put(
            "/api/accounts/active",
            headers=headers,
            json={"steam_id64": "76561198000000002"},
        )
        assert put.status_code == 200
        assert put.json()["active"] == "76561198000000002"
        assert saved["active_account"] == "76561198000000002"


def test_library_account_filter_keeps_unknown_rows(monkeypatch):
    import store
    from server.schemas import LibraryMatch

    matches = [
        LibraryMatch(key="a", demo_state="downloaded", account="111"),
        LibraryMatch(key="b", demo_state="downloaded", account="222"),
        LibraryMatch(key="c", demo_state="downloaded", account=None),
    ]
    monkeypatch.setattr("server.api.library.library_snapshot", lambda: (matches, "sig"))
    monkeypatch.setattr("server.services.library_ranks.schedule", lambda jobs, entries: False)
    monkeypatch.setattr(store, "read_accounts", lambda: {})
    with client() as c:
        headers = {"X-AimAudit-Token": "test-token"}
        all_rows = c.get("/api/library?account=all", headers=headers).json()["matches"]
        assert {m["key"] for m in all_rows} == {"a", "b", "c"}
        some = c.get("/api/library?account=111", headers=headers).json()["matches"]
        assert {m["key"] for m in some} == {"a", "c"}
