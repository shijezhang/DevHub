from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime
from app.core.time import utcnow
from app.domain import ServiceStatus

if TYPE_CHECKING:
    from app.models.service import Service


class ServiceRuntime(Base):
    __tablename__ = "service_runtime"

    service_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("services.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ServiceStatus.STOPPED.value
    )
    pid: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    process_create_time: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pgid: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    process_uid: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    command_fingerprint: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    last_exit_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    service: Mapped["Service"] = relationship(back_populates="runtime")
