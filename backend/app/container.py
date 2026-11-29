from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.core.database import Database
from app.core.realtime import RealtimeHub
from app.services.dashboard_service import DashboardService
from app.services.discovery_engine import DiscoveryEngine
from app.services.event_log import EventLog
from app.services.keychain_manager import KeychainManager
from app.services.log_manager import LogManager
from app.services.port_scanner import PortScanner
from app.services.process_supervisor import ProcessSupervisor
from app.services.resource_monitor import ResourceMonitor
from app.services.scheduler import Scheduler
from app.services.service_registry import ServiceRegistry
from app.services.settings_service import AppSettingsService


@dataclass
class Container:
    settings: Settings
    db: Database
    settings_service: AppSettingsService
    scanner: PortScanner
    keychain: KeychainManager
    log_manager: LogManager
    monitor: ResourceMonitor
    supervisor: ProcessSupervisor
    discovery: DiscoveryEngine
    registry: ServiceRegistry
    dashboard: DashboardService
    event_log: EventLog
    hub: RealtimeHub
    scheduler: Scheduler


def build_container(
    settings: Settings, keychain: KeychainManager | None = None
) -> Container:
    db = Database(settings.db_path)
    settings_service = AppSettingsService(db)
    scanner = PortScanner(settings)
    keychain = keychain or KeychainManager()
    log_manager = LogManager(settings)
    monitor = ResourceMonitor()
    supervisor = ProcessSupervisor(
        db=db,
        settings_service=settings_service,
        scanner=scanner,
        log_manager=log_manager,
        keychain=keychain,
        monitor=monitor,
    )
    registry = ServiceRegistry(db, scanner, monitor, keychain)
    discovery = DiscoveryEngine(
        scanner, settings_service, registry.registered_processes
    )
    dashboard = DashboardService(db, registry, monitor, scanner)
    event_log = EventLog(db)
    hub = RealtimeHub()
    scheduler = Scheduler(
        settings_service=settings_service,
        scanner=scanner,
        discovery=discovery,
        monitor=monitor,
        supervisor=supervisor,
        registry=registry,
        event_log=event_log,
        hub=hub,
    )
    return Container(
        settings=settings,
        db=db,
        settings_service=settings_service,
        scanner=scanner,
        keychain=keychain,
        log_manager=log_manager,
        monitor=monitor,
        supervisor=supervisor,
        discovery=discovery,
        registry=registry,
        dashboard=dashboard,
        event_log=event_log,
        hub=hub,
        scheduler=scheduler,
    )
