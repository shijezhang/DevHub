from __future__ import annotations

from app.core.time import utcnow
from app.models.app_setting import AppSetting

GENERAL_KEY = "general"


class SettingsRepository:
    def __init__(self, session):
        self.session = session

    def get_raw(self, key: str) -> str | None:
        setting = self.session.get(AppSetting, key)
        return setting.value_json if setting is not None else None

    def set_raw(self, key: str, value_json: str) -> None:
        setting = self.session.get(AppSetting, key)
        if setting is None:
            setting = AppSetting(key=key, value_json=value_json, updated_at=utcnow())
            self.session.add(setting)
        else:
            setting.value_json = value_json
            setting.updated_at = utcnow()
        self.session.flush()
