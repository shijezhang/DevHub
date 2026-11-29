from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.schemas.common import APIModel
from app.schemas.monitoring import PortBindingView


class DiscoveryCandidate(APIModel):
    id: str
    name: str
    pid: int
    process_create_time: float
    process_name: str
    command: str
    cwd: str | None = None
    project_path: str | None = None
    ports: list[int] = Field(default_factory=list)
    uid: int | None = None
    ppid: int | None = None
    discovered_at: datetime


class DiscoveryResponse(APIModel):
    candidates: list[DiscoveryCandidate] = Field(default_factory=list)
    other_ports: list[PortBindingView] = Field(default_factory=list)
    scanned_at: datetime | None = None
    scan_errors: list[str] = Field(default_factory=list)
    dev_directories: list[str] = Field(default_factory=list)


class ClaimRequest(APIModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = None
    category: str | None = Field(default=None, max_length=64)
    tags: list[str] | None = None


class DismissRequest(APIModel):
    candidate_id: str


class ScanResponse(APIModel):
    scanned_at: datetime
    binding_count: int
    errors: list[str] = Field(default_factory=list)
