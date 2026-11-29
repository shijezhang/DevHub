from __future__ import annotations

import os
import socket

from app.core.config import Settings
from app.services.port_scanner import PortScanner


def test_scan_finds_own_listening_socket(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", enable_scheduler=False, allow_test_hosts=True
    )
    settings.ensure_dirs()
    scanner = PortScanner(settings)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    port = sock.getsockname()[1]
    try:
        snapshot = scanner.scan()
        match = next(
            (
                binding
                for binding in snapshot.bindings
                if binding.port == port and binding.pid == os.getpid()
            ),
            None,
        )
        assert match is not None
        assert match.local_address in ("127.0.0.1", "localhost")
        assert match.process_create_time is not None
    finally:
        sock.close()

    snapshot = scanner.scan()
    assert not any(
        binding.port == port and binding.pid == os.getpid()
        for binding in snapshot.bindings
    )
