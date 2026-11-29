from __future__ import annotations

import json
import threading

from app.core.database import Database
from app.repositories.settings_repository import GENERAL_KEY, SettingsRepository
from app.schemas.settings import GeneralSettings, SettingsUpdate


class AppSettingsService:
    """Cached access to the global settings stored in app_settings."""

    def __init__(self, db: Database):
        self.db = db
        self._lock = threading.Lock()
        self._cache: GeneralSettings | None = None

    def get(self) -> GeneralSettings:
        with self._lock:
            if self._cache is None:
                self._cache = self._load()
            return self._cache

    def _load(self) -> GeneralSettings:
        with self.db.session() as session:
            raw = SettingsRepository(session).get_raw(GENERAL_KEY)
        if not raw:
            return GeneralSettings()
        try:
            return GeneralSettings.model_validate(json.loads(raw))
        except Exception:
            return GeneralSettings()

    def update(self, payload: SettingsUpdate) -> GeneralSettings:
        with self._lock:
            current = self._cache or self._load()
            data = current.model_dump()
            for field in payload.model_fields_set:
                value = getattr(payload, field)
                if value is not None:
                    data[field] = value
            updated = GeneralSettings.model_validate(data)
            with self.db.session() as session:
                SettingsRepository(session).set_raw(
                    GENERAL_KEY, json.dumps(updated.model_dump(), ensure_ascii=False)
                )
            self._cache = updated
            return updated
