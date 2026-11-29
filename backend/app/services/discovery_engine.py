from __future__ import annotations

import json
import os
import shlex
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterable

from app.core.database import Database
from app.core.errors import ConflictError, NotFoundError
from app.core.time import utcnow
from app.domain import ManagementMode, ServiceStatus
from app.models.service import Service
from app.models.service_runtime import ServiceRuntime
from app.repositories.event_repository import EventRepository
from app.repositories.service_repository import ServiceRepository
from app.schemas.discovery import ClaimRequest, DiscoveryCandidate, DiscoveryResponse
from app.services.port_scanner import PortBinding, PortScanner, ProcessMetadata
from app.services.process_tree import resolve_process
from app.services.settings_service import AppSettingsService

DEV_COMMANDS = {
    "node",
    "npm",
    "npx",
    "pnpm",
    "yarn",
    "bun",
    "deno",
    "uvicorn",
    "gunicorn",
    "hypercorn",
    "flask",
    "vite",
    "next",
    "nuxt",
    "svelte-kit",
    "astro",
    "remix",
    "rails",
    "puma",
    "php",
    "java",
    "gradle",
    "mvn",
    "cargo",
    "dotnet",
    "streamlit",
    "jupyter",
    "jupyter-lab",
    "http.server",
    "manage.py",
}

SHELL_COMMANDS = {
    "sh",
    "bash",
    "zsh",
    "fish",
    "dash",
    "csh",
    "tcsh",
    "login",
    "tmux",
    "screen",
}

DEV_COMMAND_PATTERNS = (
    "npm run dev",
    "pnpm dev",
    "yarn dev",
    "bun dev",
    "next dev",
    "vite",
    "uvicorn",
    "gunicorn",
    "flask run",
    "runserver",
    "http.server",
    "develop",
)


@dataclass(frozen=True)
class DiscoverySync:
    response: DiscoveryResponse
    added: tuple[DiscoveryCandidate, ...]
    removed: tuple[str, ...]


@dataclass
class CandidateData:
    id: str
    name: str
    pid: int
    process_create_time: float
    process_name: str
    command: str
    cwd: str | None = None
    project_path: str | None = None
    ports: list[int] = field(default_factory=list)
    uid: int | None = None
    ppid: int | None = None

    def to_schema(self, discovered_at: datetime) -> DiscoveryCandidate:
        return DiscoveryCandidate(
            id=self.id,
            name=self.name,
            pid=self.pid,
            process_create_time=self.process_create_time,
            process_name=self.process_name,
            command=self.command,
            cwd=self.cwd,
            project_path=self.project_path,
            ports=self.ports,
            uid=self.uid,
            ppid=self.ppid,
            discovered_at=discovered_at,
        )


def _normalized(path: str | None) -> str | None:
    if not path:
        return None
    return os.path.realpath(os.path.expanduser(path))


def match_dev_directory(cwd: str | None, dev_directories: Iterable[str]) -> str | None:
    normalized_cwd = _normalized(cwd)
    if normalized_cwd is None:
        return None
    best: str | None = None
    for directory in dev_directories:
        normalized_dir = _normalized(directory)
        if normalized_dir is None:
            continue
        if normalized_cwd == normalized_dir or normalized_cwd.startswith(
            normalized_dir + os.sep
        ):
            if best is None or len(normalized_dir) > len(best):
                best = normalized_dir
    return best


def derive_project_path(cwd: str | None, dev_dir: str | None) -> str | None:
    if cwd is None:
        return None
    if dev_dir is None:
        return cwd
    relative = os.path.relpath(cwd, dev_dir)
    if relative in (".", "") or relative.startswith(".."):
        return cwd
    first = relative.split(os.sep)[0]
    return os.path.join(dev_dir, first)


