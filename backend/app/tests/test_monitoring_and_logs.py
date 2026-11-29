from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import psutil

from app.services.log_manager import LogManager
from app.services.resource_monitor import ResourceMonitor, ServiceTarget


def test_process_tree_aggregation(spawn_process):
    child_script = (
        "import subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)'])\n"
        "time.sleep(10)\n"
    )
    process = spawn_process([sys.executable, "-u", "-c", child_script])
    time.sleep(0.6)
    create_time = psutil.Process(process.pid).create_time()

    monitor = ResourceMonitor()
    result = monitor.sample(
        [ServiceTarget("service-1", process.pid, create_time, "RUNNING")], []
    )
    metrics = result.services["service-1"]
    assert metrics.process_count >= 2
    assert metrics.memory_rss_bytes > 0
    assert 0 <= metrics.cpu_percent <= 100
    assert metrics.connection_count >= 0
    assert metrics.sampled_at is not None
    assert result.system.sampled_at is not None

    # A second sample exercises the CPU delta path.
    time.sleep(0.3)
    monitor.sample([ServiceTarget("service-1", process.pid, create_time, "RUNNING")], [])


def test_access_denied_child_does_not_break_sampling(monkeypatch, spawn_process):
    child_script = (
        "import subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)'])\n"
        "time.sleep(10)\n"
    )
    process = spawn_process([sys.executable, "-u", "-c", child_script])
    time.sleep(0.6)
    main = psutil.Process(process.pid)
    child_pids = {child.pid for child in main.children(recursive=True)}
    assert child_pids
    create_time = main.create_time()

    original = psutil.Process.memory_info

    def flaky_memory_info(self):
        if self.pid in child_pids:
            raise psutil.AccessDenied(pid=self.pid)
        return original(self)

    monkeypatch.setattr(psutil.Process, "memory_info", flaky_memory_info)

    monitor = ResourceMonitor()
    result = monitor.sample(
        [ServiceTarget("service-1", process.pid, create_time, "RUNNING")], []
    )
    metrics = result.services["service-1"]
    assert metrics.process_count >= 2
    assert metrics.memory_rss_bytes >= 0


def test_log_manager_tail(tmp_path):
    from app.core.config import Settings

    settings = Settings(
        data_dir=tmp_path / "data", enable_scheduler=False, allow_test_hosts=True
    )
    settings.ensure_dirs()
    manager = LogManager(settings)
    path = manager.log_path("service-x")
    path.write_text("\n".join(f"line-{index}" for index in range(50)) + "\n")
    tail = manager.tail("service-x", 10)
    assert len(tail) == 10
    assert tail[-1] == "line-49"
    assert tail[0] == "line-40"


def test_log_pump_rotates(tmp_path: Path):
    log_path = tmp_path / "rotating.log"
    pump = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "app.log_pump",
            str(log_path),
            "100",
            "3",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    assert pump.stdin is not None
    for index in range(12):
        pump.stdin.write((f"chunk-{index}-" + "x" * 90 + "\n").encode())
        pump.stdin.flush()
        time.sleep(0.03)
    pump.stdin.close()
    pump.wait(timeout=5)
    stderr = pump.stderr.read().decode() if pump.stderr else ""
    assert pump.returncode == 0, stderr

    files = sorted(tmp_path.glob("rotating.log*"))
    assert any(name.name.endswith(".1") for name in files), files
    content = "".join(name.read_text() for name in files)
    assert "chunk-11" in content
    assert "chunk-0" in content or "chunk-1" in content
