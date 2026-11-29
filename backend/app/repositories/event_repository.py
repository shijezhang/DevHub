from __future__ import annotations

import json

from sqlalchemy import select

from app.core.time import utcnow
from app.models.service import Service
from app.models.service_event import ServiceEvent


class EventRepository:
    def __init__(self, session):
        self.session = session

    def add(
        self,
        event_type: str,
        message: str,
        service_id: str | None = None,
        metadata: dict | None = None,
    ) -> ServiceEvent:
        event = ServiceEvent(
            service_id=service_id,
            event_type=event_type,
            message=message,
            metadata_json=json.dumps(metadata or {}, ensure_ascii=False),
            created_at=utcnow(),
        )
        self.session.add(event)
        self.session.flush()
        return event

    def recent(self, limit: int = 20) -> list[tuple[ServiceEvent, str | None]]:
        statement = (
            select(ServiceEvent, Service.name)
            .outerjoin(Service, ServiceEvent.service_id == Service.id)
            .order_by(ServiceEvent.created_at.desc(), ServiceEvent.id.desc())
            .limit(limit)
        )
        return [(row[0], row[1]) for row in self.session.execute(statement).all()]

    def for_service(self, service_id: str, limit: int = 50) -> list[ServiceEvent]:
        statement = (
            select(ServiceEvent)
            .where(ServiceEvent.service_id == service_id)
            .order_by(ServiceEvent.created_at.desc(), ServiceEvent.id.desc())
            .limit(limit)
        )
        return list(self.session.scalars(statement).all())
