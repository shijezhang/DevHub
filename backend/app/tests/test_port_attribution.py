from __future__ import annotations

import sys
from types import SimpleNamespace

import psutil

from app.services.port_attribution import attribute_ports, ports_by_pid
from app.services.port_scanner import PortBinding


def _binding(pid: int, port: int, create_time: float | None) -> PortBinding:
    return PortBinding(
        protocol="tcp",
        local_address="127.0.0.1",
        port=port,
        pid=pid,
        process_create_time=create_time,
    )


def test_attribute_ports_rejects_reused_pid_identity(spawn_process):
    process = spawn_process(
        [sys.executable, "-c", "import time; time.sleep(10)"]
    )
    create_time = psutil.Process(process.pid).create_time()
    service = SimpleNamespace(
        id="svc-1",
        name="Svc",
        runtime=SimpleNamespace(
            pid=process.pid, process_create_time=create_time
        ),
    )
    current = _binding(process.pid, 8100, create_time)
    reused = _binding(process.pid, 8101, create_time - 30.0)

    attribution = attribute_ports([service], [current, reused])

    assert attribution.ports_for("svc-1") == (current,)
    assert attribution.owner_for(current) == ("svc-1", "Svc")
    assert attribution.owner_for(reused) is None
    assert attribution.service_pids["svc-1"] == frozenset({process.pid})
    assert ports_by_pid([current, reused]) == {process.pid: {8100, 8101}}
