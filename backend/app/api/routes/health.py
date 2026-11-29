from __future__ import annotations

import os

from fastapi import APIRouter, Depends

from app.api.deps import get_container
from app.container import Container
from app.core.time import iso_z, utcnow

router = APIRouter(tags=["health"])


@router.get("/health")
def health(container: Container = Depends(get_container)) -> dict:
    return {
        "status": "ok",
        "version": container.settings.version,
        "pid": os.getpid(),
        "time": iso_z(utcnow()),
    }
