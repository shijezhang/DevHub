from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

import psutil

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.time import utcnow

logger = get_logger("devhub.scanner")

LSOF_ESCAPE_RE = re.compile(r"\\x([0-9a-fA-F]{2})")
METADATA_TTL_SECONDS = 3.0


@dataclass
class ProcessMetadata:
    pid: int
    name: str = ""
    cmdline: list[str] = field(default_factory=list)
    create_time: float | None = None
    ppid: int | None = None
    exe: str | None = None
    cwd: str | None = None
    uid: int | None = None
    status: str | None = None
    raw_command: str | None = None

    @property
    def command(self) -> str:
        if self.raw_command is not None:
            return self.raw_command
        return " ".join(self.cmdline)


@dataclass
class PortBinding:
    protocol: str
    local_address: str
    port: int
    pid: int | None = None
    process_name: str | None = None
    process_create_time: float | None = None
    command: str | None = None
    ppid: int | None = None
    cwd: str | None = None
    uid: int | None = None
    is_devhub: bool = False

    @property
    def key(self) -> tuple[str, int, int | None]:
        return (self.local_address, self.port, self.pid)


@dataclass
class ScanSnapshot:
    scanned_at: datetime
    bindings: list[PortBinding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class RawLsofBinding:
    pid: int | None
    process_name: str | None
    local_address: str
    port: int


def _unescape_lsof_name(value: str) -> str:
    return LSOF_ESCAPE_RE.sub(lambda match: chr(int(match.group(1), 16)), value)


def parse_lsof_output(text: str) -> list[RawLsofBinding]:
    """Parse `lsof -Fpcn` output for TCP LISTEN sockets."""
    bindings: list[RawLsofBinding] = []
    current_pid: int | None = None
    current_name: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip("\r")
        if not line:
            continue
        tag, value = line[0], line[1:]
        if tag == "p":
            try:
                current_pid = int(value)
            except ValueError:
                current_pid = None
            current_name = None
            continue
        if tag == "c":
            current_name = _unescape_lsof_name(value)
            continue
        if tag != "n":
            continue
        address, port = _split_lsof_endpoint(value)
        if port is None:
            continue
        bindings.append(
            RawLsofBinding(
                pid=current_pid,
                process_name=current_name,
                local_address=address,
                port=port,
            )
        )
    return bindings


def _split_lsof_endpoint(value: str) -> tuple[str, int | None]:
    value = value.strip()
    if "->" in value:
        value = value.split("->", 1)[0]
    address, separator, port_text = value.rpartition(":")
    if not separator:
        return value, None
    if address.startswith("[") and address.endswith("]"):
        address = address[1:-1]
    try:
        port = int(port_text)
    except ValueError:
        return address, None
    if not 0 < port <= 65535:
        return address, None
    return address or "*", port


def _address_from_psutil(conn, family) -> str:
    try:
        address = conn.laddr.ip
    except AttributeError:
        try:
            address = conn.laddr[0]
        except Exception:
            address = ""
    if not address:
        address = "::" if family == psutil.AF_INET6 else "0.0.0.0"
    return address


class PortScanner:
    def __init__(self, settings: Settings, lsof_enabled: bool = True):
        self.settings = settings
        self.lsof_enabled = lsof_enabled
        self._lock = threading.Lock()
        self._scan_lock = threading.Lock()
        self._snapshot: ScanSnapshot | None = None
        self._metadata_cache: dict[int, tuple[float, ProcessMetadata | None]] = {}

    def latest(self) -> ScanSnapshot | None:
        with self._lock:
            return self._snapshot

    def snapshot_or_scan(self) -> ScanSnapshot:
        snapshot = self.latest()
        if snapshot is not None:
            return snapshot
        return self.scan()

    def scan(self) -> ScanSnapshot:
        # Serialize full scans: scheduler and API requests may race, and
        # running psutil+lsof concurrently only adds system load.
        with self._scan_lock:
            return self._scan()

    def _scan(self) -> ScanSnapshot:
        errors: list[str] = []
        bindings: list[PortBinding] = []
        psutil_failed = False

        try:
            connections = psutil.net_connections(kind="tcp")
        except (psutil.AccessDenied, PermissionError) as exc:
            psutil_failed = True
            connections = None
            errors.append(
                "macOS 限制了全局 socket 信息访问，已回退到 lsof；部分进程信息可能不完整。"
            )
            logger.debug("psutil.net_connections denied: %s", exc)
        except Exception as exc:  # pragma: no cover - defensive
            psutil_failed = True
            connections = None
            errors.append(f"读取系统连接信息失败：{exc}")
            logger.warning("net_connections failed: %s", exc)

        if connections is not None:
            bindings = self._bindings_from_psutil(connections)

        need_lsof = self.lsof_enabled and (
            psutil_failed or connections is None or any(item.pid is None for item in bindings)
        )
        if need_lsof:
            lsof_bindings, lsof_errors = self._bindings_from_lsof()
            errors.extend(lsof_errors)
            bindings = self._merge_bindings(bindings, lsof_bindings)

        for binding in bindings:
            binding.is_devhub = binding.pid is not None and binding.pid == os.getpid()

        snapshot = ScanSnapshot(scanned_at=utcnow(), bindings=bindings, errors=errors)
        with self._lock:
            self._snapshot = snapshot
        return snapshot

    def _bindings_from_psutil(self, connections: Iterable) -> list[PortBinding]:
        result: dict[tuple[str, int, int | None], PortBinding] = {}
        for conn in connections:
            if conn.status != psutil.CONN_LISTEN:
                continue
            try:
                port = int(conn.laddr.port)
            except Exception:
                continue
            if not 0 < port <= 65535:
                continue
            address = _address_from_psutil(conn, conn.family)
            pid = conn.pid
            metadata = self.get_process_metadata(pid) if pid else None
            binding = PortBinding(
                protocol="tcp",
                local_address=address,
                port=port,
                pid=pid,
                process_name=metadata.name if metadata else None,
                process_create_time=metadata.create_time if metadata else None,
                command=metadata.command if metadata else None,
                ppid=metadata.ppid if metadata else None,
                cwd=metadata.cwd if metadata else None,
                uid=metadata.uid if metadata else None,
            )
            result.setdefault(binding.key, binding)
        return list(result.values())

    def _bindings_from_lsof(self) -> tuple[list[PortBinding], list[str]]:
        errors: list[str] = []
        command = ["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-Fpcn"]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except FileNotFoundError:
            return [], ["未找到 lsof 命令，无法完整扫描监听端口。"]
        except subprocess.TimeoutExpired:
            return [], ["lsof 扫描超时，端口列表可能不完整。"]
        except Exception as exc:  # pragma: no cover - defensive
            return [], [f"lsof 扫描失败：{exc}"]

        if completed.returncode not in (0, 1):
            message = (completed.stderr or "").strip()
            if message:
                errors.append(f"lsof 返回错误：{message}")
        raw = parse_lsof_output(completed.stdout or "")

        metadata_cache = self._metadata_cache
        now = time.monotonic()
        result: list[PortBinding] = []
        for item in raw:
            metadata = None
            if item.pid is not None:
                cached = metadata_cache.get(item.pid)
                if cached is None or now - cached[0] > METADATA_TTL_SECONDS:
                    metadata = self.get_process_metadata(item.pid)
                else:
                    metadata = cached[1]
            result.append(
                PortBinding(
                    protocol="tcp",
                    local_address=item.local_address,
                    port=item.port,
                    pid=item.pid,
                    process_name=(metadata.name if metadata else None) or item.process_name,
                    process_create_time=metadata.create_time if metadata else None,
                    command=metadata.command if metadata else None,
                    ppid=metadata.ppid if metadata else None,
                    cwd=metadata.cwd if metadata else None,
                    uid=metadata.uid if metadata else None,
                )
            )
        return result, errors

    @staticmethod
    def _merge_bindings(
        primary: list[PortBinding], fallback: list[PortBinding]
    ) -> list[PortBinding]:
        merged: dict[tuple[str, int, int | None], PortBinding] = {
            item.key: item for item in primary
        }
        for item in fallback:
            if item.key in merged:
                continue
            # If the same address/port was seen without a PID, prefer the richer row.
            if item.pid is not None:
                without_pid = (item.local_address, item.port, None)
                existing = merged.get(without_pid)
                if existing is not None and existing.process_name is None:
                    merged.pop(without_pid, None)
            merged.setdefault(item.key, item)
        return list(merged.values())

    def get_process_metadata(self, pid: int | None, use_cache: bool = True) -> ProcessMetadata | None:
        if pid is None:
            return None
        now = time.monotonic()
        with self._lock:
            cached = self._metadata_cache.get(pid)
            if use_cache and cached is not None and now - cached[0] <= METADATA_TTL_SECONDS:
                return cached[1]

        metadata: ProcessMetadata | None
        try:
            proc = psutil.Process(pid)
            name = ""
            cmdline: list[str] = []
            cwd: str | None = None
            exe: str | None = None
            uid: int | None = None
            status: str | None = None
            try:
                name = proc.name()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            try:
                cmdline = proc.cmdline()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            try:
                cwd = proc.cwd()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            try:
                exe = proc.exe()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            try:
                uid = int(proc.uids().real)
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                pass
            try:
                status = proc.status()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            metadata = ProcessMetadata(
                pid=pid,
                name=name,
                cmdline=cmdline,
                create_time=proc.create_time(),
                ppid=proc.ppid(),
                exe=exe,
                cwd=cwd,
                uid=uid,
                status=status,
            )
        except (psutil.NoSuchProcess, psutil.ZombieProcess, psutil.AccessDenied):
            metadata = None
        except Exception:  # pragma: no cover - defensive
            logger.debug("failed to read metadata for pid %s", pid, exc_info=True)
            metadata = None

        with self._lock:
            self._metadata_cache[pid] = (time.monotonic(), metadata)
        return metadata

    def get_ancestors(self, pid: int, limit: int = 10) -> list[ProcessMetadata]:
        ancestors: list[ProcessMetadata] = []
        seen: set[int] = set()
        current = pid
        for _ in range(limit):
            metadata = self.get_process_metadata(current)
            if metadata is None or metadata.ppid is None or metadata.ppid <= 1:
                break
            if metadata.ppid in seen:
                break
            seen.add(metadata.ppid)
            parent = self.get_process_metadata(metadata.ppid)
            if parent is None:
                break
            ancestors.append(parent)
            current = parent.pid
        return ancestors
