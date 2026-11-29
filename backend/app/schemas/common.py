from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ServiceStatus(str, Enum):
    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    STOPPING = "STOPPING"
    ERROR = "ERROR"
    UNKNOWN = "UNKNOWN"


class ManagementMode(str, Enum):
    MANAGED = "MANAGED"
    ADOPTED = "ADOPTED"


class HealthCheckResult(APIModel):
    url: str
    ok: bool
    status_code: int | None = None
    error: str | None = None
    checked_at: datetime
