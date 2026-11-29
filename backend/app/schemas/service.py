from __future__ import annotations

import os
import re
from datetime import datetime
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator

from app.schemas.common import APIModel, ManagementMode, ServiceStatus
from app.schemas.monitoring import PortBindingView, ProcessNode, ServiceMetricsView

ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _normalize_path(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    expanded = os.path.expanduser(value)
    if not os.path.isabs(expanded):
        raise ValueError("path must be absolute or start with ~")
    return os.path.normpath(expanded)


def _normalize_url(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must be an absolute http(s) URL")
    return value


def _validate_env_keys(env: dict[str, str]) -> dict[str, str]:
    for key in env:
        if not ENV_KEY_RE.match(key):
            raise ValueError(f"invalid environment variable name: {key!r}")
    return env


class ServiceCreate(APIModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    category: str = Field(default="", max_length=64)
    tags: list[str] = Field(default_factory=list)
    project_path: str | None = None
    working_directory: str | None = None
    command: str | None = None
    expected_ports: list[int] = Field(default_factory=list)
    web_url: str | None = None
    health_check_url: str | None = None
    auto_start: bool = False
    management_mode: ManagementMode = ManagementMode.MANAGED
    env: dict[str, str] = Field(default_factory=dict)
    secret_env: dict[str, str] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _trim_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("description", "category")
    @classmethod
    def _trim_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("command")
    @classmethod
    def _trim_command(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("project_path", "working_directory")
    @classmethod
    def _paths(cls, value: str | None) -> str | None:
        return _normalize_path(value)

    @field_validator("web_url", "health_check_url")
    @classmethod
    def _urls(cls, value: str | None) -> str | None:
        return _normalize_url(value)

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        for tag in value:
            tag = tag.strip()
            if tag and tag not in result:
                result.append(tag)
        return result

    @field_validator("expected_ports")
    @classmethod
    def _ports(cls, value: list[int]) -> list[int]:
        result: list[int] = []
        for port in value:
            if not 1 <= port <= 65535:
                raise ValueError(f"port out of range: {port}")
            if port not in result:
                result.append(port)
        return result

    @field_validator("env", "secret_env")
    @classmethod
    def _env(cls, value: dict[str, str]) -> dict[str, str]:
        return _validate_env_keys(value)

    @model_validator(mode="after")
    def _auto_start_requires_config(self) -> "ServiceCreate":
        if self.auto_start and not (self.command and self.working_directory):
            raise ValueError("auto_start requires a command and working directory")
        return self


class ServiceUpdate(APIModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    category: str | None = Field(default=None, max_length=64)
    tags: list[str] | None = None
    project_path: str | None = None
    working_directory: str | None = None
    command: str | None = None
    expected_ports: list[int] | None = None
    web_url: str | None = None
    health_check_url: str | None = None
    auto_start: bool | None = None
    env: dict[str, str] | None = None
    secret_env: dict[str, str] | None = None
    secret_env_delete: list[str] | None = None

    @field_validator("name")
    @classmethod
    def _trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("description", "category")
    @classmethod
    def _trim_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("command")
    @classmethod
    def _trim_command(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("project_path", "working_directory")
    @classmethod
    def _paths(cls, value: str | None) -> str | None:
        return _normalize_path(value)

    @field_validator("web_url", "health_check_url")
    @classmethod
    def _urls(cls, value: str | None) -> str | None:
        return _normalize_url(value)

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        result: list[str] = []
        for tag in value:
            tag = tag.strip()
            if tag and tag not in result:
                result.append(tag)
        return result

    @field_validator("expected_ports")
    @classmethod
    def _ports(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        result: list[int] = []
        for port in value:
            if not 1 <= port <= 65535:
                raise ValueError(f"port out of range: {port}")
            if port not in result:
                result.append(port)
        return result

    @field_validator("env", "secret_env")
    @classmethod
    def _env(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is None:
            return None
        return _validate_env_keys(value)

    @field_validator("secret_env_delete")
    @classmethod
    def _secret_delete(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        result: list[str] = []
        for key in value:
            if not ENV_KEY_RE.match(key):
                raise ValueError(f"invalid environment variable name: {key!r}")
            if key not in result:
                result.append(key)
        return result


class RuntimeView(APIModel):
    status: ServiceStatus = ServiceStatus.STOPPED
    pid: int | None = None
    process_create_time: float | None = None
    pgid: int | None = None
    process_uid: int | None = None
    started_at: datetime | None = None
    last_exit_code: int | None = None
    last_error: str | None = None
    last_seen_at: datetime | None = None


class ServiceListItem(APIModel):
    id: str
    name: str
    description: str
    category: str
    tags: list[str]
    management_mode: ManagementMode
    auto_start: bool
    web_url: str | None
    expected_ports: list[int]
    project_path: str | None
    working_directory: str | None
    runtime: RuntimeView
    metrics: ServiceMetricsView | None = None
    ports: list[PortBindingView] = Field(default_factory=list)
    uptime_seconds: float | None = None
    start_configuration_error: str | None = None


class ServiceDetail(ServiceListItem):
    command: str | None
    health_check_url: str | None
    env: dict[str, str]
    env_keys: list[str]
    secret_env_keys: list[str]
    created_at: datetime
    updated_at: datetime


class ServiceProcesses(APIModel):
    service_id: str
    processes: list[ProcessNode]


class StopRequest(APIModel):
    confirm: bool = False
    force: bool = False


class RestartRequest(APIModel):
    confirm: bool = False
