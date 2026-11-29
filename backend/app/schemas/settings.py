from __future__ import annotations

import os

from pydantic import Field, field_validator

from app.schemas.common import APIModel


class GeneralSettings(APIModel):
    dev_directories: list[str] = Field(default_factory=list)
    scan_interval_seconds: float = Field(default=3.0, ge=1.0, le=60.0)
    sample_interval_seconds: float = Field(default=2.0, ge=1.0, le=60.0)
    log_max_mb: int = Field(default=10, ge=1, le=100)
    log_backup_count: int = Field(default=3, ge=1, le=10)

    @field_validator("dev_directories")
    @classmethod
    def _directories(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        for item in value:
            item = item.strip()
            if not item:
                continue
            expanded = os.path.expanduser(item)
            if not os.path.isabs(expanded):
                raise ValueError("development directories must be absolute paths")
            normalized = os.path.normpath(expanded)
            if normalized not in result:
                result.append(normalized)
        return result

    @property
    def log_max_bytes(self) -> int:
        return self.log_max_mb * 1024 * 1024


class SettingsUpdate(APIModel):
    dev_directories: list[str] | None = None
    scan_interval_seconds: float | None = Field(default=None, ge=1.0, le=60.0)
    sample_interval_seconds: float | None = Field(default=None, ge=1.0, le=60.0)
    log_max_mb: int | None = Field(default=None, ge=1, le=100)
    log_backup_count: int | None = Field(default=None, ge=1, le=10)

    @field_validator("dev_directories")
    @classmethod
    def _directories(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return GeneralSettings._directories(value)


class SettingsRead(APIModel):
    dev_directories: list[str]
    scan_interval_seconds: float
    sample_interval_seconds: float
    log_max_mb: int
    log_backup_count: int
    data_dir: str
    log_dir: str
    version: str
