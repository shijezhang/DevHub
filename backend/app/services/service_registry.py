from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid

from app.core.database import Database
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.core.time import seconds_since, utcnow
from app.models.service import Service
from app.models.service_runtime import ServiceRuntime
from app.repositories.event_repository import EventRepository
from app.repositories.service_repository import ServiceRepository
from app.schemas.common import HealthCheckResult, ManagementMode, ServiceStatus
from app.schemas.monitoring import (
    PortBindingView,
    PortsResponse,
    ServiceMetricsView,
)
from app.schemas.service import (
    RuntimeView,
    ServiceCreate,
    ServiceDetail,
    ServiceListItem,
    ServiceUpdate,
)
from app.services.keychain_manager import KeychainManager
from app.services.port_scanner import PortBinding, PortScanner
from app.services.process_tree import collect_tree, resolve_process
from app.services.resource_monitor import ResourceMonitor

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
                session.add(ServiceRuntime(service_id=service_id, status="STOPPED"))
                EventRepository(session).add(
                    "service.created",
                    f"服务“{payload.name}”已创建。",
                    service_id=service_id,
                )
        except Exception:
            self._delete_secrets_quietly(service_id, written)
            raise
        return self.detail(service_id)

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

        old_secret_keys: set[str] = set(
            json.loads(service.secret_env_keys_json or "[]")
        )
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
                stored = repo.get(service_id)
                if stored is None:
                    raise NotFoundError("服务不存在或已被删除。")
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
        if runtime.pid is not None and resolve_process(
            runtime.pid, runtime.process_create_time
        ):
            raise ConflictError("服务正在运行，不能直接删除。请先停止服务。")
        secret_keys = json.loads(service.secret_env_keys_json or "[]")
        with self.db.session() as session:
            repo = ServiceRepository(session)
            stored = repo.get(service_id)
            if stored is None:
                raise NotFoundError("服务不存在或已被删除。")
            stored.is_deleted = True
            stored.updated_at = utcnow()
            repo.delete_runtime(service_id)
            EventRepository(session).add(
                "service.deleted",
                f"服务“{stored.name}”的登记信息已删除（未终止外部进程）。",
                service_id=service_id,
            )
        self._delete_secrets_quietly(service_id, secret_keys)

    # -------------------------------------------------------------------- views
    def list_items(self) -> list[ServiceListItem]:
        snapshot = self.scanner.latest()
        with self.db.session() as session:
            services = ServiceRepository(session).list_services()
        return [self._to_list_item(service, snapshot) for service in services]

    def detail(self, service_id: str) -> ServiceDetail:
        snapshot = self.scanner.latest()
        with self.db.session() as session:
            service = ServiceRepository(session).get(service_id)
            if service is None:
                raise NotFoundError("服务不存在或已被删除。")
        item = self._to_list_item(service, snapshot)
        try:
            env = json.loads(service.env_json or "{}")
        except (TypeError, ValueError):
            env = {}
        try:
            secret_keys = json.loads(service.secret_env_keys_json or "[]")
        except (TypeError, ValueError):
            secret_keys = []
        return ServiceDetail(
            **item.model_dump(),
            command=service.command,
            health_check_url=service.health_check_url,
            env=env,
            env_keys=sorted(env.keys()),
            secret_env_keys=sorted(secret_keys),
            created_at=service.created_at,
            updated_at=service.updated_at,
        )

    def ports_listing(self) -> PortsResponse:
        snapshot = self.scanner.latest() or self.scanner.scan()
        with self.db.session() as session:
            services = ServiceRepository(session).list_services()
        attribution: dict[int, tuple[str, str]] = {}
        for service in services:
            runtime = service.runtime
            if runtime is None or runtime.pid is None:
                continue
            for pid in self._service_pids(runtime):
                attribution[pid] = (service.id, service.name)
        bindings: list[PortBindingView] = []
        for binding in snapshot.bindings:
            service_id = None
            service_name = None
            if binding.pid is not None and binding.pid in attribution:
                service_id, service_name = attribution[binding.pid]
            bindings.append(
                self._port_view(binding, service_id=service_id, service_name=service_name)
            )
        return PortsResponse(
            bindings=bindings, scanned_at=snapshot.scanned_at, errors=snapshot.errors
        )

    def health_check(self, service_id: str) -> HealthCheckResult:
        with self.db.session() as session:
            service = ServiceRepository(session).get(service_id)
            if service is None:
                raise NotFoundError("服务不存在或已被删除。")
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
            service = repo.get(service_id)
            if service is None:
                raise NotFoundError("服务不存在或已被删除。")
            runtime = repo.ensure_runtime(service_id)
            return service, runtime

    @staticmethod
    def _validate_auto_start(
        mode: str, command: str | None, working_directory: str | None
    ) -> None:
        if mode != ManagementMode.MANAGED.value:
            raise ValidationError("只有 Managed 服务可以设置自动启动。")
        if not command or not working_directory:
            raise ValidationError("自动启动需要完整的启动命令和工作目录。")
        if not os.path.isdir(working_directory):
            raise ValidationError("工作目录不存在，无法开启自动启动。")
        import shlex

        try:
            if not shlex.split(command):
                raise ValidationError("启动命令为空，无法开启自动启动。")
        except ValueError as exc:
            raise ValidationError(f"启动命令无法解析：{exc}") from exc

    def _to_list_item(self, service: Service, snapshot) -> ServiceListItem:
        runtime = service.runtime
        if runtime is None:
            runtime_view = RuntimeView(status=ServiceStatus.STOPPED)
        else:
            runtime_view = RuntimeView(
                status=ServiceStatus(runtime.status),
                pid=runtime.pid,
                process_create_time=runtime.process_create_time,
                pgid=runtime.pgid,
                process_uid=runtime.process_uid,
                started_at=runtime.started_at,
                last_exit_code=runtime.last_exit_code,
                last_error=runtime.last_error,
                last_seen_at=runtime.last_seen_at,
            )
        ports = (
            self._ports_for(runtime, snapshot, service.name)
            if runtime is not None
            else []
        )
        metrics = self.monitor.get_service_metrics(service.id)
        metrics_view = None
        if runtime is not None and runtime.status not in (
            "RUNNING",
            "STARTING",
            "STOPPING",
        ):
            metrics = None
        if metrics is not None:
            metrics_view = ServiceMetricsView(
                cpu_percent=metrics.cpu_percent,
                memory_rss_bytes=metrics.memory_rss_bytes,
                process_count=metrics.process_count,
                connection_count=metrics.connection_count,
                connections_limited=metrics.connections_limited,
                sampled_at=metrics.sampled_at,
            )
        uptime = (
            seconds_since(runtime.started_at)
            if runtime is not None and runtime.status == "RUNNING" and runtime.started_at
            else None
        )
        try:
            tags = json.loads(service.tags_json or "[]")
            expected_ports = json.loads(service.expected_ports_json or "[]")
        except (TypeError, ValueError):
            tags = []
            expected_ports = []
        return ServiceListItem(
            id=service.id,
            start_configuration_error=self._start_config_error(service),
            name=service.name,
            description=service.description,
            category=service.category,
            tags=tags,
            management_mode=ManagementMode(service.management_mode),
            auto_start=service.auto_start,
            web_url=service.web_url,
            expected_ports=expected_ports,
            project_path=service.project_path,
            working_directory=service.working_directory,
            runtime=runtime_view,
            metrics=metrics_view,
            ports=ports,
            uptime_seconds=uptime,
        )

    @staticmethod
    def _start_config_error(service: Service) -> str | None:
        import shlex

        if not service.command or not service.command.strip():
            return "未配置启动命令，无法启动"
        if not service.working_directory:
            return "未配置工作目录，无法启动"
        if not os.path.isdir(service.working_directory):
            return "工作目录不存在，无法启动"
        try:
            argv = shlex.split(service.command)
        except ValueError as exc:
            return f"启动命令无法解析：{exc}"
        if not argv:
            return "启动命令为空，无法启动"
        return None

    def _ports_for(
        self, runtime: ServiceRuntime, snapshot, service_name: str
    ) -> list[PortBindingView]:
        if snapshot is None or runtime.pid is None:
            return []
        service_pids = self._service_pids(runtime)
        if not service_pids:
            return []
        result: list[PortBindingView] = []
        for binding in snapshot.bindings:
            if binding.pid not in service_pids or binding.is_devhub:
                continue
            result.append(
                self._port_view(
                    binding, service_id=runtime.service_id, service_name=service_name
                )
            )
        return result

    @staticmethod
    def _service_pids(runtime: ServiceRuntime) -> set[int]:
        """All visible process IDs in the service's process tree."""
        if runtime.pid is None:
            return set()
        main = resolve_process(runtime.pid, runtime.process_create_time)
        if main is None:
            return set()
        return {record.pid for record in collect_tree(main)}

    @staticmethod
    def _port_view(
        binding: PortBinding,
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

    def _delete_secrets_quietly(self, service_id: str, keys: list[str]) -> None:
        for key in keys:
            try:
                self.keychain.delete_secret(service_id, key)
            except Exception as exc:
                logger.warning("failed to delete keychain entry %s: %s", key, exc)
