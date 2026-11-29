from __future__ import annotations

import json
from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime
from app.core.time import utcnow
from app.domain import ManagementMode

if TYPE_CHECKING:
    from app.models.service_runtime import ServiceRuntime


def _load_json(raw: str | None, fallback: Any) -> Any:
    try:
        value = json.loads(raw or "")
    except (TypeError, ValueError):
        return fallback
    return value if isinstance(value, type(fallback)) else fallback


class Service(Base):
    __tablename__ = "services"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    project_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    working_directory: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    command: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expected_ports_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    web_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    health_check_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    auto_start: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    management_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ManagementMode.MANAGED.value
    )
    env_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    secret_env_keys_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    runtime: Mapped[Optional["ServiceRuntime"]] = relationship(
        back_populates="service",
        uselist=False,
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # ---------------------------------------------------------- typed views
    # JSON columns are an implementation detail; read them through these
    # properties so corrupt or legacy rows degrade to empty values instead of
    # raising in view assembly.

    @property
    def tags(self) -> list[str]:
        return [str(item) for item in _load_json(self.tags_json, [])]

    @property
    def expected_ports(self) -> list[int]:
        ports: list[int] = []
        for item in _load_json(self.expected_ports_json, []):
            try:
                port = int(item)
            except (TypeError, ValueError):
                continue
            if 1 <= port <= 65535 and port not in ports:
                ports.append(port)
        return ports

    @property
    def env(self) -> dict[str, str]:
        return {
            str(key): str(value)
            for key, value in _load_json(self.env_json, {}).items()
        }

    @property
    def secret_env_keys(self) -> list[str]:
        return [
            item
            for item in _load_json(self.secret_env_keys_json, [])
            if isinstance(item, str)
        ]
