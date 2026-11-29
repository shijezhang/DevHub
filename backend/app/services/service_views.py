"""Canonical mapping from domain objects to API view schemas.

Keeping these conversions in one module prevents the registry, supervisor,
scheduler, and routes from drifting apart when a field is added or renamed.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from app.domain import parse_service_status
from app.models.service_runtime import ServiceRuntime
from app.schemas.monitoring import PortBindingView, ProcessNode, ServiceMetricsView
from app.schemas.service import RuntimeView
from app.services.port_scanner import PortBinding
from app.services.process_tree import ProcessRecord
from app.services.resource_monitor import ServiceMetrics


def metrics_view(metrics: ServiceMetrics | None) -> ServiceMetricsView | None:
    if metrics is None:
        return None
    return ServiceMetricsView(
        cpu_percent=metrics.cpu_percent,
        memory_rss_bytes=metrics.memory_rss_bytes,
        process_count=metrics.process_count,
        connection_count=metrics.connection_count,
        connections_limited=metrics.connections_limited,
        sampled_at=metrics.sampled_at,
    )


def metrics_view_or_empty(metrics: ServiceMetrics | None) -> ServiceMetricsView:
    return metrics_view(metrics) or ServiceMetricsView()


def runtime_view(runtime: ServiceRuntime | None) -> RuntimeView:
    if runtime is None:
        return RuntimeView()
    return RuntimeView(
        status=parse_service_status(runtime.status),
        pid=runtime.pid,
        process_create_time=runtime.process_create_time,
        pgid=runtime.pgid,
        process_uid=runtime.process_uid,
        started_at=runtime.started_at,
        last_exit_code=runtime.last_exit_code,
        last_error=runtime.last_error,
        last_seen_at=runtime.last_seen_at,
    )


def port_view(
    binding: PortBinding,
    *,
    service_id: str | None = None,
    service_name: str | None = None,
) -> PortBindingView:
    return PortBindingView(
        protocol=binding.protocol,
        local_address=binding.local_address,
        port=binding.port,
        pid=binding.pid,
        process_name=binding.process_name,
        process_create_time=binding.process_create_time,
        command=binding.command,
        ppid=binding.ppid,
        cwd=binding.cwd,
        uid=binding.uid,
        is_devhub=binding.is_devhub,
        service_id=service_id,
        service_name=service_name,
    )


def process_nodes(
    records: Iterable[ProcessRecord],
    metrics: ServiceMetrics | None,
    ports_by_pid: Mapping[int, set[int]],
) -> list[ProcessNode]:
    nodes: list[ProcessNode] = []
    for record in records:
        nodes.append(
            ProcessNode(
                pid=record.pid,
                ppid=record.ppid,
                name=record.name,
                cmdline=record.command,
                cpu_percent=(
                    metrics.process_cpu.get(record.pid, 0.0)
                    if metrics is not None
                    else 0.0
                ),
                memory_rss_bytes=record.rss,
                ports=sorted(ports_by_pid.get(record.pid, set())),
                create_time=record.create_time,
                depth=record.depth,
            )
        )
    return nodes
