from __future__ import annotations

import asyncio
import time
from datetime import datetime

from app.core.logging import get_logger
from app.core.realtime import RealtimeHub
from app.services.discovery_engine import DiscoveryEngine
from app.services.event_log import EventDraft, EventLog
from app.services.port_scanner import PortScanner
from app.services.process_supervisor import ProcessSupervisor
from app.services.realtime_events import (
    candidate_added,
    candidate_removed,
    event_created,
    metrics_updated,
    port_snapshot_updated,
    status_changed,
    system_network_updated,
)
from app.services.resource_monitor import ResourceMonitor
from app.services.service_registry import ServiceRegistry
from app.services.service_views import metrics_view
from app.services.settings_service import AppSettingsService

logger = get_logger("devhub.scheduler")


class Scheduler:
    def __init__(
        self,
        settings_service: AppSettingsService,
        scanner: PortScanner,
        discovery: DiscoveryEngine,
        monitor: ResourceMonitor,
        supervisor: ProcessSupervisor,
        registry: ServiceRegistry,
        event_log: EventLog,
        hub: RealtimeHub,
    ):
        self.settings_service = settings_service
        self.scanner = scanner
        self.discovery = discovery
        self.monitor = monitor
        self.supervisor = supervisor
        self.registry = registry
        self.event_log = event_log
        self.hub = hub
        self._stop = asyncio.Event()
        self._tasks: list[asyncio.Task] = []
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
            await self._wait(
                min(0.5, max(0.05, interval - (time.monotonic() - last_run)))
            )

    async def _run_scan(self) -> None:
        snapshot = await asyncio.to_thread(self.scanner.scan)
        self.last_scan_at = snapshot.scanned_at
        if snapshot.errors:
            logger.info("scan completed with warnings: %s", "; ".join(snapshot.errors))

        sync = await asyncio.to_thread(self.discovery.sync)
        ports_response = await asyncio.to_thread(self.registry.ports_listing)

        service_ports: dict[str, list[dict]] = {}
        for binding in ports_response.bindings:
            if binding.service_id:
                service_ports.setdefault(binding.service_id, []).append(
                    binding.model_dump(mode="json")
                )

        await self.hub.broadcast(port_snapshot_updated(snapshot, service_ports))

        if sync.added:
            drafts = [
                EventDraft(
                    "discovery.candidate_added",
                    f"发现候选服务“{candidate.name}”"
                    f"（端口 {', '.join(str(port) for port in candidate.ports) or '未知'}）。",
                    metadata={
                        "candidate_id": candidate.id,
                        "pid": candidate.pid,
                        "ports": candidate.ports,
                    },
                )
                for candidate in sync.added
            ]
            await asyncio.to_thread(self.event_log.record_many, drafts)
            for candidate in sync.added:
                await self.hub.broadcast(
                    event_created(
                        "discovery.candidate_added",
                        f"发现候选服务“{candidate.name}”。",
                    )
                )
                await self.hub.broadcast(candidate_added(candidate))

        for candidate_id in sync.removed:
            await self.hub.broadcast(candidate_removed(candidate_id))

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
            await self._wait(
                min(0.5, max(0.05, interval - (time.monotonic() - last_run)))
            )

    async def _run_sample(self) -> None:
        changes = await asyncio.to_thread(self.supervisor.reconcile)
        targets = await asyncio.to_thread(self.supervisor.monitor_targets)
        snapshot = self.scanner.latest()
        bindings = snapshot.bindings if snapshot is not None else []
        result = await asyncio.to_thread(self.monitor.sample, targets, bindings)

        for service_id, metrics in result.services.items():
            view = metrics_view(metrics)
            if view is None:
                continue
            await self.hub.broadcast(metrics_updated(service_id, view))

        await self.hub.broadcast(system_network_updated(result.system))

        for change in changes:
            await self.hub.broadcast(
                status_changed(
                    change.service_id,
                    change.status,
                    change.message,
                    change.service_name,
                )
            )
