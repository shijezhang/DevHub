from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

import psutil

from app.core.database import Database
from app.core.errors import (
    ConflictError,
    ProcessIdentityError,
    ProcessOperationError,
    SecretStoreError,
    ValidationError,
)
from app.core.logging import get_logger
from app.core.time import utcnow
from app.domain import (
    ACTIVE_SERVICE_STATUSES,
    ManagementMode,
    ServiceStatus,
    parse_management_mode,
    parse_service_status,
)
from app.models.service import Service
from app.models.service_runtime import ServiceRuntime
from app.repositories.event_repository import EventRepository
from app.repositories.service_repository import ServiceRepository
from app.schemas.monitoring import ActionResult, ProcessNode
from app.services.keychain_manager import KeychainManager
from app.services.log_manager import LogManager
from app.services.port_attribution import ports_by_pid
from app.services.port_scanner import PortScanner
from app.services.process_tree import (
    ProcessState,
    collect_tree,
    command_fingerprint,
    get_process,
    group_has_live_members,
    identity_matches,
    inspect_process,
    process_uid,
    resolve_process,
)
from app.services.resource_monitor import ResourceMonitor, ServiceTarget
from app.services.service_views import process_nodes
from app.services.settings_service import AppSettingsService
from app.services.start_config import inspect_start_config

logger = get_logger("devhub.supervisor")

TERM_TIMEOUT_SECONDS = 5.0
KILL_TIMEOUT_SECONDS = 1.5
START_SETTLE_SECONDS = 0.35


@dataclass
class OperationOutcome:
    service_id: str
    status: str
    message: str
    still_running: bool = False

    def to_view(self) -> ActionResult:
        return ActionResult(
            service_id=self.service_id,
            status=self.status,
            message=self.message,
            still_running=self.still_running,
        )


@dataclass
class StatusChange:
    service_id: str
    service_name: str
    status: str
    message: str | None = None


