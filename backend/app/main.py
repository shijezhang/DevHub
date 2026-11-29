from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect

from app.api.routes import dashboard, discovery, health, ports, services
from app.api.routes import settings as settings_routes
from app.api.websocket import router as websocket_router
from app.container import build_container
from app.core.config import APP_NAME, Settings
from app.core.errors import DevHubError
from app.core.logging import configure_logging, get_logger
from app.core.security import LocalSecurityMiddleware
from app.core.time import utcnow
from app.services.keychain_manager import KeychainManager

logger = get_logger("devhub.main")


def create_app(
    settings: Settings | None = None, keychain: KeychainManager | None = None
) -> FastAPI:
    settings = settings or Settings()
    settings.ensure_dirs()
    configure_logging(settings.backend_log_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container = build_container(settings, keychain=keychain)
        app.state.container = container
        app.state.started_at = utcnow()

        tables = inspect(container.db.engine).get_table_names()
        if "services" not in tables:
            container.db.dispose()
            raise RuntimeError(
                "数据库尚未初始化。请运行 ./start.sh，或执行 "
                "`.venv/bin/python -m alembic -c backend/alembic.ini upgrade head`。"
            )

        logger.info("DevHub backend starting with data dir %s", settings.data_dir)
        changes = await asyncio.to_thread(container.supervisor.startup_recovery)
        for change in changes:
            logger.info(
                "startup state %s -> %s", change.service_name or change.service_id, change.status
            )
        if settings.enable_scheduler:
            await container.scheduler.start()
        try:
            yield
        finally:
            if settings.enable_scheduler:
                await container.scheduler.stop()
            await container.hub.close_all()
            container.db.dispose()
            logger.info("DevHub backend stopped")

    app = FastAPI(
        title="DevHub API",
        version=settings.version,
        description="Local development service manager for macOS",
        lifespan=lifespan,
    )
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(LocalSecurityMiddleware, settings=settings)

    api_prefix = "/api/v1"
    app.include_router(health.router, prefix=api_prefix)
    app.include_router(dashboard.router, prefix=api_prefix)
    app.include_router(services.router, prefix=api_prefix)
    app.include_router(discovery.router, prefix=api_prefix)
    app.include_router(ports.router, prefix=api_prefix)
    app.include_router(settings_routes.router, prefix=api_prefix)
    app.include_router(websocket_router, prefix=api_prefix)

    @app.exception_handler(DevHubError)
    async def devhub_error_handler(request: Request, exc: DevHubError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": str(exc), "code": exc.code},
        )

    _mount_frontend(app, settings)
    return app


def _mount_frontend(app: FastAPI, settings: Settings) -> None:
    dist = settings.frontend_dist.resolve()
    index = dist / "index.html"
    if not index.is_file():
        @app.get("/", include_in_schema=False)
        def root() -> JSONResponse:
            return JSONResponse(
                {
                    "name": APP_NAME,
                    "version": settings.version,
                    "message": "Frontend build not found. Run scripts/setup.sh and restart DevHub.",
                    "docs": "/docs",
                }
            )

        return

    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        target = (dist / full_path).resolve()
        if target.is_file() and (target == dist or dist in target.parents):
            return FileResponse(target)
        return FileResponse(index)
