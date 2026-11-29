from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

APP_NAME = "DevHub"
APP_VERSION = "1.0.0"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent
DEFAULT_FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


def _data_dir_from_env() -> Path:
    env = os.environ.get("DEVHUB_DATA_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return Path.home() / "Library" / "Application Support" / "DevHub"


def _dev_origins_from_env() -> tuple[str, ...]:
    raw = os.environ.get("DEVHUB_DEV_ORIGINS")
    if raw is None:
        return ("http://127.0.0.1:5173", "http://localhost:5173")
    return tuple(item.strip() for item in raw.split(",") if item.strip())


@dataclass
class Settings:
    data_dir: Path = field(default_factory=_data_dir_from_env)
    host: str = DEFAULT_HOST
    port: int = int(os.environ.get("DEVHUB_PORT", str(DEFAULT_PORT)))
    dev_origins: tuple[str, ...] = field(default_factory=_dev_origins_from_env)
    frontend_dist: Path = DEFAULT_FRONTEND_DIST
    enable_scheduler: bool = True
    allow_test_hosts: bool = False
    version: str = APP_VERSION

    @property
    def db_path(self) -> Path:
        return self.data_dir / "devhub.db"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def service_logs_dir(self) -> Path:
        return self.logs_dir / "services"

    @property
    def backend_log_path(self) -> Path:
        return self.logs_dir / "backend.log"

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.db_path}"

    @property
    def allowed_origins(self) -> tuple[str, ...]:
        production = (
            f"http://127.0.0.1:{self.port}",
            f"http://localhost:{self.port}",
        )
        return tuple(dict.fromkeys(production + self.dev_origins))

    @property
    def allowed_hosts(self) -> set[str]:
        hosts = {"127.0.0.1", "localhost", "::1"}
        if self.allow_test_hosts:
            hosts.add("testserver")
        return hosts

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.service_logs_dir.mkdir(parents=True, exist_ok=True)