def command_matches_dev(meta: ProcessMetadata) -> bool:
    if not meta.cmdline:
        return False
    executable = os.path.basename(meta.cmdline[0])
    if executable in DEV_COMMANDS:
        return True
    if executable.startswith("python") or executable.startswith("node"):
        return True
    joined = " ".join(meta.cmdline).lower()
    return any(pattern in joined for pattern in DEV_COMMAND_PATTERNS)


def _binding_as_metadata(binding: PortBinding) -> ProcessMetadata:
    cmdline: list[str] = []
    if binding.command:
        try:
            cmdline = shlex.split(binding.command)
        except ValueError:
            cmdline = [binding.command]
    return ProcessMetadata(
        pid=binding.pid or 0,
        name=binding.process_name or "",
        cmdline=cmdline,
        create_time=binding.process_create_time,
        ppid=binding.ppid,
        cwd=binding.cwd,
        uid=binding.uid,
        raw_command=binding.command,
    )


def _is_registered(
    pid: int | None, create_time: float | None, registered: set[tuple[int, float]]
) -> bool:
    if pid is None:
        return False
    for registered_pid, registered_create_time in registered:
        if registered_pid != pid:
            continue
        if create_time is None:
            return True
        if abs(create_time - registered_create_time) <= 0.05:
            return True
    return False


AncestorProvider = Callable[[int], list[ProcessMetadata]]


def analyze_bindings(
    bindings: list[PortBinding],
    dev_directories: Iterable[str],
    registered: set[tuple[int, float]],
    dismissed: set[str],
    current_uid: int,
    ancestor_provider: AncestorProvider,
    discovered_at: datetime,
) -> tuple[list[CandidateData], list[PortBinding]]:
    groups: dict[str, dict] = {}
    other: list[PortBinding] = []

    for binding in bindings:
        if binding.is_devhub:
            continue
        if binding.pid is None:
            other.append(binding)
            continue
        if _is_registered(binding.pid, binding.process_create_time, registered):
            continue
        if binding.uid is None or binding.uid != current_uid:
            other.append(binding)
            continue
        if binding.process_create_time is None:
            other.append(binding)
            continue

        listener = _binding_as_metadata(binding)
        listener_dev = match_dev_directory(binding.cwd, dev_directories)
        owner: ProcessMetadata | None = None
        dev_dir: str | None = None
        if listener_dev is not None:
            owner = listener
            dev_dir = listener_dev
        else:
            for ancestor in ancestor_provider(binding.pid):
                if ancestor.uid is not None and ancestor.uid != current_uid:
                    continue
                if ancestor.cmdline and (
                    os.path.basename(ancestor.cmdline[0]) in SHELL_COMMANDS
                ):
                    continue
                ancestor_dev = match_dev_directory(ancestor.cwd, dev_directories)
                if ancestor_dev is not None:
                    owner = ancestor
                    dev_dir = ancestor_dev
                    break

        if owner is None and command_matches_dev(listener):
            owner = listener

        if owner is None:
            other.append(binding)
            continue
        if owner.create_time is None:
            other.append(binding)
            continue
        if _is_registered(owner.pid, owner.create_time, registered):
            continue

        candidate_id = f"{owner.pid}-{int(round(owner.create_time * 1000))}"
        if candidate_id in dismissed:
            continue

        group = groups.get(candidate_id)
        if group is None:
            project_path = derive_project_path(owner.cwd, dev_dir)
            name = None
            if project_path:
                name = os.path.basename(project_path)
            if not name:
                name = owner.name or binding.process_name or "开发服务"
            groups[candidate_id] = {
                "owner": owner,
                "project_path": project_path,
                "name": name,
                "ports": {binding.port},
                "uid": owner.uid or binding.uid,
            }
        else:
            group["ports"].add(binding.port)

    candidates: list[CandidateData] = []
    for candidate_id, group in groups.items():
        owner = group["owner"]
        candidates.append(
            CandidateData(
                id=candidate_id,
                name=group["name"],
                pid=owner.pid,
                process_create_time=owner.create_time,
                process_name=owner.name or "",
                command=owner.command,
                cwd=owner.cwd,
                project_path=group["project_path"],
                ports=sorted(group["ports"]),
                uid=group["uid"],
                ppid=owner.ppid,
            )
        )
    candidates.sort(key=lambda item: (item.name.lower(), item.pid))
    return candidates, other


