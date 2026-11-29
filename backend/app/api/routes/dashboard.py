from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_container
from app.container import Container
from app.schemas.dashboard import (
    DashboardSummary,
    EventsResponse,
    TopResources,
)

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/summary", response_model=DashboardSummary)
def summary(container: Container = Depends(get_container)) -> DashboardSummary:
    return container.dashboard.summary()


@router.get("/dashboard/top-resources", response_model=TopResources)
def top_resources(container: Container = Depends(get_container)) -> TopResources:
    return container.dashboard.top_resources()


@router.get("/dashboard/events", response_model=EventsResponse)
def events(
    limit: int = Query(default=20, ge=1, le=100),
    container: Container = Depends(get_container),
) -> EventsResponse:
    return container.dashboard.recent_events(limit=limit)
