from __future__ import annotations

import socket
import time

import psutil

from app.repositories.service_repository import ServiceRepository
from app.services.process_tree import ProcessState
from app.tests.conftest import create_service, python_command


def wait_for_log(client, service_id: str, needle: str, timeout: float = 4.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/services/{service_id}/logs?lines=50")
        if response.status_code == 200 and any(
            needle in line for line in response.json()["lines"]
        ):
            return response.json()["lines"]
        time.sleep(0.15)
    raise AssertionError(f"log {needle!r} not found for service {service_id}")


def test_start_streams_logs_and_stops(client):
    script = (
        "import time\n"
        "for i in range(400):\n"
        "    print('tick-log', i, flush=True)\n"
        "    time.sleep(0.05)\n"
    )
    service = create_service(client, command=python_command(script))
    started = client.post(f"/api/v1/services/{service['id']}/start")
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["status"] == "RUNNING"

    detail = client.get(f"/api/v1/services/{service['id']}").json()
    pid = detail["runtime"]["pid"]
    assert pid and psutil.Process(pid).is_running()
    assert detail["management_mode"] == "MANAGED"

    lines = wait_for_log(client, service["id"], "tick-log")
    assert lines

    metrics = client.get(f"/api/v1/services/{service['id']}/metrics").json()
    assert metrics["cpu_percent"] == 0.0

    processes = client.get(f"/api/v1/services/{service['id']}/processes").json()
    assert processes["processes"]
    assert processes["processes"][0]["pid"] == pid

    started_at = time.monotonic()
    stopped = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "STOPPED"
    assert time.monotonic() - started_at < 5

    after = client.get(f"/api/v1/services/{service['id']}").json()
    assert after["runtime"]["status"] == "STOPPED"
    assert after["runtime"]["pid"] is None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_port(port: int, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.1)
    raise AssertionError(f"port {port} did not start listening")


def test_service_ports_include_child_processes(client, tmp_path):
    port = _free_port()
    child_script = (
        "import socket, time\n"
        "s = socket.socket()\n"
        "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        f"s.bind(('127.0.0.1', {port}))\n"
        "s.listen()\n"
        "time.sleep(30)\n"
    )
    parent_script = (
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, '-u', '-c', {child_script!r}])\n"
        "time.sleep(30)\n"
    )
    service = create_service(
        client,
        name="Child listener",
        command=python_command(parent_script),
        working_directory=str(tmp_path),
    )
    assert client.post(f"/api/v1/services/{service['id']}/start").status_code == 200
    _wait_port(port)

    assert client.get("/api/v1/ports/listening").status_code == 200
    detail = client.get(f"/api/v1/services/{service['id']}").json()
    assert port in [binding["port"] for binding in detail["ports"]]

    summary = client.get("/api/v1/dashboard/summary").json()
    assert summary["active_ports"] >= 1

    stopped = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "STOPPED"


def test_restart_creates_new_process(client):
    service = create_service(client, name="Restartable")
    assert client.post(f"/api/v1/services/{service['id']}/start").status_code == 200
    first_pid = client.get(f"/api/v1/services/{service['id']}").json()["runtime"]["pid"]

    restarted = client.post(f"/api/v1/services/{service['id']}/restart", json={})
    assert restarted.status_code == 200, restarted.text
    assert restarted.json()["status"] == "RUNNING"
    second_pid = client.get(f"/api/v1/services/{service['id']}").json()["runtime"]["pid"]
    assert first_pid and second_pid and first_pid != second_pid
    assert client.post(f"/api/v1/services/{service['id']}/stop", json={}).status_code == 200


def test_identity_mismatch_blocks_termination(client, container):
    service = create_service(client, name="Identity")
    assert client.post(f"/api/v1/services/{service['id']}/start").status_code == 200
    runtime = client.get(f"/api/v1/services/{service['id']}").json()["runtime"]
    pid = runtime["pid"]
    create_time = runtime["process_create_time"]
    assert pid and create_time

    with container.db.session() as session:
        stored = ServiceRepository(session).get_runtime(service["id"])
        assert stored is not None
        stored.process_create_time = create_time + 100

    rejected = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    assert rejected.status_code == 409
    assert "身份" in rejected.json()["detail"] or "创建时间" in rejected.json()["detail"]
    assert psutil.Process(pid).is_running()

    with container.db.session() as session:
        stored = ServiceRepository(session).get_runtime(service["id"])
        stored.process_create_time = create_time

    stopped = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "STOPPED"


def test_managed_stop_escalates_to_sigkill(client):
    script = (
        "import signal, time\n"
        "signal.signal(signal.SIGTERM, lambda *args: None)\n"
        "time.sleep(60)\n"
    )
    service = create_service(client, name="Stubborn", command=python_command(script))
    started = client.post(f"/api/v1/services/{service['id']}/start")
    assert started.status_code == 200
    pid = client.get(f"/api/v1/services/{service['id']}").json()["runtime"]["pid"]
    assert pid

    begin = time.monotonic()
    stopped = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    elapsed = time.monotonic() - begin
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "STOPPED"
    assert 4 <= elapsed < 12
    assert not psutil.pid_exists(pid)


