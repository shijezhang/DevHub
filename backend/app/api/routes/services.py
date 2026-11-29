from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_container
from app.container import Container
from app.core.time import iso_z, utcnow
from app.schemas.common import HealthCheckResult, ManagementMode
from app.schemas.monitoring import ActionResult, LogResponse, ServiceMetricsView
from app.schemas.service import (
    RestartRequest,
    ServiceCreate,
    ServiceDetail,
    ServiceListItem,
    ServiceProcesses,
    ServiceUpdate,
    StopRequest,
)

router = APIRouter(prefix="/services", tags=["services"])


async def _broadcast(container: Container, event_type: str, data: dict) -> None:
    await container.hub.broadcast(
        {"type": event_type, "timestamp": iso_z(utcnow()), "data": data}
    )


@router.get("", response_model=list[ServiceListItem])
def list_services(container: Container = Depends(get_container)) -> list[ServiceListItem]:
    return container.registry.list_items()


@router.post("", response_model=ServiceDetail, status_code=status.HTTP_201_CREATED)
async def create_service(
    payload: ServiceCreate, container: Container = Depends(get_container)
) -> ServiceDetail:
    detail = await run_in_threadpool(container.registry.create, payload)
    await _broadcast(container, "service.updated", {"service_id": detail.id})
    return detail


@router.get("/{service_id}", response_model=ServiceDetail)
def get_service(
    service_id: str, container: Container = Depends(get_container)
) -> ServiceDetail:
    return container.registry.detail(service_id)


@router.patch("/{service_id}", response_model=ServiceDetail)
async def update_service(
    service_id: str,
    payload: ServiceUpdate,
    container: Container = Depends(get_container),
) -> ServiceDetail:
    detail = await run_in_threadpool(container.registry.update, service_id, payload)
    await _broadcast(container, "service.updated", {"service_id": service_id})
    return detail


@router.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service(
    service_id: str, container: Container = Depends(get_container)
) -> Response:
    await run_in_threadpool(container.registry.delete, service_id)
    await _broadcast(container, "service.deleted", {"service_id": service_id})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{service_id}/start", response_model=ActionResult)
async def start_service(
    service_id: str, container: Container = Depends(get_container)
) -> ActionResult:
    outcome = await run_in_threadpool(container.supervisor.start, service_id)
    await _broadcast(
        container,
        "service.status_changed",
        {
            "service_id": outcome.service_id,
            "status": outcome.status,
            "message": outcome.message,
        },
    )
    return ActionResult(
        service_id=outcome.service_id,
        status=outcome.status,
        message=outcome.message,
        still_running=outcome.still_running,
    )


@router.post("/{service_id}/stop", response_model=ActionResult)
async def stop_service(
    service_id: str,
    payload: StopRequest | None = None,
    container: Container = Depends(get_container),
) -> ActionResult:
    request = payload or StopRequest()
    outcome = await run_in_threadpool(
        container.supervisor.stop,
        service_id,
        confirm=request.confirm,
        force=request.force,
    )
    await _broadcast(
        container,
        "service.status_changed",
        {
            "service_id": outcome.service_id,
            "status": outcome.status,
            "message": outcome.message,
        },
    )
    return ActionResult(
        service_id=outcome.service_id,
        status=outcome.status,
        message=outcome.message,
        still_running=outcome.still_running,
    )


@router.post("/{service_id}/restart", response_model=ActionResult)
async def restart_service(
    service_id: str,
    payload: RestartRequest | None = None,
    container: Container = Depends(get_container),
) -> ActionResult:
    request = payload or RestartRequest()
    outcome = await run_in_threadpool(
        container.supervisor.restart, service_id, confirm=request.confirm
    )
    await _broadcast(
        container,
        "service.status_changed",
        {
            "service_id": outcome.service_id,
            "status": outcome.status,
            "message": outcome.message,
        },
    )
    return ActionResult(
        service_id=outcome.service_id,
        status=outcome.status,
        message=outcome.message,
        still_running=outcome.still_running,
    )


@router.get("/{service_id}/processes", response_model=ServiceProcesses)
def service_processes(
    service_id: str, container: Container = Depends(get_container)
) -> ServiceProcesses:
    container.registry.detail(service_id)
    return ServiceProcesses(
        service_id=service_id,
        processes=container.supervisor.processes_for(service_id),
    )


@router.get("/{service_id}/logs", response_model=LogResponse)
def service_logs(
    service_id: str,
    lines: int = Query(default=200, ge=1, le=2000),
    container: Container = Depends(get_container),
) -> LogResponse:
    detail = container.registry.detail(service_id)
    if detail.management_mode == ManagementMode.ADOPTED:
        return LogResponse(
            service_id=service_id,
            lines=[],
            available=False,
            note="该进程由外部终端启动，DevHub 无法读取其启动前的终端输出。",
        )
    content = container.log_manager.tail(service_id, lines=lines)
    return LogResponse(
        service_id=service_id,
        lines=content,
        available=True,
        note=None if content else "日志文件暂无内容。",
    )


@router.get("/{service_id}/metrics", response_model=ServiceMetricsView)
def service_metrics(
    service_id: str, container: Container = Depends(get_container)
) -> ServiceMetricsView:
    container.registry.detail(service_id)
    metrics = container.monitor.get_service_metrics(service_id)
    if metrics is None:
        return ServiceMetricsView()
    return ServiceMetricsView(
        cpu_percent=metrics.cpu_percent,
        memory_rss_bytes=metrics.memory_rss_bytes,
        process_count=metrics.process_count,
        connection_count=metrics.connection_count,
        connections_limited=metrics.connections_limited,
        sampled_at=metrics.sampled_at,
    )


@router.post("/{service_id}/health-check", response_model=HealthCheckResult)
def service_health_check(
    service_id: str, container: Container = Depends(get_container)
) -> HealthCheckResult:
    return container.registry.health_check(service_id)
