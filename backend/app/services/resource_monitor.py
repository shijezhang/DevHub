from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

import psutil

from app.core.logging import get_logger
from app.core.time import utcnow
from app.domain import ACTIVE_SERVICE_STATUSES, parse_service_status
from app.services.port_scanner import PortBinding
from app.services.process_tree import collect_tree, get_process, identity_matches

logger = get_logger("devhub.monitor")

CPU_CACHE_TTL = 300.0


@dataclass
class ServiceTarget:
    service_id: str
    pid: int | None
    process_create_time: float | None
    status: str


@dataclass
class ServiceMetrics:
    service_id: str
    cpu_percent: float = 0.0
    memory_rss_bytes: int = 0
    process_count: int = 0
    connection_count: int = 0
    connections_limited: bool = False
    sampled_at: datetime | None = None
    process_cpu: dict[int, float] = field(default_factory=dict)


@dataclass
class SystemMetrics:
    upload_bps: float = 0.0
    download_bps: float = 0.0
    sampled_at: datetime | None = None


@dataclass
class SampleResult:
    services: dict[str, ServiceMetrics]
    system: SystemMetrics


class ResourceMonitor:
    def __init__(self):
        self._lock = threading.Lock()
        self._service_metrics: dict[str, ServiceMetrics] = {}
        self._system_metrics = SystemMetrics()
        self._cpu_cache: dict[tuple[int, float], tuple[float, float, float]] = {}
        self._net_cache: tuple[float, float, float] | None = None
        self._cpu_count = max(1, psutil.cpu_count(logical=True) or 1)

    # ------------------------------------------------------------------ reads
    def get_service_metrics(self, service_id: str) -> ServiceMetrics | None:
        with self._lock:
            return self._service_metrics.get(service_id)

    def all_service_metrics(self) -> dict[str, ServiceMetrics]:
        with self._lock:
            return dict(self._service_metrics)

    def get_system_metrics(self) -> SystemMetrics:
        with self._lock:
            return SystemMetrics(**vars(self._system_metrics))

    # ------------------------------------------------------------------ write
    def sample(self, targets: list[ServiceTarget], bindings: list[PortBinding]) -> SampleResult:
        ports_by_pid: dict[int, set[int]] = {}
        for binding in bindings:
            if binding.pid is not None:
                ports_by_pid.setdefault(binding.pid, set()).add(binding.port)

        sampled_at = utcnow()
        results: dict[str, ServiceMetrics] = {}

        for target in targets:
            if target.pid is None:
                continue
            if parse_service_status(target.status) not in ACTIVE_SERVICE_STATUSES:
                continue
            main = get_process(target.pid)
            if main is None:
                continue
            if target.process_create_time is not None and not identity_matches(
                main, target.process_create_time
            ):
                continue
            records = collect_tree(main)
            if not records:
                continue

            process_cpu: dict[int, float] = {}
            cpu_total = 0.0
            memory_total = 0
            processes: list[psutil.Process] = []
            for record in records:
                memory_total += record.rss
                proc = get_process(record.pid)
                if proc is not None:
                    processes.append(proc)
                    percent = self._process_cpu_percent(
                        proc, record.create_time, record.pid
                    )
                    if percent > 0:
                        process_cpu[record.pid] = percent
                    cpu_total += percent

            connection_count, connections_limited = self._count_connections(
                {record.pid for record in records}, processes
            )

            results[target.service_id] = ServiceMetrics(
                service_id=target.service_id,
                cpu_percent=round(min(100.0, max(0.0, cpu_total)), 1),
                memory_rss_bytes=memory_total,
                process_count=len(records),
                connection_count=connection_count,
                connections_limited=connections_limited,
                sampled_at=sampled_at,
                process_cpu=process_cpu,
            )

        self._prune_cpu_cache()

        with self._lock:
            self._service_metrics = results
            self._system_metrics = self._sample_system_network(sampled_at)

        return SampleResult(
            services=dict(results), system=SystemMetrics(**vars(self._system_metrics))
        )

    # ------------------------------------------------------------------ helpers
    def _process_cpu_percent(
        self, proc: psutil.Process, create_time: float | None, pid: int
    ) -> float:
        try:
            times = proc.cpu_times()
            total = float(times.user + times.system)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            return 0.0
        now = time.monotonic()
        key = (pid, round(create_time or 0.0, 2))
        with self._lock:
            previous = self._cpu_cache.get(key)
            self._cpu_cache[key] = (total, now, now)
        if previous is None:
            return 0.0
        previous_total, previous_time, _last_seen = previous
        elapsed = now - previous_time
        if elapsed <= 0:
            return 0.0
        delta = max(0.0, total - previous_total)
        percent = delta / elapsed / self._cpu_count * 100.0
        return min(100.0, percent)

    def _count_connections(
        self, pids: set[int], processes: list[psutil.Process]
    ) -> tuple[int, bool]:
        try:
            connections = psutil.net_connections(kind="tcp")
        except (psutil.AccessDenied, PermissionError):
            connections = None
        if connections is not None:
            count = 0
            for conn in connections:
                if conn.pid in pids and conn.status != psutil.CONN_LISTEN:
                    count += 1
            return count, False

        # macOS often denies the global listing; per-process visibility still
        # works for processes owned by the current user.
        total = 0
        limited = False
        for proc in processes:
            try:
                for conn in proc.net_connections(kind="tcp"):
                    if conn.status != psutil.CONN_LISTEN:
                        total += 1
            except (psutil.NoSuchProcess, psutil.ZombieProcess, psutil.AccessDenied):
                limited = True
        return total, limited

    def _sample_system_network(self, sampled_at: datetime) -> SystemMetrics:
        try:
            counters = psutil.net_io_counters()
        except Exception:  # pragma: no cover - defensive
            return SystemMetrics(sampled_at=sampled_at)
        now = time.monotonic()
        if self._net_cache is None:
            self._net_cache = (float(counters.bytes_sent), float(counters.bytes_recv), now)
            return SystemMetrics(sampled_at=sampled_at)
        previous_sent, previous_recv, previous_time = self._net_cache
        elapsed = max(0.001, now - previous_time)
        upload = max(0.0, float(counters.bytes_sent) - previous_sent) / elapsed
        download = max(0.0, float(counters.bytes_recv) - previous_recv) / elapsed
        self._net_cache = (float(counters.bytes_sent), float(counters.bytes_recv), now)
        return SystemMetrics(
            upload_bps=upload, download_bps=download, sampled_at=sampled_at
        )

    def _prune_cpu_cache(self) -> None:
        now = time.monotonic()
        with self._lock:
            stale = [
                key
                for key, (_total, _time, last_seen) in self._cpu_cache.items()
                if now - last_seen > CPU_CACHE_TTL
            ]
            for key in stale:
                self._cpu_cache.pop(key, None)
