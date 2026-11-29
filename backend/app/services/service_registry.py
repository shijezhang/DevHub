from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
import uuid

from app.core.database import Database
from app.core.errors import ConflictError, ValidationError
from app.core.logging import get_logger
from app.core.time import seconds_since, utcnow
from app.domain import ManagementMode, ServiceStatus, parse_management_mode
from app.models.service import Service
from app.models.service_runtime import ServiceRuntime
from app.repositories.event_repository import EventRepository
from app.repositories.service_repository import ServiceRepository
from app.schemas.common import HealthCheckResult
from app.schemas.discovery import ClaimRequest, DiscoveryCandidate
from app.schemas.monitoring import PortsResponse
from app.schemas.service import (
    ServiceCreate,
    ServiceDetail,
    ServiceListItem,
    ServiceUpdate,
)
from app.services.keychain_manager import KeychainManager
from app.services.port_attribution import attribute_ports
from app.services.port_scanner import PortBinding, PortScanner
from app.services.process_tree import (
    ProcessState,
    group_has_live_members,
    inspect_process,
)
from app.services.resource_monitor import ResourceMonitor
from app.services.service_views import metrics_view, port_view, runtime_view
from app.services.start_config import auto_start_problem, inspect_start_config

logger = get_logger("devhub.registry")