def test_expected_port_conflict_does_not_kill_owner(client):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    port = sock.getsockname()[1]
    try:
        # Refresh the scanner snapshot so the conflict is visible.
        assert client.get("/api/v1/ports/listening").status_code == 200
        service = create_service(client, name="Conflict", expected_ports=[port])
        response = client.post(f"/api/v1/services/{service['id']}/start")
        assert response.status_code == 409
        assert str(port) in response.json()["detail"]
        # The listener owned by this test must still accept connections.
        probe = socket.create_connection(("127.0.0.1", port), timeout=1)
        probe.close()
    finally:
        sock.close()


def test_start_missing_executable_reports_error(client, tmp_path):
    service = create_service(
        client,
        name="Missing binary",
        command="definitely-not-a-real-binary-xyz",
        working_directory=str(tmp_path),
    )
    response = client.post(f"/api/v1/services/{service['id']}/start")
    assert response.status_code == 500
    assert "可执行文件" in response.json()["detail"]
    detail = client.get(f"/api/v1/services/{service['id']}").json()
    assert detail["runtime"]["status"] == "ERROR"
    assert detail["runtime"]["pid"] is None


def test_start_missing_working_directory(client):
    service = create_service(
        client,
        name="Missing workdir",
        working_directory="/definitely/not/a/real/directory",
    )
    response = client.post(f"/api/v1/services/{service['id']}/start")
    assert response.status_code == 422
    assert "工作目录" in response.json()["detail"]


def test_managed_stop_cleans_residual_group_after_leader_exit(
    client, container, tmp_path
):
    marker = tmp_path / "child.pid"
    script = (
        "import subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
        f"open({str(marker)!r}, 'w').write(str(child.pid))\n"
        "time.sleep(0.8)\n"
    )
    service = create_service(
        client,
        name="Residual group",
        command=python_command(script),
        working_directory=str(tmp_path),
    )
    started = client.post(f"/api/v1/services/{service['id']}/start")
    assert started.status_code == 200, started.text
    main_pid = client.get(f"/api/v1/services/{service['id']}").json()["runtime"]["pid"]
    assert main_pid

    deadline = time.monotonic() + 4
    while time.monotonic() < deadline and not marker.exists():
        time.sleep(0.05)
    child_pid = int(marker.read_text())

    def alive(pid: int) -> bool:
        try:
            return psutil.Process(pid).status() not in (
                psutil.STATUS_ZOMBIE,
                psutil.STATUS_DEAD,
            )
        except psutil.Error:
            return False

    while time.monotonic() < deadline and alive(main_pid):
        time.sleep(0.05)
    assert not alive(main_pid)
    assert alive(child_pid)

    changes = container.supervisor.reconcile()
    assert any(change.status == "ERROR" for change in changes)
    residual = client.get(f"/api/v1/services/{service['id']}").json()
    assert residual["runtime"]["status"] == "ERROR"
    assert residual["runtime"]["pid"] == main_pid
    rejected = client.delete(f"/api/v1/services/{service['id']}")
    assert rejected.status_code == 409

    stopped = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    assert stopped.status_code == 200, stopped.text
    assert stopped.json()["status"] == "STOPPED"

    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and psutil.pid_exists(child_pid):
        time.sleep(0.05)
    assert not psutil.pid_exists(child_pid)
    detail = client.get(f"/api/v1/services/{service['id']}").json()
    assert detail["runtime"]["status"] == "STOPPED"
    assert detail["runtime"]["pid"] is None


def test_reconcile_marks_unknown_when_identity_is_unreadable(
    client, container, monkeypatch
):
    service = create_service(client, name="Unreadable")
    started = client.post(f"/api/v1/services/{service['id']}/start")
    assert started.status_code == 200, started.text
    pid = client.get(f"/api/v1/services/{service['id']}").json()["runtime"]["pid"]
    assert pid

    monkeypatch.setattr(
        "app.services.process_supervisor.inspect_process",
        lambda *args, **kwargs: ProcessState.ACCESS_DENIED,
    )
    changes = container.supervisor.reconcile()
    assert any(change.status == "UNKNOWN" for change in changes)

    detail = client.get(f"/api/v1/services/{service['id']}").json()
    assert detail["runtime"]["status"] == "UNKNOWN"
    assert detail["runtime"]["pid"] == pid
    assert client.delete(f"/api/v1/services/{service['id']}").status_code == 409
    rejected = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    assert rejected.status_code == 409

    monkeypatch.undo()
    stopped = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "STOPPED"
