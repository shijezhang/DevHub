from __future__ import annotations

import os
import socket
import sys
import time
from pathlib import Path

import psutil

from app.core.time import utcnow
from app.services.discovery_engine import analyze_bindings, match_dev_directory
from app.services.port_scanner import PortBinding, ProcessMetadata, parse_lsof_output


def test_parse_lsof_output():
    text = (
        "p123\n"
        "cControlCe\\x20X\n"
        "f15\n"
        "n*:7000\n"
        "TST=LISTEN\n"
        "f16\n"
        "n[::1]:8080\n"
        "f17\n"
        "n127.0.0.1:3000\n"
    )
    parsed = parse_lsof_output(text)
    assert [(item.pid, item.local_address, item.port) for item in parsed] == [
        (123, "*", 7000),
        (123, "::1", 8080),
        (123, "127.0.0.1", 3000),
    ]
    assert parsed[0].process_name == "ControlCe X"


def test_match_dev_directory_longest_prefix(tmp_path):
    root = tmp_path / "Projects"
    nested = root / "agent"
    nested.mkdir(parents=True)
    assert match_dev_directory(str(nested / "backend"), [str(root)]) == str(
        Path(os.path.realpath(root))
    )
    assert match_dev_directory("/tmp/elsewhere", [str(root)]) is None


def _binding(pid, port, *, cwd, uid, create_time, command="node server.js", name="node"):
    return PortBinding(
        protocol="tcp",
        local_address="127.0.0.1",
        port=port,
        pid=pid,
        process_name=name,
        process_create_time=create_time,
        command=command,
        ppid=1,
        cwd=cwd,
        uid=uid,
    )


def test_analyze_groups_candidates_and_excludes_others(tmp_path):
    dev = tmp_path / "Projects"
    agent = dev / "agent"
    frontier = dev / "frontier"
    agent.mkdir(parents=True)
    frontier.mkdir()
    uid = os.getuid()
    bindings = [
        _binding(100, 8100, cwd=str(agent), uid=uid, create_time=1000.0),
        _binding(100, 8101, cwd=str(agent), uid=uid, create_time=1000.0),
        _binding(200, 8150, cwd=str(dev), uid=uid, create_time=2000.0),
        _binding(
            300,
            7000,
            cwd="/",
            uid=uid,
            create_time=3000.0,
            command="/System/Library/ControlCenter",
            name="ControlCenter",
        ),
        _binding(400, 9000, cwd="/", uid=uid + 1, create_time=4000.0),
        _binding(
            501,
            8200,
            cwd="/tmp",
            uid=uid,
            create_time=5001.0,
            command="esbuild --serve",
            name="esbuild",
        ),
    ]
    ancestors = {
        501: [
            ProcessMetadata(
                pid=500,
                name="npm",
                cmdline=["npm", "run", "dev"],
                create_time=5000.0,
                ppid=1,
                cwd=str(frontier),
                uid=uid,
            )
        ]
    }
    candidates, other = analyze_bindings(
        bindings=bindings,
        dev_directories=[str(dev)],
        registered={(200, 2000.0)},
        dismissed={"100-1000000"},
        current_uid=uid,
        ancestor_provider=lambda pid: ancestors.get(pid, []),
        discovered_at=utcnow(),
    )
    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.pid == 500
    assert candidate.ports == [8200]
    assert candidate.command == "npm run dev"
    assert candidate.name == "frontier"
    assert candidate.project_path == str(frontier)

    assert {(binding.pid, binding.port) for binding in other} == {(300, 7000), (400, 9000)}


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


def test_discovery_claim_and_adopted_stop(client, container, spawn_process, tmp_path):
    workdir = tmp_path / "project"
    workdir.mkdir()
    port = _free_port()
    script = (
        "import socket, time\n"
        "s = socket.socket()\n"
        "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        f"s.bind(('127.0.0.1', {port}))\n"
        "s.listen()\n"
        "time.sleep(60)\n"
    )
    external = spawn_process([sys.executable, "-u", "-c", script], cwd=workdir)
    _wait_port(port)

    settings = client.patch(
        "/api/v1/settings", json={"dev_directories": [str(workdir)]}
    )
    assert settings.status_code == 200

    response = client.get("/api/v1/discovery/candidates")
    assert response.status_code == 200
    candidates = response.json()["candidates"]
    candidate = next(
        (item for item in candidates if port in item["ports"]), None
    )
    assert candidate is not None, candidates
    assert candidate["pid"] == external.pid
    assert candidate["cwd"] == str(workdir)

    claimed = client.post(
        f"/api/v1/discovery/candidates/{candidate['id']}/claim",
        json={"name": "Adopted Demo"},
    )
    assert claimed.status_code == 201, claimed.text
    service = claimed.json()
    assert service["management_mode"] == "ADOPTED"
    assert service["runtime"]["status"] == "RUNNING"
    assert service["runtime"]["pid"] == external.pid

    # Appears exactly once; the claimed process is no longer a candidate.
    after = client.get("/api/v1/discovery/candidates").json()["candidates"]
    assert all(port not in item["ports"] for item in after)

    rejected = client.post(f"/api/v1/services/{service['id']}/stop", json={})
    assert rejected.status_code == 422
    assert psutil.Process(external.pid).is_running()

    stopped = client.post(
        f"/api/v1/services/{service['id']}/stop", json={"confirm": True}
    )
    assert stopped.status_code == 200, stopped.text
    assert stopped.json()["status"] == "STOPPED"
    external.wait(timeout=5)
    assert external.returncode is not None

    detail = client.get(f"/api/v1/services/{service['id']}").json()
    assert detail["runtime"]["status"] == "STOPPED"
    assert detail["runtime"]["pid"] is None


