from __future__ import annotations

from app.tests.conftest import create_service


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == "1.0.0"


def test_host_header_is_validated(client):
    response = client.get("/api/v1/health", headers={"host": "evil.example.com"})
    assert response.status_code == 400


def test_origin_is_validated_for_mutations(client):
    rejected = client.post(
        "/api/v1/services",
        json={"name": "Blocked"},
        headers={"origin": "http://evil.example.com"},
    )
    assert rejected.status_code == 403

    allowed = client.post(
        "/api/v1/services",
        json={"name": "Allowed"},
        headers={"origin": "http://127.0.0.1:8765"},
    )
    assert allowed.status_code == 201


def test_settings_update_and_validation(client):
    response = client.get("/api/v1/settings")
    assert response.status_code == 200
    assert response.json()["scan_interval_seconds"] == 3.0

    updated = client.patch(
        "/api/v1/settings",
        json={
            "dev_directories": ["~/Projects"],
            "scan_interval_seconds": 5,
            "sample_interval_seconds": 2.5,
            "log_max_mb": 4,
            "log_backup_count": 2,
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["scan_interval_seconds"] == 5.0
    assert body["dev_directories"][0].endswith("Projects")
    assert body["log_max_mb"] == 4

    invalid = client.patch(
        "/api/v1/settings", json={"dev_directories": ["relative/path"]}
    )
    assert invalid.status_code == 422


def test_service_create_update_validation(client):
    created = create_service(
        client,
        name="Validated",
        description="demo",
        tags=["api", "api"],
        expected_ports=[8123],
        web_url="http://127.0.0.1:8123",
    )
    assert created["tags"] == ["api"]
    assert created["expected_ports"] == [8123]
    assert created["start_configuration_error"] is None

    invalid_url = client.post(
        "/api/v1/services",
        json={"name": "Bad URL", "web_url": "file:///etc/passwd"},
    )
    assert invalid_url.status_code == 422

    auto_without_config = client.post(
        "/api/v1/services", json={"name": "Auto", "auto_start": True}
    )
    assert auto_without_config.status_code == 422

    patched = client.patch(
        f"/api/v1/services/{created['id']}",
        json={"name": "Renamed", "command": None, "working_directory": None},
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["name"] == "Renamed"
    assert body["command"] is None
    assert body["working_directory"] is None
    assert body["start_configuration_error"] is not None

    listed = client.get("/api/v1/services").json()
    assert len(listed) == 1
    assert listed[0]["name"] == "Renamed"


def test_minimal_service_has_start_configuration_error(client):
    created = create_service(client, name="Minimal", command=None, working_directory=None)
    assert created["start_configuration_error"]
    response = client.post(f"/api/v1/services/{created['id']}/start")
    assert response.status_code == 422
    assert "启动" in response.json()["detail"]


def test_delete_service_requires_stopped(client):
    service = create_service(client)
    started = client.post(f"/api/v1/services/{service['id']}/start")
    assert started.status_code == 200

    rejected = client.delete(f"/api/v1/services/{service['id']}")
    assert rejected.status_code == 409

    stopped = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    assert stopped.status_code == 200
    deleted = client.delete(f"/api/v1/services/{service['id']}")
    assert deleted.status_code == 204
    assert client.get("/api/v1/services").json() == []


def test_dashboard_empty_summary(client):
    summary = client.get("/api/v1/dashboard/summary")
    assert summary.status_code == 200
    body = summary.json()
    assert body["running_services"] == 0
    assert body["registered_services"] == 0
    assert body["active_ports"] == 0
    assert body["last_scan_at"] is not None


def test_unknown_service_subresources_return_404(client):
    for path in ("metrics", "processes", "logs"):
        response = client.get(f"/api/v1/services/missing/{path}")
        assert response.status_code == 404, (path, response.text)
    response = client.post("/api/v1/services/missing/health-check")
    assert response.status_code == 404


def test_dashboard_events_and_top_resources_are_served(client):
    create_service(client, name="Dashboard Service")

    events = client.get("/api/v1/dashboard/events").json()["events"]
    assert any(event["event_type"] == "service.created" for event in events)

    top = client.get("/api/v1/dashboard/top-resources")
    assert top.status_code == 200
    body = top.json()
    assert body["cpu"] == []
    assert body["memory"] == []
