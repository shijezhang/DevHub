from __future__ import annotations

import os
import shlex
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.database import Base, Database
from app.core.errors import SecretStoreError
from app.main import create_app
from app.models.service_runtime import ServiceRuntime


class FakeKeychain:
    def __init__(self) -> None:
        self.values: dict[tuple[str, str], str] = {}
        self.fail = False

    def _check(self) -> None:
        if self.fail:
            raise SecretStoreError("Keychain unavailable in test")

    def set_secret(self, service_id: str, key: str, value: str) -> None:
        self._check()
        self.values[(service_id, key)] = value

    def get_secret(self, service_id: str, key: str) -> str | None:
        self._check()
        return self.values.get((service_id, key))

    def delete_secret(self, service_id: str, key: str) -> None:
        self._check()
        self.values.pop((service_id, key), None)


@dataclass
class AppContext:
    app: object
    client: TestClient
    container: object
    keychain: FakeKeychain
    settings: Settings
    tmp_path: Path


def _kill_runtime_processes(settings: Settings) -> None:
    if not settings.db_path.exists():
        return
    try:
        db = Database(settings.db_path)
        with db.session() as session:
            runtimes = list(session.scalars(select(ServiceRuntime)).all())
            rows = [
                (runtime.pid, runtime.process_create_time, runtime.pgid)
                for runtime in runtimes
                if runtime.pid is not None
            ]
        db.dispose()
    except Exception:
        return

    import psutil

    for pid, create_time, pgid in rows:
        try:
            proc = psutil.Process(pid)
            if create_time is not None and abs(proc.create_time() - create_time) > 0.05:
                continue
        except Exception:
            continue
        try:
            if pgid is not None and pgid > 1:
                try:
                    os.killpg(pgid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    pass
            else:
                os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except Exception:
            pass


@pytest.fixture
def app_context(tmp_path: Path):
    settings = Settings(
        data_dir=tmp_path / "data",
        enable_scheduler=False,
        allow_test_hosts=True,
        frontend_dist=tmp_path / "frontend-dist",
    )
    settings.ensure_dirs()
    database = Database(settings.db_path)
    Base.metadata.create_all(database.engine)
    database.dispose()

    keychain = FakeKeychain()
    app = create_app(settings, keychain=keychain)
    try:
        with TestClient(
            app, base_url="http://127.0.0.1:8765", raise_server_exceptions=True
        ) as client:
            context = AppContext(
                app=app,
                client=client,
                container=app.state.container,
                keychain=keychain,
                settings=settings,
                tmp_path=tmp_path,
            )
            yield context
    finally:
        _kill_runtime_processes(settings)
        time.sleep(0.1)


@pytest.fixture
def client(app_context: AppContext) -> TestClient:
    return app_context.client


@pytest.fixture
def container(app_context: AppContext):
    return app_context.container


@pytest.fixture
def spawn_process():
    processes: list[subprocess.Popen] = []

    def spawn(
        args: list[str], cwd: str | Path | None = None
    ) -> subprocess.Popen:
        process = subprocess.Popen(
            args,
            cwd=str(cwd) if cwd is not None else None,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        processes.append(process)
        return process

    yield spawn

    for process in processes:
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except PermissionError:
                pass
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass


def python_command(script: str) -> str:
    return f"{shlex.quote(sys.executable)} -u -c {shlex.quote(script)}"


def create_service(client: TestClient, **overrides):
    payload = {
        "name": "Test Service",
        "working_directory": str(Path.cwd()),
        "command": python_command("import time; time.sleep(30)"),
    }
    payload.update(overrides)
    response = client.post("/api/v1/services", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def wait_for_status(client: TestClient, service_id: str, status: str, timeout: float = 5.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = client.get(f"/api/v1/services/{service_id}").json()["runtime"]["status"]
        if last == status:
            return
        time.sleep(0.1)
    raise AssertionError(f"service {service_id} did not reach {status}, last={last}")
