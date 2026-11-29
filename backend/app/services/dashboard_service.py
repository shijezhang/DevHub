"""Dashboard aggregation over the registry, monitor, and scan snapshot."""

from __future__ import annotations

from app.core.database import Database
from app.domain import ServiceStatus, parse_service_status
from app.repositories.event_repository import EventRepository
from app.schemas.dashboard import (
    DashboardSummary,
    EventsResponse,
    EventView,
    TopResourceEntry,
    TopResources,
)
from app.services.port_scanner import PortScanner
from app.services.resource_monitor import ResourceMonitor
from app.services.service_registry import ServiceRegistry


class DashboardService:
    def __init__(
        self,
        db: Database,
        registry: ServiceRegistry,
        monitor: ResourceMonitor,
        scanner: PortScanner,
    ):
        self.db = db
        self.registry = registry
        self.monitor = monitor
        self.scanner = scanner

    def summary(self) -> DashboardSummary:
        self.scanner.snapshot_or_scan()
        items = self.registry.list_items()
        running = [
            item
            for item in items
            if parse_service_status(item.runtime.status) == ServiceStatus.RUNNING
        ]
        active_ports: set[tuple[str, str, int]] = set()
        for item in running:
            for port in item.ports:
                active_ports.add((port.protocol, port.local_address, port.port))

        total_cpu = sum(
            item.metrics.cpu_percent for item in running if item.metrics is not None
        )
        total_memory = sum(
            item.metrics.memory_rss_bytes for item in running if item.metrics is not None
        )
        system = self.monitor.get_system_metrics()
        snapshot = self.scanner.latest()
        sampled = [system.sampled_at] if system.sampled_at else []
        sampled += [
            item.metrics.sampled_at
            for item in items
            if item.metrics is not None and item.metrics.sampled_at is not None
        ]
        return DashboardSummary(
            running_services=len(running),
            registered_services=len(items),
            active_ports=len(active_ports),
            total_cpu_percent=round(total_cpu, 1),
            total_memory_rss_bytes=total_memory,
            upload_bps=system.upload_bps,
            download_bps=system.download_bps,
            last_scan_at=snapshot.scanned_at if snapshot else None,
            sampled_at=max(sampled) if sampled else None,
        )

    def top_resources(self) -> TopResources:
        items = [
            item for item in self.registry.list_items() if item.metrics is not None
        ]
        entries = [
            TopResourceEntry(
                service_id=item.id,
                name=item.name,
                status=item.runtime.status,
                management_mode=item.management_mode.value,
                cpu_percent=item.metrics.cpu_percent if item.metrics else 0.0,
                memory_rss_bytes=item.metrics.memory_rss_bytes if item.metrics else 0,
            )
            for item in items
        ]
        by_cpu = sorted(entries, key=lambda entry: entry.cpu_percent, reverse=True)[:5]
        by_memory = sorted(
            entries, key=lambda entry: entry.memory_rss_bytes, reverse=True
        )[:5]
        return TopResources(cpu=by_cpu, memory=by_memory)

    def recent_events(self, limit: int = 20) -> EventsResponse:
        with self.db.session() as session:
            rows = EventRepository(session).recent(limit=limit)
        return EventsResponse(
            events=[
                EventView(
                    id=event.id,
                    service_id=event.service_id,
                    service_name=service_name,
                    event_type=event.event_type,
                    message=event.message,
                    created_at=event.created_at,
                )
                for event, service_name in rows
            ]
        )