class DiscoveryEngine:
    def __init__(
        self,
        db: Database,
        scanner: PortScanner,
        settings_service: AppSettingsService,
        current_uid: int | None = None,
    ):
        self.db = db
        self.scanner = scanner
        self.settings_service = settings_service
        self.current_uid = os.getuid() if current_uid is None else current_uid
        self._dismissed: set[str] = set()
        self._known_ids: set[str] = set()
        self._lock = threading.Lock()

    def build(self) -> DiscoveryResponse:
        snapshot = self.scanner.snapshot_or_scan()
        settings = self.settings_service.get()
        with self.db.session() as session:
            registered = ServiceRepository(session).registered_processes()
        with self._lock:
            dismissed = set(self._dismissed)
        candidates, other = analyze_bindings(
            bindings=snapshot.bindings,
            dev_directories=settings.dev_directories,
            registered=registered,
            dismissed=dismissed,
            current_uid=self.current_uid,
            ancestor_provider=self.scanner.get_ancestors,
            discovered_at=snapshot.scanned_at,
        )
        return DiscoveryResponse(
            candidates=[item.to_schema(snapshot.scanned_at) for item in candidates],
            other_ports=other,
            scanned_at=snapshot.scanned_at,
            scan_errors=snapshot.errors,
            dev_directories=settings.dev_directories,
        )

    def sync(self) -> DiscoverySync:
        """Build candidates and report changes since the previous sync call."""
        response = self.build()
        current_ids = {candidate.id for candidate in response.candidates}
        with self._lock:
            added_ids = current_ids - self._known_ids
            removed_ids = self._known_ids - current_ids
            self._known_ids = current_ids
        added = tuple(
            candidate
            for candidate in response.candidates
            if candidate.id in added_ids
        )
        return DiscoverySync(
            response=response,
            added=added,
            removed=tuple(sorted(removed_ids)),
        )

    def claim(self, candidate_id: str, request: ClaimRequest) -> str:
        response = self.build()
        candidate = next(
            (item for item in response.candidates if item.id == candidate_id), None
        )
        if candidate is None:
            raise NotFoundError("候选服务已失效，请刷新 Discovery 列表。")
        proc = resolve_process(candidate.pid, candidate.process_create_time)
        if proc is None:
            raise ConflictError("候选进程已退出或 PID 身份已变化，无法认领。")

        service_id = str(uuid.uuid4())
        name = (request.name or candidate.name or "").strip() or candidate.name
        description = (request.description or "").strip()
        category = (request.category or "").strip()
        tags = [tag.strip() for tag in (request.tags or []) if tag.strip()]
        web_url = (
            f"http://127.0.0.1:{candidate.ports[0]}" if candidate.ports else None
        )
        fingerprint = candidate.command

        with self.db.session() as session:
            repo = ServiceRepository(session)
            service = Service(
                id=service_id,
                name=name,
                description=description,
                category=category,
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
            runtime = ServiceRuntime(
                service_id=service_id,
                status=ServiceStatus.RUNNING.value,
                pid=candidate.pid,
                process_create_time=candidate.process_create_time,
                pgid=None,
                process_uid=candidate.uid,
                command_fingerprint=fingerprint,
                started_at=None,
                last_seen_at=utcnow(),
            )
            session.add(runtime)
            EventRepository(session).add(
                "service.claimed",
                f"已认领外部进程，PID {candidate.pid}。",
                service_id=service_id,
                metadata={"pid": candidate.pid, "ports": candidate.ports},
            )
        return service_id

    def dismiss(self, candidate_id: str) -> None:
        with self._lock:
            self._dismissed.add(candidate_id)
