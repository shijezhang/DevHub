from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_container
from app.container import Container
from app.repositories.event_repository import EventRepository
from app.schemas.common import ServiceStatus
from app.schemas.dashboard import (
    DashboardSummary,
    EventsResponse,
    EventView,
    TopResourceEntry,
    TopResources,
)

router = APIRouter(tags=["dashboard"])


def _ensure_snapshot(container: Container) -> None:
    if container.scanner.latest() is None:
        container.scanner.scan()


@router.get("/dashboard/summary", response_model=DashboardSummary)
def summary(container: Container = Depends(get_container)) -> DashboardSummary:
    _ensure_snapshot(container)
    items = container.registry.list_items()
    running = [item for item in items if item.runtime.status == ServiceStatus.RUNNING]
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
    system = container.monitor.get_system_metrics()
    snapshot = container.scanner.latest()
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


@router.get("/dashboard/top-resources", response_model=TopResources)
def top_resources(container: Container = Depends(get_container)) -> TopResources:
    items = [item for item in container.registry.list_items() if item.metrics is not None]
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


@router.get("/dashboard/events", response_model=EventsResponse)
def events(
    limit: int = Query(default=20, ge=1, le=100),
    container: Container = Depends(get_container),
) -> EventsResponse:
    with container.db.session() as session:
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
