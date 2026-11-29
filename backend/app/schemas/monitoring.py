from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.schemas.common import APIModel


class PortBindingView(APIModel):
    protocol: str = "tcp"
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
    service_id: str | None = None
    service_name: str | None = None


class PortsResponse(APIModel):
    bindings: list[PortBindingView] = Field(default_factory=list)
    scanned_at: datetime | None = None
    errors: list[str] = Field(default_factory=list)


class ServiceMetricsView(APIModel):
    cpu_percent: float = 0.0
    memory_rss_bytes: int = 0
    process_count: int = 0
    connection_count: int = 0
    connections_limited: bool = False
    sampled_at: datetime | None = None


class SystemMetricsView(APIModel):
    upload_bps: float = 0.0
    download_bps: float = 0.0
    sampled_at: datetime | None = None


class ProcessNode(APIModel):
    pid: int
    ppid: int | None = None
    name: str
    cmdline: str
    cpu_percent: float = 0.0
    memory_rss_bytes: int = 0
    ports: list[int] = Field(default_factory=list)
    create_time: float | None = None
    depth: int = 0


class LogResponse(APIModel):
    service_id: str
    lines: list[str] = Field(default_factory=list)
    note: str | None = None
    available: bool = True


class ActionResult(APIModel):
    service_id: str
    status: str
    message: str
    still_running: bool = False
