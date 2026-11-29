"""Canonical validation for a service's start configuration.

Every caller that needs to know whether a service can be started, restarted,
or auto-started must use this module.  API schemas only validate request shape;
filesystem and argv checks live here.
"""

from __future__ import annotations

import os
import shlex
from dataclasses import dataclass

from app.domain import ManagementMode


@dataclass(frozen=True)
class StartConfigCheck:
    problem: str | None
    argv: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.problem is None


def inspect_start_config(
    command: str | None, working_directory: str | None
) -> StartConfigCheck:
    if not command or not command.strip():
        return StartConfigCheck("未配置启动命令，无法启动")
    if not working_directory:
        return StartConfigCheck("未配置工作目录，无法启动")
    if not os.path.isdir(working_directory):
        return StartConfigCheck(f"工作目录不存在或不是目录：{working_directory}")
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        return StartConfigCheck(f"启动命令无法解析：{exc}")
    if not argv:
        return StartConfigCheck("启动命令为空，无法启动")
    return StartConfigCheck(None, tuple(argv))


def auto_start_problem(
    management_mode: str | ManagementMode,
    command: str | None,
    working_directory: str | None,
) -> str | None:
    mode = (
        management_mode.value
        if isinstance(management_mode, ManagementMode)
        else str(management_mode)
    )
    if mode != ManagementMode.MANAGED.value:
        return "只有 Managed 服务可以设置自动启动"
    check = inspect_start_config(command, working_directory)
    if not check.ok:
        return f"自动启动需要完整的启动命令和工作目录：{check.problem}"
    return None
