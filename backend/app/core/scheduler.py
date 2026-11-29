from __future__ import annotations

import asyncio
import time
from datetime import datetime

from app.core.database import Database
from app.core.logging import get_logger
from app.core.realtime import RealtimeHub
from app.core.time import iso_z, utcnow
from app.repositories.event_repository import EventRepository
from app.repositories.service_repository import ServiceRepository
from app.schemas.monitoring import ServiceMetricsView
from app.services.discovery_engine import DiscoveryEngine
from app.services.port_scanner import PortScanner
from app.services.process_supervisor import ProcessSupervisor
from app.services.resource_monitor import ResourceMonitor, ServiceTarget
from app.services.service_registry import ServiceRegistry
from app.services.settings_service import AppSettingsService

logger = get_logger("devhub.scheduler")


class Scheduler:
    def __init__(
        self,
        db: Database,
        settings_service: AppSettingsService,
        scanner: PortScanner,
        discovery: DiscoveryEngine,
        monitor: ResourceMonitor,
        supervisor: ProcessSupervisor,
        registry: ServiceRegistry,
        hub: RealtimeHub,
    ):
        self.db = db
        self.settings_service = settings_service
        self.scanner = scanner
        self.discovery = discovery
        self.monitor = monitor
        self.supervisor = supervisor
        self.registry = registry
        self.hub = hub
        self._stop = asyncio.Event()
        self._tasks: list[asyncio.Task] = []
        self._candidate_ids: set[str] = set()
        self.last_scan_at: datetime | None = None

    async def start(self) -> None:
        self._stop.clear()
        self._tasks = [
            asyncio.create_task(self._scan_loop(), name="devhub-scan"),
            asyncio.create_task(self._sample_loop(), name="devhub-sample"),
        ]

    async def stop(self) -> None:
        self._stop.set()
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []

    async def _wait(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stop.wait(), timeout=max(0.05, seconds))
        except asyncio.TimeoutError:
            pass

    async def _scan_loop(self) -> None:
        last_run = 0.0
        while not self._stop.is_set():
            interval = self.settings_service.get().scan_interval_seconds
            now = time.monotonic()
            if now - last_run >= interval:
                last_run = now
                try:
                    await self._run_scan()
                except Exception:
                    logger.exception("port scan cycle failed")
            await self._wait(min(0.5, max(0.05, interval - (time.monotonic() - last_run))))

    async def _run_scan(self) -> None:
        snapshot = await asyncio.to_thread(self.scanner.scan)
        self.last_scan_at = snapshot.scanned_at
        if snapshot.errors:
            logger.info("scan completed with warnings: %s", "; ".join(snapshot.errors))

        discovery = await asyncio.to_thread(self.discovery.build)
        ports_response = await asyncio.to_thread(self.registry.ports_listing)
        candidate_ids = {candidate.id for candidate in discovery.candidates}
        added = candidate_ids - self._candidate_ids
        removed = self._candidate_ids - candidate_ids
        self._candidate_ids = candidate_ids

        service_ports: dict[str, list[dict]] = {}
        for binding in ports_response.bindings:
            if binding.service_id:
                service_ports.setdefault(binding.service_id, []).append(
                    binding.model_dump(mode="json")
                )

        await self.hub.broadcast(
            {
                "type": "port.snapshot_updated",
                "timestamp": iso_z(utcnow()),
                "data": {
                    "scanned_at": iso_z(snapshot.scanned_at),
                    "binding_count": len(snapshot.bindings),
                    "errors": snapshot.errors,
                    "services": service_ports,
                },
            }
        )
        added_candidates = [
            candidate for candidate in discovery.candidates if candidate.id in added
        ]
        if added_candidates:
            await asyncio.to_thread(self._record_candidate_events, added_candidates)
            for candidate in added_candidates:
                await self.hub.broadcast(
                    {
                        "type": "service.event_created",
                        "timestamp": iso_z(utcnow()),
                        "data": {
                            "event_type": "discovery.candidate_added",
                            "message": f"发现候选服务“{candidate.name}”。",
                            "service_id": None,
                        },
                    }
                )
        for candidate in added_candidates:
            await self.hub.broadcast(
                {
                    "type": "discovery.candidate_added",
                    "timestamp": iso_z(utcnow()),
                    "data": {
                        "candidate_id": candidate.id,
                        "name": candidate.name,
                        "ports": candidate.ports,
                    },
                }
            )
        for candidate_id in removed:
            await self.hub.broadcast(
                {
                    "type": "discovery.candidate_removed",
                    "timestamp": iso_z(utcnow()),
                    "data": {"candidate_id": candidate_id},
                }
            )

    async def _sample_loop(self) -> None:
        last_run = 0.0
        while not self._stop.is_set():
            interval = self.settings_service.get().sample_interval_seconds
            now = time.monotonic()
            if now - last_run >= interval:
                last_run = now
                try:
                    await self._run_sample()
                except Exception:
                    logger.exception("resource sampling cycle failed")
            await self._wait(min(0.5, max(0.05, interval - (time.monotonic() - last_run))))

    async def _run_sample(self) -> None:
        changes = await asyncio.to_thread(self.supervisor.reconcile)
        targets = await asyncio.to_thread(self._load_targets)
        snapshot = self.scanner.latest()
        bindings = snapshot.bindings if snapshot is not None else []
        result = await asyncio.to_thread(self.monitor.sample, targets, bindings)

        for service_id, metrics in result.services.items():
            view = ServiceMetricsView(
                cpu_percent=metrics.cpu_percent,
                memory_rss_bytes=metrics.memory_rss_bytes,
                process_count=metrics.process_count,
                connection_count=metrics.connection_count,
                connections_limited=metrics.connections_limited,
                sampled_at=metrics.sampled_at,
            )
            await self.hub.broadcast(
                {
                    "type": "metrics.update",
                    "timestamp": iso_z(utcnow()),
                    "data": {"service_id": service_id, **view.model_dump(mode="json")},
                }
            )

        await self.hub.broadcast(
            {
                "type": "system.network_updated",
                "timestamp": iso_z(utcnow()),
                "data": {
                    "upload_bps": result.system.upload_bps,
                    "download_bps": result.system.download_bps,
                    "sampled_at": iso_z(result.system.sampled_at),
                },
            }
        )

        for change in changes:
            await self.hub.broadcast(
                {
                    "type": "service.status_changed",
                    "timestamp": iso_z(utcnow()),
                    "data": {
                        "service_id": change.service_id,
                        "service_name": change.service_name,
                        "status": change.status,
                        "message": change.message,
                    },
                }
            )

    def _record_candidate_events(self, candidates: list) -> None:
        with self.db.session() as session:
            events = EventRepository(session)
            for candidate in candidates:
                ports = ", ".join(str(port) for port in candidate.ports) or "未知"
                events.add(
                    "discovery.candidate_added",
                    f"发现候选服务“{candidate.name}”（端口 {ports}）。",
                    metadata={
                        "candidate_id": candidate.id,
                        "pid": candidate.pid,
                        "ports": candidate.ports,
                    },
                )

    def _load_targets(self) -> list[ServiceTarget]:
        with self.db.session() as session:
            services = ServiceRepository(session).list_services()
            targets: list[ServiceTarget] = []
            for service in services:
                runtime = service.runtime
                if runtime is None:
                    continue
                targets.append(
                    ServiceTarget(
                        service_id=service.id,
                        pid=runtime.pid,
                        process_create_time=runtime.process_create_time,
                        status=runtime.status,
                    )
                )
            return targets
