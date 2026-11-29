"""Attribute TCP listen bindings to services via the process tree.

A service owns a binding when the binding's PID belongs to the service's
validated process tree.  If the scan exposed a process create time, it must
match the process tree identity; this prevents attributing a reused PID.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from app.models.service import Service
from app.services.port_scanner import PortBinding
from app.services.process_tree import collect_tree, resolve_process

IDENTITY_TOLERANCE_SECONDS = 0.05


@dataclass(frozen=True)
class PortAttribution:
    by_service: dict[str, tuple[PortBinding, ...]]
    by_pid: dict[int, tuple[str, str]]
    pid_create_time: dict[int, float]
    service_pids: dict[str, frozenset[int]]

    def ports_for(self, service_id: str) -> tuple[PortBinding, ...]:
        return self.by_service.get(service_id, ())

    def owner_for(self, binding: PortBinding) -> tuple[str, str] | None:
        if binding.pid is None:
            return None
        owner = self.by_pid.get(binding.pid)
        if owner is None:
            return None
        expected = self.pid_create_time.get(binding.pid)
        if (
            binding.process_create_time is not None
            and expected is not None
            and abs(binding.process_create_time - expected) > IDENTITY_TOLERANCE_SECONDS
        ):
            return None
        return owner


def attribute_ports(
    services: Iterable[Service], bindings: Iterable[PortBinding]
) -> PortAttribution:
    pid_owner: dict[int, tuple[str, str]] = {}
    pid_create_time: dict[int, float] = {}
    service_pids: dict[str, frozenset[int]] = {}

    for service in services:
        runtime = service.runtime
        if runtime is None or runtime.pid is None:
            continue
        main = resolve_process(runtime.pid, runtime.process_create_time)
        if main is None:
            continue
        records = collect_tree(main)
        pids: set[int] = set()
        for record in records:
            pids.add(record.pid)
            pid_owner[record.pid] = (service.id, service.name)
            if record.create_time is not None:
                pid_create_time[record.pid] = record.create_time
        service_pids[service.id] = frozenset(pids)

    by_service: dict[str, list[PortBinding]] = {}
    by_pid: dict[int, tuple[str, str]] = {}
    for binding in bindings:
        if binding.is_devhub:
            continue
        owner = pid_owner.get(binding.pid) if binding.pid is not None else None
        if owner is None or binding.pid is None:
            continue
        expected = pid_create_time.get(binding.pid)
        if (
            binding.process_create_time is not None
            and expected is not None
            and abs(binding.process_create_time - expected) > IDENTITY_TOLERANCE_SECONDS
        ):
            continue
        by_service.setdefault(owner[0], []).append(binding)
        by_pid[binding.pid] = owner

    return PortAttribution(
        by_service={key: tuple(value) for key, value in by_service.items()},
        by_pid=by_pid,
        pid_create_time=pid_create_time,
        service_pids=service_pids,
    )


def ports_by_pid(bindings: Iterable[PortBinding]) -> dict[int, set[int]]:
    result: dict[int, set[int]] = {}
    for binding in bindings:
        if binding.pid is not None:
            result.setdefault(binding.pid, set()).add(binding.port)
    return result