class ServiceRegistry:
    def __init__(
        self,
        db: Database,
        scanner: PortScanner,
        monitor: ResourceMonitor,
        keychain: KeychainManager,
    ):
        self.db = db
        self.scanner = scanner
        self.monitor = monitor
        self.keychain = keychain
        # Claims are serialized so two requests cannot register the same
        # process instance twice.  DevHub supports one backend per data dir;
        # a cross-process guard would require a database constraint.
        self._adopt_lock = threading.Lock()

    # ------------------------------------------------------------------ create
    def create(self, payload: ServiceCreate) -> ServiceDetail:
        if payload.auto_start:
            self._validate_auto_start(
                mode=payload.management_mode.value,
                command=payload.command,
                working_directory=payload.working_directory,
            )
        service_id = str(uuid.uuid4())
        secret_keys = sorted(payload.secret_env.keys())
        written: list[str] = []
        try:
            for key, value in payload.secret_env.items():
                self.keychain.set_secret(service_id, key, value)
                written.append(key)
            service = Service(
                id=service_id,
                name=payload.name,
                description=payload.description,
                category=payload.category,
                tags_json=json.dumps(payload.tags, ensure_ascii=False),
                project_path=payload.project_path,
                working_directory=payload.working_directory,
                command=payload.command,
                expected_ports_json=json.dumps(payload.expected_ports),
                web_url=payload.web_url,
                health_check_url=payload.health_check_url,
                auto_start=payload.auto_start,
                management_mode=payload.management_mode.value,
                env_json=json.dumps(payload.env, ensure_ascii=False),
                secret_env_keys_json=json.dumps(secret_keys),
                is_deleted=False,
            )
            with self.db.session() as session:
                repo = ServiceRepository(session)
                repo.add(service)
                session.add(
                    ServiceRuntime(
                        service_id=service_id, status=ServiceStatus.STOPPED.value
                    )
                )
                EventRepository(session).add(
                    "service.created",
                    f"服务“{payload.name}”已创建。",
                    service_id=service_id,
                )
        except Exception:
            self._delete_secrets_quietly(service_id, written)
            raise
        return self.detail(service_id)

    def adopt(self, candidate: DiscoveryCandidate, request: ClaimRequest) -> str:
        """Register a discovered external process as an Adopted Service."""
        with self._adopt_lock:
            return self._adopt_locked(candidate, request)

    def _adopt_locked(
        self, candidate: DiscoveryCandidate, request: ClaimRequest
    ) -> str:
        if (
            inspect_process(candidate.pid, candidate.process_create_time)
            is not ProcessState.ALIVE
        ):
            raise ConflictError("候选进程已退出或 PID 身份已变化，无法认领。")

        service_id = str(uuid.uuid4())
        name = (request.name or candidate.name or "").strip() or candidate.name
        tags = [tag.strip() for tag in (request.tags or []) if tag.strip()]
        web_url = (
            f"http://127.0.0.1:{candidate.ports[0]}" if candidate.ports else None
        )
        with self.db.session() as session:
            repo = ServiceRepository(session)
            identity = (candidate.pid, candidate.process_create_time)
            if identity in repo.registered_processes():
                raise ConflictError("该进程已被登记为服务，请刷新 Discovery 列表。")
            service = Service(
                id=service_id,
                name=name,
                description=(request.description or "").strip(),
                category=(request.category or "").strip(),
                tags_json=json.dumps(tags, ensure_ascii=False),
                project_path=candidate.project_path,
                working_directory=candidate.cwd,
                command=candidate.command or None,
                expected_ports_json=json.dumps(candidate.ports),
                web_url=web_url,
                health_check_url=None,
                auto_start=False,
                management_mode=ManagementMode.ADOPTED.value,
                env_json="{}",
                secret_env_keys_json="[]",
                is_deleted=False,
            )
            repo.add(service)
            session.add(
                ServiceRuntime(
                    service_id=service_id,
                    status=ServiceStatus.RUNNING.value,
                    pid=candidate.pid,
                    process_create_time=candidate.process_create_time,
                    pgid=None,
                    process_uid=candidate.uid,
                    command_fingerprint=candidate.command,
                    started_at=None,
                    last_seen_at=utcnow(),
                )
            )
            EventRepository(session).add(
                "service.claimed",
                f"已认领外部进程，PID {candidate.pid}。",
                service_id=service_id,
                metadata={"pid": candidate.pid, "ports": candidate.ports},
            )
        return service_id

    # ------------------------------------------------------------------ update
    def update(self, service_id: str, payload: ServiceUpdate) -> ServiceDetail:
        fields = payload.model_fields_set
        service, _runtime = self._load(service_id)

        new_command = service.command
        new_workdir = service.working_directory
        if "command" in fields:
            new_command = payload.command
        if "working_directory" in fields:
            new_workdir = payload.working_directory

        new_mode = service.management_mode
        new_auto_start = (
            bool(payload.auto_start) if "auto_start" in fields else service.auto_start
        )
        if new_auto_start:
            self._validate_auto_start(new_mode, new_command, new_workdir)

        if "name" in fields and payload.name is None:
            raise ValidationError("服务名称不能为空。")

        old_secret_keys: set[str] = set(service.secret_env_keys)
        secret_set = dict(payload.secret_env or {})
        secret_delete = set(payload.secret_env_delete or [])
        resulting_keys = (old_secret_keys | set(secret_set.keys())) - secret_delete

        written: list[str] = []
        try:
            for key, value in secret_set.items():
                self.keychain.set_secret(service_id, key, value)
                written.append(key)
        except Exception:
            self._delete_secrets_quietly(service_id, written)
            raise

        changed: list[str] = []
        try:
            with self.db.session() as session:
                repo = ServiceRepository(session)
                stored = repo.require(service_id)
                self._apply_update(stored, payload, fields)
                stored.secret_env_keys_json = json.dumps(sorted(resulting_keys))
                changed = sorted(fields - {"secret_env", "secret_env_delete"})
                EventRepository(session).add(
                    "service.updated",
                    f"服务“{stored.name}”配置已更新。",
                    service_id=service_id,
                    metadata={"fields": changed},
                )
        except Exception:
            self._delete_secrets_quietly(service_id, written)
            raise

        for key in old_secret_keys - resulting_keys:
            try:
                self.keychain.delete_secret(service_id, key)
            except Exception as exc:  # deletion is best effort
                logger.warning("failed to delete secret %s: %s", key, exc)
        return self.detail(service_id)

    def _apply_update(
        self, service: Service, payload: ServiceUpdate, fields: set[str]
    ) -> None:
        if "name" in fields and payload.name is not None:
            service.name = payload.name
        if "description" in fields:
            service.description = (payload.description or "").strip()
        if "category" in fields:
            service.category = (payload.category or "").strip()
        if "tags" in fields:
            service.tags_json = json.dumps(payload.tags or [], ensure_ascii=False)
        for field in ("project_path", "working_directory", "command", "web_url", "health_check_url"):
            if field in fields:
                setattr(service, field, getattr(payload, field))
        if "expected_ports" in fields:
            service.expected_ports_json = json.dumps(payload.expected_ports or [])
        if "auto_start" in fields and payload.auto_start is not None:
            service.auto_start = bool(payload.auto_start)
        if "env" in fields and payload.env is not None:
            service.env_json = json.dumps(payload.env, ensure_ascii=False)
        service.updated_at = utcnow()

    # ------------------------------------------------------------------ delete
    def delete(self, service_id: str) -> None:
        service, runtime = self._load(service_id)
        if runtime.pid is not None:
            state = inspect_process(runtime.pid, runtime.process_create_time)
            if state in (ProcessState.ALIVE, ProcessState.ACCESS_DENIED):
                raise ConflictError(
                    "服务正在运行或状态无法确认，不能直接删除。请先停止服务。"
                )
        if (
            parse_management_mode(service.management_mode) == ManagementMode.MANAGED
            and runtime.pgid is not None
            and runtime.pgid > 1
            and group_has_live_members(runtime.pgid)
        ):
            raise ConflictError(
                "服务主进程已退出，但残留进程组仍在运行。请先停止服务以清理。"
            )
        secret_keys = service.secret_env_keys
        with self.db.session() as session:
            repo = ServiceRepository(session)
            stored = repo.require(service_id)
            stored.is_deleted = True
            stored.updated_at = utcnow()
            repo.delete_runtime(service_id)
            EventRepository(session).add(
                "service.deleted",
                f"服务“{stored.name}”的登记信息已删除（未终止外部进程）。",
                service_id=service_id,
            )
        self._delete_secrets_quietly(service_id, secret_keys)

    def require(self, service_id: str) -> None:
        with self.db.session() as session:
            ServiceRepository(session).require(service_id)

    def registered_processes(self) -> set[tuple[int, float]]:
        """Process identities claimed by non-deleted services (Discovery read model)."""
        with self.db.session() as session:
            return ServiceRepository(session).registered_processes()

    # -------------------------------------------------------------------- views
    def list_items(self) -> list[ServiceListItem]:
        snapshot = self.scanner.latest()
        with self.db.session() as session:
            services = ServiceRepository(session).list_services()
        attribution = attribute_ports(
            services, snapshot.bindings if snapshot is not None else []
        )
        return [
            self._to_list_item(service, attribution.ports_for(service.id))
            for service in services
        ]

    def detail(self, service_id: str) -> ServiceDetail:
        snapshot = self.scanner.latest()
        with self.db.session() as session:
            service = ServiceRepository(session).require(service_id)
        attribution = attribute_ports(
            [service], snapshot.bindings if snapshot is not None else []
        )
        item = self._to_list_item(service, attribution.ports_for(service.id))
        return ServiceDetail(
            **item.model_dump(),
            command=service.command,
            health_check_url=service.health_check_url,
            env=service.env,
            env_keys=sorted(service.env),
            secret_env_keys=sorted(service.secret_env_keys),
            created_at=service.created_at,
            updated_at=service.updated_at,
        )

    def refresh_ports_listing(self) -> PortsResponse:
        """Explicit refresh: scan, then return the shared attribution view."""
        self.scanner.scan()
        return self.ports_listing()

    def ports_listing(self) -> PortsResponse:
        snapshot = self.scanner.snapshot_or_scan()
        with self.db.session() as session:
            services = ServiceRepository(session).list_services()
        attribution = attribute_ports(services, snapshot.bindings)
        bindings = []
        for binding in snapshot.bindings:
            owner = attribution.owner_for(binding)
            bindings.append(
                port_view(
                    binding,
                    service_id=owner[0] if owner else None,
                    service_name=owner[1] if owner else None,
                )
            )
        return PortsResponse(
            bindings=bindings, scanned_at=snapshot.scanned_at, errors=snapshot.errors
        )

    def health_check(self, service_id: str) -> HealthCheckResult:
        with self.db.session() as session:
            service = ServiceRepository(session).require(service_id)
            url = service.health_check_url
        if not url:
            raise ValidationError("该服务未配置健康检查地址。")
        checked_at = utcnow()
        try:
            request = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(request, timeout=3) as response:
                status_code = int(response.status)
                return HealthCheckResult(
                    url=url,
                    ok=200 <= status_code < 400,
                    status_code=status_code,
                    checked_at=checked_at,
                )
        except urllib.error.HTTPError as exc:
            return HealthCheckResult(
                url=url,
                ok=False,
                status_code=int(exc.code),
                error=f"HTTP {exc.code}",
                checked_at=checked_at,
            )
        except Exception as exc:
            return HealthCheckResult(
                url=url, ok=False, error=str(exc), checked_at=checked_at
            )

    # ------------------------------------------------------------------ helpers
    def _load(self, service_id: str) -> tuple[Service, ServiceRuntime]:
        with self.db.session() as session:
            repo = ServiceRepository(session)
            return repo.require(service_id), repo.ensure_runtime(service_id)

    @staticmethod
    def _validate_auto_start(
        mode: str, command: str | None, working_directory: str | None
    ) -> None:
        problem = auto_start_problem(mode, command, working_directory)
        if problem:
            raise ValidationError(problem)

    def _to_list_item(
        self, service: Service, ports: tuple[PortBinding, ...]
    ) -> ServiceListItem:
        runtime = service.runtime
        runtime_schema = runtime_view(runtime)
        status = runtime_schema.status
        ports_view = [
            port_view(binding, service_id=service.id, service_name=service.name)
            for binding in ports
        ]
        metrics = self.monitor.get_service_metrics(service.id)
        if status not in (
            ServiceStatus.RUNNING,
            ServiceStatus.STARTING,
            ServiceStatus.STOPPING,
        ):
            metrics = None
        uptime = (
            seconds_since(runtime.started_at)
            if runtime is not None
            and status == ServiceStatus.RUNNING
            and runtime.started_at
            else None
        )
        return ServiceListItem(
            id=service.id,
            start_configuration_error=inspect_start_config(
                service.command, service.working_directory
            ).problem,
            name=service.name,
            description=service.description,
            category=service.category,
            tags=service.tags,
            management_mode=parse_management_mode(service.management_mode),
            auto_start=service.auto_start,
            web_url=service.web_url,
            expected_ports=service.expected_ports,
            project_path=service.project_path,
            working_directory=service.working_directory,
            runtime=runtime_schema,
            metrics=metrics_view(metrics),
            ports=ports_view,
            uptime_seconds=uptime,
        )

    def _delete_secrets_quietly(self, service_id: str, keys: list[str]) -> None:
        for key in keys:
            try:
                self.keychain.delete_secret(service_id, key)
            except Exception as exc:
                logger.warning("failed to delete keychain entry %s: %s", key, exc)
