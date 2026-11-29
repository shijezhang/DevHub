from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_container
from app.container import Container
from app.schemas.discovery import ClaimRequest, DiscoveryResponse, ScanResponse
from app.schemas.service import ServiceDetail
from app.services.realtime_events import service_updated

router = APIRouter(prefix="/discovery", tags=["discovery"])


@router.get("/candidates", response_model=DiscoveryResponse)
def candidates(container: Container = Depends(get_container)) -> DiscoveryResponse:
    return container.discovery.build()


@router.post(
    "/candidates/{candidate_id}/claim",
    response_model=ServiceDetail,
    status_code=status.HTTP_201_CREATED,
)
async def claim_candidate(
    candidate_id: str,
    payload: ClaimRequest | None = None,
    container: Container = Depends(get_container),
) -> ServiceDetail:
    request = payload or ClaimRequest()
    candidate = await run_in_threadpool(
        container.discovery.candidate, candidate_id
    )
    service_id = await run_in_threadpool(
        container.registry.adopt, candidate, request
    )
    detail = await run_in_threadpool(container.registry.detail, service_id)
    await container.hub.broadcast(service_updated(service_id))
    return detail


@router.post(
    "/candidates/{candidate_id}/dismiss",
    status_code=status.HTTP_204_NO_CONTENT,
)
def dismiss_candidate(
    candidate_id: str, container: Container = Depends(get_container)
) -> Response:
    container.discovery.dismiss(candidate_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/scan", response_model=ScanResponse)
def scan(container: Container = Depends(get_container)) -> ScanResponse:
    snapshot = container.scanner.scan()
    return ScanResponse(
        scanned_at=snapshot.scanned_at,
        binding_count=len(snapshot.bindings),
        errors=snapshot.errors,
    )
