from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_container
from app.container import Container
from app.schemas.monitoring import PortsResponse

router = APIRouter(prefix="/ports", tags=["ports"])


@router.get("/listening", response_model=PortsResponse)
def listening_ports(container: Container = Depends(get_container)) -> PortsResponse:
    # An explicit port listing is a refresh request: scan first so services
    # started moments ago are visible, then reuse the shared snapshot.
    container.scanner.scan()
    return container.registry.ports_listing()