def test_adopted_force_stop_after_sigterm_timeout(client, spawn_process, tmp_path):
    workdir = tmp_path / "stubborn-project"
    workdir.mkdir()
    port = _free_port()
    script = (
        "import signal, socket, time\n"
        "signal.signal(signal.SIGTERM, lambda *args: None)\n"
        "s = socket.socket()\n"
        "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        f"s.bind(('127.0.0.1', {port}))\n"
        "s.listen()\n"
        "time.sleep(60)\n"
    )
    external = spawn_process([sys.executable, "-u", "-c", script], cwd=workdir)
    _wait_port(port)
    client.patch("/api/v1/settings", json={"dev_directories": [str(workdir)]})

    candidates = client.get("/api/v1/discovery/candidates").json()["candidates"]
    candidate = next((item for item in candidates if port in item["ports"]), None)
    assert candidate is not None
    claimed = client.post(
        f"/api/v1/discovery/candidates/{candidate['id']}/claim",
        json={"name": "Stubborn Adopted"},
    )
    assert claimed.status_code == 201
    service_id = claimed.json()["id"]

    timed_out = client.post(
        f"/api/v1/services/{service_id}/stop", json={"confirm": True}
    )
    assert timed_out.status_code == 200
    assert timed_out.json()["still_running"] is True
    assert psutil.Process(external.pid).is_running()

    forced = client.post(
        f"/api/v1/services/{service_id}/stop",
        json={"confirm": True, "force": True},
    )
    assert forced.status_code == 200, forced.text
    assert forced.json()["status"] == "STOPPED"
    external.wait(timeout=5)
    assert external.returncode == -9


def test_dismiss_hides_candidate(client, spawn_process, tmp_path):
    workdir = tmp_path / "project"
    workdir.mkdir()
    port = _free_port()
    script = (
        "import socket, time\n"
        "s = socket.socket()\n"
        "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        f"s.bind(('127.0.0.1', {port}))\n"
        "s.listen()\n"
        "time.sleep(60)\n"
    )
    spawn_process([sys.executable, "-u", "-c", script], cwd=workdir)
    _wait_port(port)
    client.patch("/api/v1/settings", json={"dev_directories": [str(workdir)]})

    candidates = client.get("/api/v1/discovery/candidates").json()["candidates"]
    candidate = next((item for item in candidates if port in item["ports"]), None)
    assert candidate is not None

    response = client.post(f"/api/v1/discovery/candidates/{candidate['id']}/dismiss")
    assert response.status_code == 204

    after = client.get("/api/v1/discovery/candidates").json()["candidates"]
    assert all(item["id"] != candidate["id"] for item in after)


def test_concurrent_claim_registers_only_one_service(
    container, spawn_process, tmp_path
):
    import threading

    from app.core.errors import ConflictError
    from app.core.time import utcnow
    from app.schemas.discovery import ClaimRequest, DiscoveryCandidate

    workdir = tmp_path / "race"
    workdir.mkdir()
    process = spawn_process(
        [sys.executable, "-u", "-c", "import time; time.sleep(30)"], cwd=workdir
    )
    time.sleep(0.3)
    proc = psutil.Process(process.pid)
    candidate = DiscoveryCandidate(
        id="race-candidate",
        name="Race",
        pid=process.pid,
        process_create_time=proc.create_time(),
        process_name=proc.name(),
        command=" ".join(proc.cmdline()),
        cwd=str(workdir),
        project_path=str(workdir),
        ports=[],
        uid=os.getuid(),
        ppid=proc.ppid(),
        discovered_at=utcnow(),
    )
    results: list[object] = []

    def claim() -> None:
        try:
            results.append(
                container.registry.adopt(candidate, ClaimRequest(name="Race"))
            )
        except ConflictError as exc:
            results.append(exc)

    threads = [threading.Thread(target=claim) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)

    assert sum(isinstance(result, str) for result in results) == 1
    assert sum(isinstance(result, ConflictError) for result in results) == 1
    services = container.registry.list_items()
    assert len(services) == 1
    assert services[0].name == "Race"
