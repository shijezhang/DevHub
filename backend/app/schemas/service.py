from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Annotated
from urllib.parse import urlparse

from pydantic import AfterValidator, Field, model_validator

from app.schemas.common import APIModel, ManagementMode, ServiceStatus
from app.schemas.monitoring import PortBindingView, ProcessNode, ServiceMetricsView

ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


# --------------------------------------------------------------------------
# Field normalization.  ServiceCreate and ServiceUpdate share these types so a
# rule cannot drift between the two endpoints.
# --------------------------------------------------------------------------


def _name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("name must not be blank")
    return value


def _name_optional(value: str | None) -> str | None:
    if value is None:
        return None
    return _name(value)


def _text(value: str) -> str:
    return value.strip()


def _text_optional(value: str | None) -> str | None:
    return value.strip() if value is not None else None


def _command(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _path(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    expanded = os.path.expanduser(value)
    if not os.path.isabs(expanded):
        raise ValueError("path must be absolute or start with ~")
    return os.path.normpath(expanded)


def _url(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must be an absolute http(s) URL")
    return value


def _tags(value: list[str]) -> list[str]:
    result: list[str] = []
    for tag in value:
        tag = tag.strip()
        if tag and tag not in result:
            result.append(tag)
    return result


def _tags_optional(value: list[str] | None) -> list[str] | None:
    return None if value is None else _tags(value)


def _ports(value: list[int]) -> list[int]:
    result: list[int] = []
    for port in value:
        if not 1 <= port <= 65535:
            raise ValueError(f"port out of range: {port}")
        if port not in result:
            result.append(port)
    return result


def _ports_optional(value: list[int] | None) -> list[int] | None:
    return None if value is None else _ports(value)


def _validate_env_keys(value: dict[str, str]) -> dict[str, str]:
    for key in value:
        if not ENV_KEY_RE.match(key):
            raise ValueError(f"invalid environment variable name: {key!r}")
    return value


def _env_optional(value: dict[str, str] | None) -> dict[str, str] | None:
    return None if value is None else _validate_env_keys(value)


def _secret_delete(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None
    result: list[str] = []
    for key in value:
        if not ENV_KEY_RE.match(key):
            raise ValueError(f"invalid environment variable name: {key!r}")
        if key not in result:
            result.append(key)
    return result


ServiceName = Annotated[str, AfterValidator(_name)]
OptionalServiceName = Annotated[str | None, AfterValidator(_name_optional)]
TrimmedText = Annotated[str, AfterValidator(_text)]
OptionalTrimmedText = Annotated[str | None, AfterValidator(_text_optional)]
OptionalCommand = Annotated[str | None, AfterValidator(_command)]
OptionalPath = Annotated[str | None, AfterValidator(_path)]
OptionalHttpUrl = Annotated[str | None, AfterValidator(_url)]
Tags = Annotated[list[str], AfterValidator(_tags)]
OptionalTags = Annotated[list[str] | None, AfterValidator(_tags_optional)]
Ports = Annotated[list[int], AfterValidator(_ports)]
OptionalPorts = Annotated[list[int] | None, AfterValidator(_ports_optional)]
EnvMap = Annotated[dict[str, str], AfterValidator(_validate_env_keys)]
OptionalEnvMap = Annotated[dict[str, str] | None, AfterValidator(_env_optional)]
OptionalSecretDelete = Annotated[list[str] | None, AfterValidator(_secret_delete)]


class ServiceCreate(APIModel):
    name: ServiceName = Field(min_length=1, max_length=120)
    description: TrimmedText = ""
    category: TrimmedText = Field(default="", max_length=64)
    tags: Tags = Field(default_factory=list)
    project_path: OptionalPath = None
    working_directory: OptionalPath = None
    command: OptionalCommand = None
    expected_ports: Ports = Field(default_factory=list)
    web_url: OptionalHttpUrl = None
    health_check_url: OptionalHttpUrl = None
    auto_start: bool = False
    management_mode: ManagementMode = ManagementMode.MANAGED
    env: EnvMap = Field(default_factory=dict)
    secret_env: EnvMap = Field(default_factory=dict)

    @model_validator(mode="after")
    def _auto_start_requires_config(self) -> "ServiceCreate":
        if self.auto_start and not (self.command and self.working_directory):
            raise ValueError("auto_start requires a command and working directory")
        return self


class ServiceUpdate(APIModel):
    name: OptionalServiceName = Field(default=None, min_length=1, max_length=120)
    description: OptionalTrimmedText = None
    category: OptionalTrimmedText = Field(default=None, max_length=64)
    tags: OptionalTags = None
    project_path: OptionalPath = None
    working_directory: OptionalPath = None
    command: OptionalCommand = None
    expected_ports: OptionalPorts = None
    web_url: OptionalHttpUrl = None
    health_check_url: OptionalHttpUrl = None
    auto_start: bool | None = None
    env: OptionalEnvMap = None
    secret_env: OptionalEnvMap = None
    secret_env_delete: OptionalSecretDelete = None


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