class ProcessSupervisor:
    def __init__(
        self,
        db: Database,
        settings_service: AppSettingsService,
        scanner: PortScanner,
        log_manager: LogManager,
        keychain: KeychainManager,
        monitor: ResourceMonitor,
    ):
        self.db = db
        self.settings_service = settings_service
        self.scanner = scanner
        self.log_manager = log_manager
        self.keychain = keychain
        self.monitor = monitor
        self._lock = threading.RLock()
        self._busy: dict[str, str] = {}
        self._processes: dict[str, subprocess.Popen[bytes]] = {}

    # ------------------------------------------------------------- operations
    def start(self, service_id: str) -> OperationOutcome:
        with self._operation(service_id, "start"):
            return self._start(service_id)

    def stop(
        self, service_id: str, confirm: bool = False, force: bool = False
    ) -> OperationOutcome:
        with self._operation(service_id, "stop"):
            return self._stop(service_id, confirm=confirm, force=force)

    def restart(self, service_id: str, confirm: bool = False) -> OperationOutcome:
        with self._operation(service_id, "restart"):
            service, runtime = self._load(service_id)
            config = inspect_start_config(service.command, service.working_directory)
            if (
                parse_management_mode(service.management_mode)
                == ManagementMode.ADOPTED
                and not config.ok
            ):
                raise ConflictError(
                    "该外部服务没有完整的启动配置，无法重启；请先在配置中补充启动命令和工作目录。"
                )
            outcome = self._stop(service_id, confirm=confirm, force=False)
            if outcome.still_running:
                return outcome
            return self._start(service_id)

    def startup_recovery(self) -> list[StatusChange]:
        changes: list[StatusChange] = []
        with self.db.session() as session:
            repo = ServiceRepository(session)
            events = EventRepository(session)
            for service in repo.list_services():
                runtime = repo.ensure_runtime(service.id)
                if runtime.pid is None:
                    if parse_service_status(runtime.status) in ACTIVE_SERVICE_STATUSES:
                        runtime.status = ServiceStatus.STOPPED.value
                        runtime.last_seen_at = utcnow()
                        changes.append(
                            StatusChange(
                                service.id,
                                service.name,
                                ServiceStatus.STOPPED.value,
                                None,
                            )
                        )
                    continue
                state = inspect_process(
                    runtime.pid, runtime.process_create_time
                )
                if state is ProcessState.ALIVE:
                    if parse_service_status(runtime.status) != ServiceStatus.RUNNING:
                        runtime.status = ServiceStatus.RUNNING.value
                        runtime.last_seen_at = utcnow()
                        changes.append(
                            StatusChange(
                                service.id,
                                service.name,
                                ServiceStatus.RUNNING.value,
                                None,
                            )
                        )
                elif state is ProcessState.ACCESS_DENIED:
                    runtime.status = ServiceStatus.UNKNOWN.value
                    runtime.last_error = (
                        "无法读取进程身份（权限不足），无法确认服务状态。"
                    )
                    runtime.last_seen_at = utcnow()
                    changes.append(
                        StatusChange(
                            service.id,
                            service.name,
                            ServiceStatus.UNKNOWN.value,
                            runtime.last_error,
                        )
                    )
                else:
                    exit_code = None
                    popen = self._processes.pop(service.id, None)
                    if popen is not None:
                        exit_code = popen.poll()
                    runtime.status = ServiceStatus.STOPPED.value
                    runtime.last_exit_code = exit_code
                    runtime.last_error = "DevHub 重启时未找到之前的运行进程。"
                    runtime.last_seen_at = utcnow()
                    self._clear_identity(runtime)
                    events.add(
                        "service.recovered_missing",
                        "DevHub 重启后未找到该服务之前的进程，已标记为已停止。",
                        service_id=service.id,
                    )
                    changes.append(
                        StatusChange(
                            service.id,
                            service.name,
                            ServiceStatus.STOPPED.value,
                            None,
                        )
                    )
        changes.extend(self._auto_start_services())
        return changes

    def _auto_start_services(self) -> list[StatusChange]:
        changes: list[StatusChange] = []
        with self.db.session() as session:
            repo = ServiceRepository(session)
            candidates = [
                service
                for service in repo.list_services()
                if service.auto_start
                and parse_management_mode(service.management_mode)
                == ManagementMode.MANAGED
            ]
            candidate_ids = [service.id for service in candidates]

        for service_id in candidate_ids:
            try:
                service, runtime = self._load(service_id)
                if (
                    not service.auto_start
                    or parse_management_mode(service.management_mode)
                    != ManagementMode.MANAGED
                ):
                    continue
                if runtime.pid is not None and inspect_process(
                    runtime.pid, runtime.process_create_time
                ) in (ProcessState.ALIVE, ProcessState.ACCESS_DENIED):
                    continue
                if self._has_residual_group(service, runtime):
                    continue
                if not inspect_start_config(
                    service.command, service.working_directory
                ).ok:
                    continue
                outcome = self.start(service_id)
                changes.append(
                    StatusChange(service_id, service.name, outcome.status, "auto_start")
                )
            except Exception as exc:
                logger.warning("auto-start failed for %s: %s", service_id, exc)
                with self.db.session() as session:
                    EventRepository(session).add(
                        "service.auto_start_failed",
                        f"自动启动失败：{exc}",
                        service_id=service_id,
                    )
                changes.append(
                    StatusChange(service_id, "", ServiceStatus.ERROR.value, str(exc))
                )
        return changes

    # ------------------------------------------------------------ reconciliation
    def reconcile(self) -> list[StatusChange]:
        changes: list[StatusChange] = []
        with self._lock:
            busy = set(self._busy)
        with self.db.session() as session:
            repo = ServiceRepository(session)
            events = EventRepository(session)
            for service in repo.list_services():
                runtime = repo.ensure_runtime(service.id)
                if service.id in busy or runtime.pid is None:
                    continue
                now = utcnow()
                state = inspect_process(
                    runtime.pid, runtime.process_create_time
                )
                if state is ProcessState.ALIVE:
                    runtime.last_seen_at = now
                    if parse_service_status(runtime.status) == ServiceStatus.UNKNOWN:
                        runtime.status = ServiceStatus.RUNNING.value
                        runtime.last_error = None
                        changes.append(
                            StatusChange(
                                service.id,
                                service.name,
                                ServiceStatus.RUNNING.value,
                                None,
                            )
                        )
                    continue

                if state is ProcessState.ACCESS_DENIED:
                    message = (
                        "无法读取进程身份（权限不足），无法确认服务状态。"
                    )
                    previous = parse_service_status(runtime.status)
                    previous_error = runtime.last_error
                    runtime.status = ServiceStatus.UNKNOWN.value
                    runtime.last_error = message
                    runtime.last_seen_at = now
                    if previous != ServiceStatus.UNKNOWN or previous_error != message:
                        events.add(
                            "service.identity_unverified",
                            message,
                            service_id=service.id,
                            metadata={"pid": runtime.pid},
                        )
                        changes.append(
                            StatusChange(
                                service.id,
                                service.name,
                                ServiceStatus.UNKNOWN.value,
                                message,
                            )
                        )
                    continue

                if state is ProcessState.GONE and self._has_residual_group(
                    service, runtime
                ):
                    message = (
                        "主进程已退出，但服务进程组仍有残留成员；"
                        "请执行停止以清理。"
                    )
                    previous = parse_service_status(runtime.status)
                    previous_error = runtime.last_error
                    runtime.status = ServiceStatus.ERROR.value
                    runtime.last_error = message
                    runtime.last_seen_at = now
                    if previous != ServiceStatus.ERROR or previous_error != message:
                        events.add(
                            "service.group_residual",
                            message,
                            service_id=service.id,
                            metadata={"pgid": runtime.pgid},
                        )
                        changes.append(
                            StatusChange(
                                service.id,
                                service.name,
                                ServiceStatus.ERROR.value,
                                message,
                            )
                        )
                    continue

                exit_code: int | None = None
                popen = self._processes.pop(service.id, None)
                if popen is not None:
                    exit_code = popen.poll()

                if parse_service_status(runtime.status) == ServiceStatus.STOPPING:
                    runtime.status = ServiceStatus.STOPPED.value
                    runtime.last_seen_at = now
                    self._clear_identity(runtime)
                    changes.append(
                        StatusChange(
                            service.id,
                            service.name,
                            ServiceStatus.STOPPED.value,
                            None,
                        )
                    )
                    continue

                if parse_service_status(runtime.status) == ServiceStatus.STOPPED:
                    self._clear_identity(runtime)
                    continue

                if state is ProcessState.IDENTITY_CHANGED:
                    expected_create_time = runtime.process_create_time
                    runtime.status = ServiceStatus.STOPPED.value
                    runtime.last_error = (
                        "PID 已被系统复用或进程已被替换，已清除旧的运行记录。"
                    )
                    runtime.last_exit_code = exit_code
                    runtime.last_seen_at = now
                    self._clear_identity(runtime)
                    events.add(
                        "service.identity_lost",
                        "检测到 PID 身份不匹配，DevHub 拒绝把该进程视为服务进程。",
                        service_id=service.id,
                        metadata={"expected_create_time": expected_create_time},
                    )
                    changes.append(
                        StatusChange(
                            service.id,
                            service.name,
                            ServiceStatus.STOPPED.value,
                            None,
                        )
                    )
                    continue

                failed = exit_code not in (None, 0)
                runtime.status = (
                    ServiceStatus.ERROR.value
                    if failed
                    else ServiceStatus.STOPPED.value
                )
                runtime.last_exit_code = exit_code
                if failed:
                    runtime.last_error = f"服务进程已退出（退出码 {exit_code}）。"
                    events.add(
                        "service.crashed",
                        runtime.last_error,
                        service_id=service.id,
                        metadata={"exit_code": exit_code},
                    )
                else:
                    runtime.last_error = "服务进程已退出。"
                    events.add(
                        "service.exited",
                        "服务进程已退出。",
                        service_id=service.id,
                        metadata={"exit_code": exit_code},
                    )
                runtime.last_seen_at = now
                self._clear_identity(runtime)
                changes.append(
                    StatusChange(service.id, service.name, runtime.status, None)
                )
        return changes

    def monitor_targets(self) -> list[ServiceTarget]:
        targets: list[ServiceTarget] = []
        with self.db.session() as session:
            for service in ServiceRepository(session).list_services():
                runtime = service.runtime
                if runtime is None or runtime.pid is None:
                    continue
                targets.append(
                    ServiceTarget(
                        service_id=service.id,
                        pid=runtime.pid,
                        process_create_time=runtime.process_create_time,
                        status=runtime.status,
                    )
                )
        return targets

    def processes_for(self, service_id: str) -> list[ProcessNode]:
        _service, runtime = self._load(service_id)
        if runtime.pid is None:
            return []
        main = resolve_process(runtime.pid, runtime.process_create_time)
        if main is None:
            return []
        records = collect_tree(main)
        metrics = self.monitor.get_service_metrics(service_id)
        snapshot = self.scanner.latest()
        return process_nodes(
            records,
            metrics,
            ports_by_pid(snapshot.bindings if snapshot is not None else []),
        )

    # ------------------------------------------------------------------ start
    def _start(self, service_id: str) -> OperationOutcome:
        service, runtime = self._load(service_id)

        config = inspect_start_config(service.command, service.working_directory)
        if not config.ok:
            raise ValidationError(config.problem)
        argv = list(config.argv)

        if runtime.pid is not None:
            state = inspect_process(runtime.pid, runtime.process_create_time)
            if state is ProcessState.ACCESS_DENIED:
                raise ConflictError(
                    "服务进程状态无法确认（权限不足），请刷新状态后重试。"
                )
            if state is ProcessState.ALIVE:
                raise ConflictError("服务当前已在运行，请刷新状态后重试。")
        if self._has_residual_group(service, runtime):
            raise ConflictError(
                "服务主进程已退出，但残留进程组仍在运行；请先执行停止以清理。"
            )

        self._check_expected_port_conflicts(service)

        env = self._build_environment(service)
        general = self.settings_service.get()
        pump = self.log_manager.start_log_pump(
            service.id, general.log_max_bytes, general.log_backup_count
        )

        popen: subprocess.Popen[bytes] | None = None
        try:
            try:
                popen = subprocess.Popen(
                    argv,
                    cwd=service.working_directory,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=pump.stdin,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                    close_fds=True,
                )
            finally:
                if pump.stdin is not None:
                    try:
                        pump.stdin.close()
                    except OSError:
                        pass
        except FileNotFoundError as exc:
            self._terminate_pump(pump)
            message = f"找不到启动命令对应的可执行文件：{argv[0]}"
            self._mark_start_failed(service_id, message)
            raise ProcessOperationError(message) from exc
        except PermissionError as exc:
            self._terminate_pump(pump)
            message = f"没有权限执行启动命令：{argv[0]}"
            self._mark_start_failed(service_id, message)
            raise ProcessOperationError(message) from exc
        except Exception as exc:
            self._terminate_pump(pump)
            message = f"启动进程失败：{exc}"
            self._mark_start_failed(service_id, message)
            raise ProcessOperationError(message) from exc

        threading.Thread(target=pump.wait, daemon=True).start()
        assert popen is not None

        time.sleep(START_SETTLE_SECONDS)
        early_exit = popen.poll()
        if early_exit is not None:
            tail = self.log_manager.tail(service_id, 5)
            detail = tail[-1] if tail else "无日志输出"
            message = f"服务启动后立即退出（退出码 {early_exit}）：{detail}"
            self._mark_start_failed(service_id, message, exit_code=early_exit)
            raise ProcessOperationError(message)

        create_time: float | None = None
        uid: int | None = None
        fingerprint = " ".join(argv)
        for _ in range(10):
            try:
                proc = psutil.Process(popen.pid)
                create_time = proc.create_time()
                uid = process_uid(proc)
                fingerprint = command_fingerprint(proc.cmdline()) or fingerprint
                break
            except (psutil.NoSuchProcess, psutil.ZombieProcess):
                time.sleep(0.05)
            except psutil.AccessDenied:
                break

        if create_time is None:
            message = "无法读取新进程身份信息，已终止该进程以避免产生不可管理实例。"
            self._terminate_untracked(popen)
            self._mark_start_failed(service_id, message)
            raise ProcessOperationError(message)

        try:
            pgid = os.getpgid(popen.pid)
        except ProcessLookupError:
            pgid = None
        if pgid is None or pgid != popen.pid:
            message = "无法确认独立进程组，已终止该进程以避免误杀其他进程。"
            self._terminate_untracked(popen)
            self._mark_start_failed(service_id, message)
            raise ProcessOperationError(message)

        started_at = utcnow()
        try:
            with self.db.session() as session:
                repo = ServiceRepository(session)
                stored = repo.require(service_id)
                runtime = repo.ensure_runtime(service_id)
                runtime.status = ServiceStatus.RUNNING.value
                runtime.pid = popen.pid
                runtime.process_create_time = create_time
                runtime.pgid = pgid
                runtime.process_uid = uid if uid is not None else os.getuid()
                runtime.command_fingerprint = fingerprint
                runtime.started_at = started_at
                runtime.last_exit_code = None
                runtime.last_error = None
                runtime.last_seen_at = started_at
                if (
                    parse_management_mode(stored.management_mode)
                    == ManagementMode.ADOPTED
                ):
                    stored.management_mode = ManagementMode.MANAGED.value
                EventRepository(session).add(
                    "service.started",
                    f"服务已启动，PID {popen.pid}。",
                    service_id=service_id,
                    metadata={"pid": popen.pid, "command": service.command},
                )
        except Exception:
            self._terminate_untracked(popen)
            raise

        with self._lock:
            self._processes[service_id] = popen
        return OperationOutcome(
            service_id=service_id,
            status=ServiceStatus.RUNNING.value,
            message=f"服务已启动，PID {popen.pid}。",
        )

    # ------------------------------------------------------------------- stop
    def _stop(
        self, service_id: str, confirm: bool = False, force: bool = False
    ) -> OperationOutcome:
        service, runtime = self._load(service_id)
        if runtime.pid is None:
            self._set_status(service_id, ServiceStatus.STOPPED.value, last_error=None)
            return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "服务当前未运行。")

        state = inspect_process(runtime.pid, runtime.process_create_time)
        if state is ProcessState.ACCESS_DENIED:
            message = "无法读取目标进程身份（权限不足），已拒绝终止操作。请刷新状态。"
            self._set_status(
                service_id, ServiceStatus.UNKNOWN.value, last_error=message
            )
            raise ProcessIdentityError(message)

        proc = get_process(runtime.pid)
        if proc is None:
            residual = self._stop_residual_group(service, runtime)
            if residual is not None:
                return residual
            self._finalize_stopped(service_id, "进程已退出，状态已更新。")
            return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "进程已退出，状态已更新。")

        self._validate_identity(service, runtime, proc)

        adopted = parse_management_mode(service.management_mode) == ManagementMode.ADOPTED
        if adopted and not confirm:
            raise ValidationError("停止外部认领的进程需要二次确认。")

        pgid: int | None = runtime.pgid
        if not adopted:
            if pgid is None or pgid <= 1:
                raise ProcessIdentityError(
                    "缺少可信的进程组记录，已拒绝终止操作。请刷新状态。"
                )
            try:
                actual_pgid = os.getpgid(runtime.pid)
            except ProcessLookupError:
                self._finalize_stopped(service_id, "进程已退出，状态已更新。")
                return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "进程已退出，状态已更新。")
            except PermissionError as exc:
                raise ProcessIdentityError(
                    "没有权限读取目标进程组信息，已拒绝终止操作。"
                ) from exc
            if actual_pgid != pgid:
                raise ProcessIdentityError(
                    "进程组身份校验失败，已拒绝终止操作。请刷新状态。"
                )

        self._set_status(service_id, ServiceStatus.STOPPING.value, last_error=None)

        if adopted:
            assert runtime.pid is not None
            if force:
                # The user already confirmed once and waited out the SIGTERM
                # timeout; a second confirmation escalates directly to SIGKILL.
                current = get_process(runtime.pid)
                if current is None:
                    self._finalize_stopped(service_id, "外部进程已退出。")
                    return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "外部进程已退出。")
                self._validate_identity(service, runtime, current)
                try:
                    os.kill(runtime.pid, signal.SIGKILL)
                except ProcessLookupError:
                    self._finalize_stopped(service_id, "外部进程已退出。")
                    return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "外部进程已退出。")
                except PermissionError as exc:
                    self._set_status(
                        service_id,
                        ServiceStatus.RUNNING.value,
                        last_error="没有权限向外部进程发送 SIGKILL。",
                    )
                    raise ProcessIdentityError(
                        "没有权限向目标进程发送 SIGKILL，已拒绝操作。"
                    ) from exc
                gone = self._wait_process_gone(
                    runtime.pid, runtime.process_create_time, KILL_TIMEOUT_SECONDS
                )
                if gone:
                    self._finalize_stopped(
                        service_id,
                        "外部进程已被强制终止。",
                        event_type="service.force_stopped",
                    )
                    return OperationOutcome(
                        service_id, ServiceStatus.STOPPED.value, "外部进程已被强制终止。"
                    )
                self._set_status(
                    service_id, ServiceStatus.RUNNING.value, last_error="强制终止后进程仍在运行。"
                )
                self._record_event(
                    service_id,
                    "service.force_stop_failed",
                    "强制终止后进程仍在运行。",
                )
                return OperationOutcome(
                    service_id,
                    ServiceStatus.RUNNING.value,
                    "强制终止后进程仍在运行，请手动检查。",
                    still_running=True,
                )

            try:
                os.kill(runtime.pid, signal.SIGTERM)
            except ProcessLookupError:
                self._finalize_stopped(service_id, "进程已退出，状态已更新。")
                return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "进程已退出，状态已更新。")
            except PermissionError as exc:
                self._set_status(
                    service_id,
                    ServiceStatus.RUNNING.value,
                    last_error="没有权限向外部进程发送 SIGTERM。",
                )
                raise ProcessIdentityError(
                    "没有权限向目标进程发送 SIGTERM，已拒绝操作。"
                ) from exc
            exited = self._wait_process_gone(
                runtime.pid, runtime.process_create_time, TERM_TIMEOUT_SECONDS
            )
            if exited:
                self._finalize_stopped(
                    service_id, "外部进程已终止。", event_type="service.stopped"
                )
                return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "外部进程已终止。")

            self._set_status(
                service_id,
                ServiceStatus.RUNNING.value,
                last_error="已发送 SIGTERM，但进程在 5 秒内未退出。可选择强制终止。",
            )
            self._record_event(
                service_id,
                "service.stop_timeout",
                "已向外部进程发送 SIGTERM，但进程仍在运行。",
            )
            return OperationOutcome(
                service_id,
                ServiceStatus.RUNNING.value,
                "已发送 SIGTERM，但进程仍在运行；可再次确认后强制终止。",
                still_running=True,
            )

        # Managed service: terminate the dedicated process group.
        assert pgid is not None and runtime.pid is not None
        try:
            os.killpg(pgid, signal.SIGTERM)
        except ProcessLookupError:
            self._finalize_stopped(service_id, "进程组已退出，状态已更新。")
            return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "进程组已退出，状态已更新。")
        except PermissionError as exc:
            self._set_status(
                service_id,
                ServiceStatus.RUNNING.value,
                last_error="没有权限向目标进程组发送 SIGTERM。",
            )
            raise ProcessIdentityError(
                "没有权限向目标进程组发送信号，已拒绝终止操作。"
            ) from exc

        exited = self._wait_group_terminated(
            service_id,
            runtime.pid,
            runtime.process_create_time,
            pgid,
            TERM_TIMEOUT_SECONDS,
        )
        if exited:
            self._finalize_stopped(
                service_id, "服务进程组已终止。", event_type="service.stopped"
            )
            return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "服务进程组已终止。")

        # Re-validate before escalating to SIGKILL.
        main_proc = get_process(runtime.pid)
        if main_proc is not None:
            self._validate_identity(service, runtime, main_proc)
            try:
                if os.getpgid(runtime.pid) != pgid:
                    raise ProcessIdentityError(
                        "升级终止前进程组身份校验失败，已拒绝操作。"
                    )
            except ProcessLookupError:
                self._finalize_stopped(service_id, "进程组已退出。")
                return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "进程组已退出。")
            except PermissionError as exc:
                self._set_status(
                    service_id,
                    ServiceStatus.ERROR.value,
                    last_error="升级终止前无权限读取进程组信息。",
                )
                raise ProcessIdentityError(
                    "升级终止前无权限读取进程组信息，已拒绝操作。"
                ) from exc

        if not self._group_has_live_members(pgid):
            self._finalize_stopped(service_id, "进程组已退出。")
            return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "进程组已退出。")

        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            self._finalize_stopped(service_id, "进程组已退出。")
            return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "进程组已退出。")
        except PermissionError as exc:
            if not self._group_has_live_members(pgid):
                self._finalize_stopped(service_id, "进程组已退出。")
                return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "进程组已退出。")
            self._set_status(
                service_id,
                ServiceStatus.ERROR.value,
                last_error="没有权限向目标进程组发送 SIGKILL。",
            )
            raise ProcessIdentityError(
                "没有权限向目标进程组发送 SIGKILL，已拒绝终止操作。"
            ) from exc

        exited = self._wait_group_terminated(
            service_id,
            runtime.pid,
            runtime.process_create_time,
            pgid,
            KILL_TIMEOUT_SECONDS,
        )
        if exited:
            self._finalize_stopped(
                service_id, "服务进程组已被强制终止。", event_type="service.stopped"
            )
            return OperationOutcome(service_id, ServiceStatus.STOPPED.value, "服务进程组已被强制终止。")

        self._set_status(
            service_id, ServiceStatus.ERROR.value, last_error="进程组未能完全终止，请检查系统状态。"
        )
        self._record_event(
            service_id, "service.stop_failed", "SIGKILL 后进程组仍未完全退出。"
        )
        return OperationOutcome(
            service_id,
            ServiceStatus.ERROR.value,
            "进程组未能完全终止，请检查系统状态。",
            still_running=True,
        )

    # ---------------------------------------------------------------- helpers
    def _stop_residual_group(
        self, service: Service, runtime: ServiceRuntime
    ) -> OperationOutcome | None:
        """Clean a managed service's process group after its leader exited.

        The recorded PGID remains the group identity: while live members exist
        the kernel cannot reuse that ID.  Adopted services never enter this path
        because DevHub does not own their process group.
        """
        if parse_management_mode(service.management_mode) != ManagementMode.MANAGED:
            return None
        if not self._has_residual_group(service, runtime):
            return None
        pgid = runtime.pgid
        assert pgid is not None
        service_id = service.id
        if pgid <= 1:
            return None

        self._set_status(service_id, ServiceStatus.STOPPING.value, last_error=None)
        try:
            os.killpg(pgid, signal.SIGTERM)
        except ProcessLookupError:
            self._finalize_stopped(service_id, "残留进程组已退出。")
            return OperationOutcome(
                service_id, ServiceStatus.STOPPED.value, "残留进程组已退出。"
            )
        except PermissionError as exc:
            self._set_status(
                service_id,
                ServiceStatus.ERROR.value,
                last_error="没有权限终止主进程退出后的残留进程组。",
            )
            raise ProcessIdentityError(
                "没有权限终止残留进程组，已拒绝操作。请手动检查。"
            ) from exc

        if self._wait_group_gone(pgid, TERM_TIMEOUT_SECONDS):
            self._finalize_stopped(
                service_id,
                "主进程已退出，残留进程组已终止。",
                event_type="service.group_stopped",
            )
            return OperationOutcome(
                service_id, ServiceStatus.STOPPED.value, "主进程已退出，残留进程组已终止。"
            )

        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            self._finalize_stopped(service_id, "残留进程组已退出。")
            return OperationOutcome(
                service_id, ServiceStatus.STOPPED.value, "残留进程组已退出。"
            )
        except PermissionError as exc:
            self._set_status(
                service_id,
                ServiceStatus.ERROR.value,
                last_error="没有权限强制终止残留进程组。",
            )
            raise ProcessIdentityError(
                "没有权限强制终止残留进程组，已拒绝操作。请手动检查。"
            ) from exc

        if self._wait_group_gone(pgid, KILL_TIMEOUT_SECONDS):
            self._finalize_stopped(
                service_id,
                "主进程已退出，残留进程组已被强制终止。",
                event_type="service.group_stopped",
            )
            return OperationOutcome(
                service_id,
                ServiceStatus.STOPPED.value,
                "主进程已退出，残留进程组已被强制终止。",
            )

        message = "主进程已退出，但残留进程组未能完全终止，请检查系统状态。"
        self._set_status(service_id, ServiceStatus.ERROR.value, last_error=message)
        self._record_event(service_id, "service.group_stop_failed", message)
        return OperationOutcome(
            service_id, ServiceStatus.ERROR.value, message, still_running=True
        )

    def _has_residual_group(
        self, service: Service, runtime: ServiceRuntime
    ) -> bool:
        if parse_management_mode(service.management_mode) != ManagementMode.MANAGED:
            return False
        pgid = runtime.pgid
        if pgid is None or pgid <= 1:
            return False
        return self._group_has_live_members(pgid)

    def _wait_group_gone(self, pgid: int, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self._group_has_live_members(pgid):
                return True
            time.sleep(0.1)
        return not self._group_has_live_members(pgid)

    def _load(self, service_id: str) -> tuple[Service, ServiceRuntime]:
        with self.db.session() as session:
            repo = ServiceRepository(session)
            return repo.require(service_id), repo.ensure_runtime(service_id)

    @contextmanager
    def _operation(self, service_id: str, name: str) -> Iterator[None]:
        with self._lock:
            if service_id in self._busy:
                raise ConflictError("该服务有正在进行的操作，请稍后重试。")
            self._busy[service_id] = name
        try:
            yield
        finally:
            with self._lock:
                self._busy.pop(service_id, None)

    def _check_expected_port_conflicts(self, service: Service) -> None:
        expected_ports = service.expected_ports
        if not expected_ports:
            return
        snapshot = self.scanner.snapshot_or_scan()
        for port in expected_ports:
            for binding in snapshot.bindings:
                if binding.port != port:
                    continue
                owner = binding.process_name or "未知进程"
                pid_text = str(binding.pid) if binding.pid is not None else "未知 PID"
                raise ConflictError(
                    f"预期端口 {port} 已被占用（{owner}，PID {pid_text}）。"
                    "DevHub 不会自动终止占用端口的进程。"
                )

    def _build_environment(self, service: Service) -> dict[str, str]:
        env = dict(os.environ)
        for key, value in service.env.items():
            env[str(key)] = str(value)
        for key in service.secret_env_keys:
            value = self.keychain.get_secret(service.id, key)
            if value is None:
                raise SecretStoreError(
                    f"敏感环境变量 {key} 在 macOS Keychain 中没有值，无法启动服务。"
                )
            env[key] = value
        return env

    def _validate_identity(
        self, service: Service, runtime: ServiceRuntime, proc: psutil.Process
    ) -> None:
        if runtime.pid is None or not identity_matches(
            proc, runtime.process_create_time
        ):
            raise ProcessIdentityError(
                "PID 或进程创建时间不匹配，已拒绝终止操作。请刷新状态后重试。"
            )
        uid = process_uid(proc)
        if uid is not None and uid != os.getuid():
            raise ProcessIdentityError(
                "目标进程不属于当前用户，DevHub 拒绝操作。"
            )
        if runtime.process_uid is not None and uid is not None and uid != runtime.process_uid:
            raise ProcessIdentityError(
                "进程 UID 与登记信息不一致，已拒绝终止操作。请刷新状态。"
            )
        if (
            parse_management_mode(service.management_mode) == ManagementMode.ADOPTED
            and runtime.command_fingerprint
        ):
            try:
                current = command_fingerprint(proc.cmdline())
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                current = None
            if current is not None and current != runtime.command_fingerprint:
                raise ProcessIdentityError(
                    "进程命令行与认领时不一致，已拒绝终止操作。请刷新状态。"
                )

    def _set_status(
        self, service_id: str, status: str, last_error: str | None = None
    ) -> None:
        with self.db.session() as session:
            repo = ServiceRepository(session)
            runtime = repo.ensure_runtime(service_id)
            runtime.status = status
            runtime.last_error = last_error
            runtime.last_seen_at = utcnow()

    def _finalize_stopped(
        self,
        service_id: str,
        message: str,
        event_type: str | None = "service.stopped",
    ) -> None:
        with self.db.session() as session:
            repo = ServiceRepository(session)
            runtime = repo.ensure_runtime(service_id)
            popen = self._processes.pop(service_id, None)
            exit_code = popen.poll() if popen is not None else runtime.last_exit_code
            runtime.status = ServiceStatus.STOPPED.value
            runtime.last_exit_code = exit_code
            runtime.last_error = None
            runtime.last_seen_at = utcnow()
            self._clear_identity(runtime)
            if event_type:
                EventRepository(session).add(
                    event_type, message, service_id=service_id
                )

    def _mark_start_failed(
        self, service_id: str, message: str, exit_code: int | None = None
    ) -> None:
        with self.db.session() as session:
            repo = ServiceRepository(session)
            runtime = repo.ensure_runtime(service_id)
            runtime.status = ServiceStatus.ERROR.value
            runtime.last_error = message
            runtime.last_exit_code = exit_code
            runtime.last_seen_at = utcnow()
            self._clear_identity(runtime)
            EventRepository(session).add(
                "service.start_failed",
                message,
                service_id=service_id,
                metadata={"exit_code": exit_code},
            )

    def _record_event(self, service_id: str, event_type: str, message: str) -> None:
        with self.db.session() as session:
            EventRepository(session).add(event_type, message, service_id=service_id)

    @staticmethod
    def _clear_identity(runtime: ServiceRuntime) -> None:
        runtime.pid = None
        runtime.process_create_time = None
        runtime.pgid = None
        runtime.process_uid = None
        runtime.command_fingerprint = None

    @staticmethod
    def _group_has_live_members(pgid: int) -> bool:
        return group_has_live_members(pgid)

    def _wait_process_gone(
        self, pid: int, create_time: float | None, timeout: float
    ) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            proc = get_process(pid)
            if proc is None or not identity_matches(proc, create_time):
                popen = None
                with self._lock:
                    for candidate in self._processes.values():
                        if candidate.pid == pid:
                            popen = candidate
                            break
                if popen is not None:
                    popen.poll()
                return True
            time.sleep(0.1)
        return False

    def _wait_group_terminated(
        self,
        service_id: str,
        pid: int,
        create_time: float | None,
        pgid: int,
        timeout: float,
    ) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self._lock:
                popen = self._processes.get(service_id)
            if popen is not None:
                # Reap the group leader so a zombie does not keep the process
                # group visible for the whole timeout.
                popen.poll()
            main_alive = False
            proc = get_process(pid)
            if proc is not None and identity_matches(proc, create_time):
                main_alive = True
            if not main_alive and not self._group_has_live_members(pgid):
                return True
            time.sleep(0.1)
        with self._lock:
            popen = self._processes.get(service_id)
        if popen is not None:
            popen.poll()
        return False

    @staticmethod
    def _terminate_pump(pump: subprocess.Popen[bytes]) -> None:
        if pump.stdin is not None:
            try:
                pump.stdin.close()
            except OSError:
                pass
        try:
            pump.terminate()
        except OSError:
            pass

    @staticmethod
    def _terminate_untracked(popen: subprocess.Popen[bytes]) -> None:
        try:
            popen.terminate()
            popen.wait(timeout=2)
        except Exception:
            try:
                popen.kill()
            except Exception:
                pass
