from __future__ import annotations

from pathlib import Path

from app.domain import (
    ACTIVE_SERVICE_STATUSES,
    ManagementMode,
    ServiceStatus,
    parse_management_mode,
    parse_service_status,
)
from app.models.service import Service
from app.services.start_config import (
    auto_start_problem,
    inspect_start_config,
)


def test_parse_service_status_falls_back_to_unknown():
    assert parse_service_status("RUNNING") is ServiceStatus.RUNNING
    assert parse_service_status(ServiceStatus.ERROR) is ServiceStatus.ERROR
    assert parse_service_status("BROKEN") is ServiceStatus.UNKNOWN
    assert parse_service_status(None) is ServiceStatus.UNKNOWN
    assert ServiceStatus.RUNNING in ACTIVE_SERVICE_STATUSES
    assert ServiceStatus.STOPPED not in ACTIVE_SERVICE_STATUSES


def test_parse_management_mode_falls_back_to_managed():
    assert parse_management_mode("ADOPTED") is ManagementMode.ADOPTED
    assert parse_management_mode(None) is ManagementMode.MANAGED


def test_inspect_start_config_reports_each_problem(tmp_path: Path):
    missing_command = inspect_start_config(None, str(tmp_path))
    assert not missing_command.ok
    assert "启动命令" in missing_command.problem

    missing_directory = inspect_start_config("python -m http.server", None)
    assert "工作目录" in missing_directory.problem

    absent_directory = inspect_start_config(
        "python -m http.server", str(tmp_path / "missing")
    )
    assert "工作目录" in absent_directory.problem

    unparsable = inspect_start_config('python "unterminated', str(tmp_path))
    assert "无法解析" in unparsable.problem

    valid = inspect_start_config("python -m http.server 8000", str(tmp_path))
    assert valid.ok
    assert valid.argv == ("python", "-m", "http.server", "8000")


def test_auto_start_problem_requires_managed_and_complete_config(tmp_path: Path):
    assert (
        auto_start_problem(ManagementMode.ADOPTED, "python app.py", str(tmp_path))
        is not None
    )
    assert auto_start_problem(ManagementMode.MANAGED, None, str(tmp_path)) is not None
    assert (
        auto_start_problem(ManagementMode.MANAGED, "python app.py", str(tmp_path))
        is None
    )


def test_service_json_views_tolerate_corrupt_rows():
    service = Service(
        id="svc",
        name="Corrupt",
        tags_json="not-json",
        expected_ports_json='["80", 8080, 8080, -1, "x"]',
        env_json="[]",
        secret_env_keys_json='["TOKEN", 3]',
    )
    assert service.tags == []
    assert service.expected_ports == [80, 8080]
    assert service.env == {}
    assert service.secret_env_keys == ["TOKEN"]
