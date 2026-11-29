from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_container
from app.container import Container
from app.schemas.monitoring import PortsResponse

router = APIRouter(prefix="/ports", tags=["ports"])


@router.get("/listening", response_model=PortsResponse)
def listening_ports(container: Container = Depends(get_container)) -> PortsResponse:
    return container.registry.refresh_ports_listing()
