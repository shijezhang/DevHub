from __future__ import annotations

from sqlalchemy import select

from app.core.errors import NotFoundError
from app.models.service import Service
from app.models.service_runtime import ServiceRuntime


class ServiceRepository:
    def __init__(self, session):
        self.session = session

    def list_services(self, include_deleted: bool = False) -> list[Service]:
        statement = select(Service).order_by(Service.created_at.asc())
        if not include_deleted:
            statement = statement.where(Service.is_deleted.is_(False))
        return list(self.session.scalars(statement).all())

    def get(self, service_id: str, include_deleted: bool = False) -> Service | None:
        statement = select(Service).where(Service.id == service_id)
        if not include_deleted:
            statement = statement.where(Service.is_deleted.is_(False))
        return self.session.scalars(statement).first()

    def require(self, service_id: str, include_deleted: bool = False) -> Service:
        service = self.get(service_id, include_deleted=include_deleted)
        if service is None:
            raise NotFoundError("服务不存在或已被删除。")
        return service

    def add(self, service: Service) -> Service:
        self.session.add(service)
        return service

    def delete_hard(self, service: Service) -> None:
        self.session.delete(service)

    def get_runtime(self, service_id: str) -> ServiceRuntime | None:
        return self.session.get(ServiceRuntime, service_id)

    def ensure_runtime(self, service_id: str) -> ServiceRuntime:
        runtime = self.get_runtime(service_id)
        if runtime is None:
            runtime = ServiceRuntime(service_id=service_id)
            self.session.add(runtime)
            self.session.flush()
        return runtime

    def delete_runtime(self, service_id: str) -> None:
        runtime = self.get_runtime(service_id)
        if runtime is not None:
            self.session.delete(runtime)

    def list_runtimes(self) -> list[ServiceRuntime]:
        return list(self.session.scalars(select(ServiceRuntime)).all())

    def registered_processes(self) -> set[tuple[int, float]]:
        """Identities of processes currently claimed by non-deleted services."""
        identities: set[tuple[int, float]] = set()
        rows = self.session.execute(
            select(Service.id, ServiceRuntime.pid, ServiceRuntime.process_create_time)
            .join(ServiceRuntime, ServiceRuntime.service_id == Service.id)
            .where(Service.is_deleted.is_(False), ServiceRuntime.pid.is_not(None))
        ).all()
        for _service_id, pid, create_time in rows:
            if pid is not None and create_time is not None:
                identities.add((pid, create_time))
        return identities
