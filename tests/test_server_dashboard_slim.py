from fastapi.testclient import TestClient

from server.app import create_app


def test_bundle_slice_keeps_only_requested_parts(monkeypatch):
    full = {"player": "1", "trends": {"rating": [1], "kd": [2], "adr": [3]}, "matches": [{"id": 1}], "data": {}}
    monkeypatch.setattr("server.api.dashboard.build_dashboard_bundle", lambda spec: full)
    monkeypatch.setattr("server.api.dashboard.localize_dashboard_bundle", lambda bundle, lang: bundle)
    client = TestClient(create_app(token="t"), base_url="http://127.0.0.1", headers={"X-AimAudit-Token": "t"})
    whole = client.get("/api/dashboard/bundle").json()
    assert set(whole["trends"]) == {"rating", "kd", "adr"} and "matches" in whole
    part = client.get("/api/dashboard/bundle?trends=rating,adr&matches=false").json()
    assert set(part["trends"]) == {"rating", "adr"} and "matches" not in part and part["player"] == "1"
    assert client.get("/api/dashboard/bundle?trends=").json()["trends"] == {}
    assert full["trends"].keys() == {"rating", "kd", "adr"}  # the cached bundle is untouched
