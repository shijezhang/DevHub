"""Standalone stdout/stderr pump with size-based log rotation.

Invoked as: python -m app.log_pump <log_path> <max_bytes> <backup_count>

It reads from stdin until EOF (the managed process exited) and writes to the
service log file, rotating it when it grows beyond max_bytes. It deliberately
has no dependency on the backend app state so it can outlive a DevHub restart.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


class RotatingSink:
    def __init__(self, path: Path, max_bytes: int, backup_count: int):
        self.path = path
        self.max_bytes = max(1, max_bytes)
        self.backup_count = max(1, backup_count)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("ab", buffering=0)
        self._size = self.path.stat().st_size

    def write(self, data: bytes) -> None:
        if not data:
            return
        self._handle.write(data)
        self._size += len(data)
        if self._size >= self.max_bytes:
            self.rotate()

    def rotate(self) -> None:
        try:
            self._handle.close()
        except OSError:
            pass
        for index in range(self.backup_count, 1, -1):
            source = Path(f"{self.path}.{index - 1}")
            target = Path(f"{self.path}.{index}")
            if source.exists():
                os.replace(source, target)
        if self.path.exists():
            os.replace(self.path, Path(f"{self.path}.1"))
        self._handle = self.path.open("ab", buffering=0)
        self._size = 0

    def close(self) -> None:
        try:
            self._handle.flush()
            self._handle.close()
        except OSError:
            pass


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 3:
        print(
            "usage: python -m app.log_pump <log_path> <max_bytes> <backup_count>",
            file=sys.stderr,
        )
        return 2
    path = Path(args[0])
    max_bytes = int(args[1])
    backup_count = int(args[2])
    sink = RotatingSink(path, max_bytes, backup_count)
    try:
        while True:
            # read1 returns as soon as some data is available instead of
            # waiting for the full buffer, so logs stream in near real time.
            chunk = sys.stdin.buffer.read1(4096)
            if not chunk:
                break
            sink.write(chunk)
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    finally:
        sink.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
