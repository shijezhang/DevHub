"""Canonical WebSocket event payloads.

Every backend producer (scheduler, routes, websocket handshake) builds events
through these helpers so the wire contract has one implementation.  The event
type names are mirrored in frontend/src/api/events.ts and checked by a test.
"""

from __future__ import annotations

from typing import Any

from app.core.time import iso_z, utcnow
from app.schemas.discovery import DiscoveryCandidate
from app.schemas.monitoring import ServiceMetricsView
from app.services.port_scanner import ScanSnapshot
from app.services.resource_monitor import SystemMetrics

METRICS_UPDATE = "metrics.update"
SYSTEM_NETWORK_UPDATED = "system.network_updated"
SERVICE_STATUS_CHANGED = "service.status_changed"
SERVICE_EVENT_CREATED = "service.event_created"
SERVICE_UPDATED = "service.updated"
SERVICE_DELETED = "service.deleted"
PORT_SNAPSHOT_UPDATED = "port.snapshot_updated"
DISCOVERY_CANDIDATE_ADDED = "discovery.candidate_added"
DISCOVERY_CANDIDATE_REMOVED = "discovery.candidate_removed"
HELLO = "hello"
PONG = "pong"

EVENT_TYPES = frozenset(
    {
        METRICS_UPDATE,
        SYSTEM_NETWORK_UPDATED,
        SERVICE_STATUS_CHANGED,
        SERVICE_EVENT_CREATED,
        SERVICE_UPDATED,
        SERVICE_DELETED,
        PORT_SNAPSHOT_UPDATED,
        DISCOVERY_CANDIDATE_ADDED,
        DISCOVERY_CANDIDATE_REMOVED,
        HELLO,
        PONG,
    }
)


def _event(event_type: str, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": event_type,
        "timestamp": iso_z(utcnow()),
        "data": data,
    }


def hello(version: str, connections: int) -> dict[str, Any]:
    return _event(HELLO, {"version": version, "connections": connections})


def pong() -> dict[str, Any]:
    return _event(PONG, {})


def service_updated(service_id: str) -> dict[str, Any]:
    return _event(SERVICE_UPDATED, {"service_id": service_id})


def service_deleted(service_id: str) -> dict[str, Any]:
    return _event(SERVICE_DELETED, {"service_id": service_id})


def status_changed(
    service_id: str,
    status: str,
    message: str | None = None,
    service_name: str | None = None,
) -> dict[str, Any]:
    return _event(
        SERVICE_STATUS_CHANGED,
        {
            "service_id": service_id,
            "service_name": service_name,
            "status": status,
            "message": message,
        },
    )


def event_created(
    event_type: str, message: str, service_id: str | None = None
) -> dict[str, Any]:
    return _event(
        SERVICE_EVENT_CREATED,
        {
            "event_type": event_type,
            "message": message,
            "service_id": service_id,
        },
    )


def metrics_updated(service_id: str, view: ServiceMetricsView) -> dict[str, Any]:
    return _event(
        METRICS_UPDATE,
        {"service_id": service_id, **view.model_dump(mode="json")},
    )


def system_network_updated(system: SystemMetrics) -> dict[str, Any]:
    return _event(
        SYSTEM_NETWORK_UPDATED,
        {
            "upload_bps": system.upload_bps,
            "download_bps": system.download_bps,
            "sampled_at": iso_z(system.sampled_at),
        },
    )


def port_snapshot_updated(
    snapshot: ScanSnapshot, service_ports: dict[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    return _event(
        PORT_SNAPSHOT_UPDATED,
        {
            "scanned_at": iso_z(snapshot.scanned_at),
            "binding_count": len(snapshot.bindings),
            "errors": snapshot.errors,
            "services": service_ports,
        },
    )


def candidate_added(candidate: DiscoveryCandidate) -> dict[str, Any]:
    return _event(
        DISCOVERY_CANDIDATE_ADDED,
        {
            "candidate_id": candidate.id,
            "name": candidate.name,
            "ports": candidate.ports,
        },
    )


def candidate_removed(candidate_id: str) -> dict[str, Any]:
    return _event(DISCOVERY_CANDIDATE_REMOVED, {"candidate_id": candidate_id})
