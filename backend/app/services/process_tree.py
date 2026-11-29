from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable

import psutil


class ProcessState(str, Enum):
    ALIVE = "ALIVE"
    GONE = "GONE"
    ACCESS_DENIED = "ACCESS_DENIED"
    IDENTITY_CHANGED = "IDENTITY_CHANGED"


@dataclass
class ProcessRecord:
    pid: int
    ppid: int | None = None
    name: str = ""
    cmdline: list[str] = field(default_factory=list)
    create_time: float | None = None
    uid: int | None = None
    rss: int = 0
    status: str | None = None
    depth: int = 0

    @property
    def command(self) -> str:
        return " ".join(self.cmdline)


def get_process(pid: int) -> psutil.Process | None:
    try:
        proc = psutil.Process(pid)
        # Accessing status validates that the process still exists.
        if proc.status() in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
            return None
        return proc
    except (psutil.NoSuchProcess, psutil.ZombieProcess, psutil.AccessDenied, ValueError):
        return None


def identity_matches(proc: psutil.Process, expected_create_time: float | None) -> bool:
    if expected_create_time is None:
        return True
    try:
        actual = proc.create_time()
    except (psutil.NoSuchProcess, psutil.ZombieProcess, psutil.AccessDenied):
        return False
    return abs(actual - expected_create_time) <= 0.05


def inspect_process(
    pid: int | None, expected_create_time: float | None
) -> ProcessState:
    """Classify a process without collapsing permission errors into "gone"."""
    if pid is None:
        return ProcessState.GONE
    try:
        proc = psutil.Process(pid)
        try:
            create_time = proc.create_time()
        except (psutil.NoSuchProcess, psutil.ZombieProcess):
            return ProcessState.GONE
        except psutil.AccessDenied:
            return ProcessState.ACCESS_DENIED
        if (
            expected_create_time is not None
            and abs(create_time - expected_create_time) > 0.05
        ):
            return ProcessState.IDENTITY_CHANGED
        try:
            status = proc.status()
        except (psutil.NoSuchProcess, psutil.ZombieProcess):
            return ProcessState.GONE
        except psutil.AccessDenied:
            return ProcessState.ACCESS_DENIED
        if status in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
            return ProcessState.GONE
        return ProcessState.ALIVE
    except (psutil.NoSuchProcess, psutil.ZombieProcess, ValueError):
        return ProcessState.GONE
    except psutil.AccessDenied:
        return ProcessState.ACCESS_DENIED


def resolve_process(pid: int | None, expected_create_time: float | None) -> psutil.Process | None:
    if pid is None:
        return None
    proc = get_process(pid)
    if proc is None:
        return None
    if not identity_matches(proc, expected_create_time):
        return None
    return proc


def process_uid(proc: psutil.Process) -> int | None:
    try:
        return int(proc.uids().real)
    except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
        return None


def command_fingerprint(cmdline: Iterable[str]) -> str:
    return " ".join(cmdline)


def group_has_live_members(pgid: int) -> bool:
    """True if the process group contains a non-zombie process.

    A zombie group leader can keep a process group visible after it exited
    (for example when the parent did not reap it). Treating that as alive
    would trigger a pointless SIGKILL escalation.
    """
    try:
        for proc in psutil.process_iter(["pid", "status"]):
            try:
                status = proc.info.get("status")
                if status in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                    continue
                if os.getpgid(proc.info["pid"]) == pgid:
                    return True
            except (
                psutil.NoSuchProcess,
                psutil.ZombieProcess,
                psutil.AccessDenied,
                ProcessLookupError,
                TypeError,
            ):
                continue
    except Exception:  # pragma: no cover - defensive
        try:
            os.killpg(pgid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
    return False


def collect_tree(main: psutil.Process) -> list[ProcessRecord]:
    """Return the process tree rooted at main, depth-first, deduped by (pid, create_time)."""

    seen: set[tuple[int, float]] = set()
    records: list[ProcessRecord] = []

    def record(proc: psutil.Process, depth: int) -> bool:
        try:
            create_time = proc.create_time()
            key = (proc.pid, create_time)
        except (psutil.NoSuchProcess, psutil.ZombieProcess, psutil.AccessDenied):
            return False
        if key in seen:
            return False
        seen.add(key)
        try:
            name = proc.name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            name = ""
        try:
            cmdline = proc.cmdline()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            cmdline = []
        try:
            ppid = proc.ppid()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            ppid = None
        try:
            rss = proc.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            rss = 0
        try:
            status = proc.status()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            status = None
        records.append(
            ProcessRecord(
                pid=proc.pid,
                ppid=ppid,
                name=name,
                cmdline=cmdline,
                create_time=create_time,
                uid=process_uid(proc),
                rss=rss,
                status=status,
                depth=depth,
            )
        )
        return True

    record(main, 0)
    try:
        children = main.children(recursive=True)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        children = []

    # Build a parent map so tree depth is meaningful without extra psutil calls.
    info: dict[int, psutil.Process] = {proc.pid: proc for proc in children}
    depths: dict[int, int] = {main.pid: 0}
    for proc in children:
        try:
            ppid = proc.ppid()
            create_time = proc.create_time()
        except (psutil.NoSuchProcess, psutil.ZombieProcess, psutil.AccessDenied):
            continue
        key = (proc.pid, create_time)
        if key in seen:
            continue
        if ppid not in info and ppid != main.pid:
            depth = 1
        else:
            depth = depths.get(ppid, 0) + 1
        if record(proc, depth):
            depths[proc.pid] = depth

    records.sort(key=lambda item: (item.depth, item.pid))
    return records


def current_uid() -> int:
    return os.getuid()
