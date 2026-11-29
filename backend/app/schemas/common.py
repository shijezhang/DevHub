from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.domain import ManagementMode, ServiceStatus

__all__ = [
    "APIModel",
    "HealthCheckResult",
    "ManagementMode",
    "ServiceStatus",
]


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HealthCheckResult(APIModel):
    url: str
    ok: bool
    status_code: int | None = None
    error: str | None = None
    checked_at: datetime
