from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from app.core.config import Settings


class LogManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        settings.service_logs_dir.mkdir(parents=True, exist_ok=True)

    def log_path(self, service_id: str) -> Path:
        safe_id = "".join(ch for ch in service_id if ch.isalnum() or ch in "-_")
        return self.settings.service_logs_dir / f"{safe_id}.log"

    def start_log_pump(
        self, service_id: str, max_bytes: int, backup_count: int
    ) -> subprocess.Popen[bytes]:
        """Start a detached pump process that receives the service's stdout/stderr.

        The pump is independent from the backend process, so managed services keep
        logging even if DevHub exits, and log rotation is performed continuously.
        """
        path = self.log_path(service_id)
        command = [
            sys.executable,
            "-m",
            "app.log_pump",
            str(path),
            str(max_bytes),
            str(backup_count),
        ]
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        return subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=env,
        )

    def tail(self, service_id: str, lines: int = 200) -> list[str]:
        path = self.log_path(service_id)
        if not path.exists() or not path.is_file():
            return []
        try:
            return _tail_file(path, lines)
        except OSError:
            return []


def _tail_file(path: Path, lines: int) -> list[str]:
    block_size = 8192
    chunks: list[bytes] = []
    newline_count = 0
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        position = handle.tell()
        while position > 0 and newline_count <= lines:
            read_size = min(block_size, position)
            position -= read_size
            handle.seek(position)
            chunk = handle.read(read_size)
            chunks.insert(0, chunk)
            newline_count += chunk.count(b"\n")
    data = b"".join(chunks)
    text = data.decode("utf-8", errors="replace")
    all_lines = text.splitlines()
    return all_lines[-lines:] if lines > 0 else []
