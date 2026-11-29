from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_container
from app.container import Container
from app.schemas.settings import SettingsRead, SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])


def _read(container: Container) -> SettingsRead:
    general = container.settings_service.get()
    return SettingsRead(
        dev_directories=general.dev_directories,
        scan_interval_seconds=general.scan_interval_seconds,
        sample_interval_seconds=general.sample_interval_seconds,
        log_max_mb=general.log_max_mb,
        log_backup_count=general.log_backup_count,
        data_dir=str(container.settings.data_dir),
        log_dir=str(container.settings.logs_dir),
        version=container.settings.version,
    )


@router.get("", response_model=SettingsRead)
def get_settings(container: Container = Depends(get_container)) -> SettingsRead:
    return _read(container)


@router.patch("", response_model=SettingsRead)
def update_settings(
    payload: SettingsUpdate, container: Container = Depends(get_container)
) -> SettingsRead:
    container.settings_service.update(payload)
    return _read(container)
