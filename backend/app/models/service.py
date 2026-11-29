from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime
from app.core.time import utcnow

if TYPE_CHECKING:
    from app.models.service_runtime import ServiceRuntime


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
        String(16), nullable=False, default="MANAGED"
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
