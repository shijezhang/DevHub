from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.schemas.common import APIModel, ServiceStatus


class DashboardSummary(APIModel):
    running_services: int = 0
    registered_services: int = 0
    active_ports: int = 0
    total_cpu_percent: float = 0.0
    total_memory_rss_bytes: int = 0
    upload_bps: float = 0.0
    download_bps: float = 0.0
    last_scan_at: datetime | None = None
    sampled_at: datetime | None = None


class TopResourceEntry(APIModel):
    service_id: str
    name: str
    status: ServiceStatus
    management_mode: str
    cpu_percent: float = 0.0
    memory_rss_bytes: int = 0


class TopResources(APIModel):
    cpu: list[TopResourceEntry] = Field(default_factory=list)
    memory: list[TopResourceEntry] = Field(default_factory=list)


class EventView(APIModel):
    id: int
    service_id: str | None = None
    service_name: str | None = None
    event_type: str
    message: str
    created_at: datetime


class EventsResponse(APIModel):
    events: list[EventView] = Field(default_factory=list)
