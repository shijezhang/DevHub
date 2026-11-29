from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.database import Base, Database
from app.main import create_app
from app.tests.conftest import (
    FakeKeychain,
    _kill_runtime_processes,
    create_service,
    python_command,
    wait_for_status,
)


def _prepare(tmp_path: Path, name: str = "data") -> Settings:
    settings = Settings(
        data_dir=tmp_path / name,
        enable_scheduler=False,
        allow_test_hosts=True,
        frontend_dist=tmp_path / "frontend-dist",
    )
    settings.ensure_dirs()
    database = Database(settings.db_path)
    Base.metadata.create_all(database.engine)
    database.dispose()
    return settings


def _client(settings: Settings) -> TestClient:
    return TestClient(
        create_app(settings, keychain=FakeKeychain()),
        base_url="http://127.0.0.1:8765",
        raise_server_exceptions=True,
    )


def test_configuration_persists_across_restart(tmp_path):
    settings = _prepare(tmp_path)
    with _client(settings) as first:
        create_service(first, name="Persistent", description="keep me")
        first.patch(
            "/api/v1/settings",
            json={"dev_directories": [str(tmp_path)], "scan_interval_seconds": 4},
        )

    with _client(settings) as second:
        services = second.get("/api/v1/services").json()
        assert len(services) == 1
        assert services[0]["name"] == "Persistent"
        assert services[0]["description"] == "keep me"
        settings_body = second.get("/api/v1/settings").json()
        assert settings_body["scan_interval_seconds"] == 4
        assert settings_body["dev_directories"] == [str(tmp_path)]


def test_managed_process_recovered_after_restart(tmp_path):
    settings = _prepare(tmp_path)
    try:
        with _client(settings) as first:
            service = create_service(first, name="Recoverable")
            started = first.post(f"/api/v1/services/{service['id']}/start")
            assert started.status_code == 200
            pid = first.get(f"/api/v1/services/{service['id']}").json()["runtime"]["pid"]
            assert pid

        with _client(settings) as second:
            detail = second.get(f"/api/v1/services/{service['id']}").json()
            assert detail["runtime"]["status"] == "RUNNING"
            assert detail["runtime"]["pid"] == pid

            stopped = second.post(f"/api/v1/services/{service['id']}/stop", json={})
            assert stopped.status_code == 200
            assert stopped.json()["status"] == "STOPPED"
    finally:
        _kill_runtime_processes(settings)


def test_auto_start_runs_once_on_startup(tmp_path):
    settings = _prepare(tmp_path, name="auto-data")
    marker = tmp_path / "auto-started.txt"
    script = (
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).write_text('started')\n"
        "import time\n"
        "time.sleep(60)\n"
    )
    try:
        with _client(settings) as first:
            response = first.post(
                "/api/v1/services",
                json={
                    "name": "Auto Service",
                    "command": python_command(script),
                    "working_directory": str(tmp_path),
                    "auto_start": True,
                },
            )
            assert response.status_code == 201, response.text
            service_id = response.json()["id"]
            assert response.json()["auto_start"] is True
            # Not running until the next backend startup.
            assert response.json()["runtime"]["status"] == "STOPPED"

        with _client(settings) as second:
            wait_for_status(second, service_id, "RUNNING", timeout=8)
            assert marker.exists()
            stopped = second.post(f"/api/v1/services/{service_id}/stop", json={})
            assert stopped.status_code == 200
    finally:
        _kill_runtime_processes(settings)
