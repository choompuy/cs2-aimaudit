"""Contract tests for the first FastAPI migration slice."""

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


def test_dashboard_bundle_returns_empty_state_without_saved_player():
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


def test_match_bundle_endpoint_uses_demo_cache(monkeypatch):
    from concurrent.futures import Future
    from types import SimpleNamespace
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
        assert allowed.status_code == 200
        assert allowed.json()["token"] == "test-token"
        no_origin = c.get("/api/session", headers={"Sec-Fetch-Site": "same-origin"})
        assert no_origin.status_code == 200
        assert no_origin.json()["token"] == "test-token"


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
