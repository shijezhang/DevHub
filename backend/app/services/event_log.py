"""Standalone event recording for orchestrators that do not own a transaction.

Registry and supervisor write events inside their own database transaction.
The scheduler needs to record candidate-discovery events outside those flows;
this module gives it one canonical transaction boundary.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from app.core.database import Database
from app.repositories.event_repository import EventRepository


@dataclass(frozen=True)
class EventDraft:
    event_type: str
    message: str
    service_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class EventLog:
    def __init__(self, db: Database):
        self.db = db

    def record(self, draft: EventDraft) -> None:
        self.record_many([draft])

    def record_many(self, drafts: Iterable[EventDraft]) -> None:
        items = list(drafts)
        if not items:
            return
        with self.db.session() as session:
            repository = EventRepository(session)
            for draft in items:
                repository.add(
                    draft.event_type,
                    draft.message,
                    service_id=draft.service_id,
                    metadata=draft.metadata,
                )
