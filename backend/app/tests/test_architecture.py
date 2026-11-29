"""Executable architecture rules.

These tests fail when a change reintroduces a second implementation of a
domain rule, crosses a layer boundary, or lets the frontend event contract
drift from the backend.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from app.services.realtime_events import EVENT_TYPES

APP_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = APP_ROOT.parents[1]

# Layer -> prefixes that must not be imported by that layer.
FORBIDDEN_IMPORTS = {
    "core": (
        "app.api",
        "app.models",
        "app.repositories",
        "app.schemas",
        "app.services",
    ),
    "models": ("app.api", "app.repositories", "app.schemas", "app.services"),
    "schemas": (
        "app.api",
        "app.core",
        "app.models",
        "app.repositories",
        "app.services",
    ),
    "repositories": ("app.api", "app.schemas", "app.services"),
    "services": ("app.api",),
    "api": (),
}

ALLOWED_SUBPROCESS_FILES = {
    "services/log_manager.py",
    "services/port_scanner.py",
    "services/process_supervisor.py",
}
ALLOWED_PSUTIL_FILES = {
    "services/port_scanner.py",
    "services/process_supervisor.py",
    "services/process_tree.py",
    "services/resource_monitor.py",
}
ALLOWED_SIGNAL_FILES = {"services/process_supervisor.py"}
ALLOWED_GROUP_PROBE_FILES = {"services/process_tree.py"}
ALLOWED_SHELL_SPLIT_FILES = {
    "services/discovery_engine.py",  # display-only command parsing
    "services/start_config.py",  # canonical start configuration validation
}


def _app_modules() -> list[Path]:
    return [
        path
        for path in APP_ROOT.rglob("*.py")
        if "__pycache__" not in path.parts
        and "tests" not in path.relative_to(APP_ROOT).parts
    ]


def _relative(path: Path) -> str:
    return path.relative_to(APP_ROOT).as_posix()


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _imports(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
    return modules


def _matches(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(prefix + ".")


def test_layer_import_direction():
    violations: list[str] = []
    for path in _app_modules():
        parts = path.relative_to(APP_ROOT).parts
        layer = parts[0] if len(parts) > 1 else None
        forbidden = FORBIDDEN_IMPORTS.get(layer or "", ())
        for module in _imports(path):
            for prefix in forbidden:
                if _matches(module, prefix):
                    violations.append(f"{_relative(path)} imports {module}")
    assert violations == [], "\n".join(violations)


def test_process_apis_stay_inside_their_owner():
    violations: list[str] = []
    for path in _app_modules():
        rel = _relative(path)
        imported = _imports(path)
        if any(_matches(module, "subprocess") for module in imported):
            if rel not in ALLOWED_SUBPROCESS_FILES:
                violations.append(f"{rel} imports subprocess")
        if any(_matches(module, "psutil") for module in imported):
            if rel not in ALLOWED_PSUTIL_FILES:
                violations.append(f"{rel} imports psutil")
        if any(_matches(module, "signal") for module in imported):
            if rel not in ALLOWED_SIGNAL_FILES:
                violations.append(f"{rel} imports signal")
        for node in ast.walk(_tree(path)):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id == "os"
                and func.attr in {"kill", "killpg"}
            ):
                if rel in ALLOWED_SIGNAL_FILES:
                    continue
                if (
                    rel in ALLOWED_GROUP_PROBE_FILES
                    and func.attr == "killpg"
                    and len(node.args) >= 2
                    and isinstance(node.args[1], ast.Constant)
                    and node.args[1].value == 0
                ):
                    continue
                violations.append(f"{rel} calls os.{func.attr}")
    assert violations == [], "\n".join(violations)


def test_domain_enums_have_a_single_definition():
    definitions: dict[str, list[str]] = {"ServiceStatus": [], "ManagementMode": []}
    for path in _app_modules():
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.ClassDef) and node.name in definitions:
                definitions[node.name].append(_relative(path))
    assert definitions == {
        "ServiceStatus": ["domain.py"],
        "ManagementMode": ["domain.py"],
    }


def test_start_config_parsing_has_a_single_validation_module():
    violations: list[str] = []
    for path in _app_modules():
        rel = _relative(path)
        for node in ast.walk(_tree(path)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "shlex"
                and node.func.attr == "split"
                and rel not in ALLOWED_SHELL_SPLIT_FILES
            ):
                violations.append(f"{rel}:{node.lineno} calls shlex.split")
    assert violations == [], "\n".join(violations)


def test_scheduler_lives_in_the_service_layer():
    assert not (APP_ROOT / "core" / "scheduler.py").exists()
    assert (APP_ROOT / "services" / "scheduler.py").exists()


def test_discovery_engine_is_persistence_free():
    imported = _imports(APP_ROOT / "services" / "discovery_engine.py")
    forbidden = [
        module
        for module in imported
        if _matches(module, "app.core.database")
        or _matches(module, "app.models")
        or _matches(module, "app.repositories")
    ]
    assert forbidden == []


def test_scheduler_does_not_touch_storage():
    imported = _imports(APP_ROOT / "services" / "scheduler.py")
    forbidden = [
        module
        for module in imported
        if _matches(module, "app.core.database")
        or _matches(module, "app.models")
        or _matches(module, "app.repositories")
    ]
    assert forbidden == []


def test_status_and_mode_literals_come_from_the_domain_enums():
    literals = {
        "RUNNING",
        "STOPPED",
        "STARTING",
        "STOPPING",
        "ERROR",
        "UNKNOWN",
        "MANAGED",
        "ADOPTED",
    }
    violations: list[str] = []
    for path in _app_modules():
        if _relative(path) == "domain.py":
            continue
        for node in ast.walk(_tree(path)):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value in literals
            ):
                violations.append(f"{_relative(path)}:{node.lineno} uses {node.value!r}")
    assert violations == [], "\n".join(violations)


def test_frontend_event_contract_matches_backend():
    source = (PROJECT_ROOT / "frontend" / "src" / "api" / "events.ts").read_text(
        encoding="utf-8"
    )
    frontend_types = set(re.findall(r'^\s+\w+: "([^"]+)",$', source, re.MULTILINE))
    assert frontend_types == set(EVENT_TYPES)
