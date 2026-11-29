from __future__ import annotations

import asyncio
import os

from app.core.time import utcnow
from app.schemas.discovery import DiscoveryCandidate
from app.schemas.monitoring import PortBindingView, PortsResponse
from app.schemas.settings import GeneralSettings
from app.services.discovery_engine import DiscoveryEngine, DiscoverySync
from app.services.port_scanner import PortBinding, ScanSnapshot
from app.services.process_supervisor import StatusChange
from app.services.realtime_events import EVENT_TYPES
from app.services.resource_monitor import (
    SampleResult,
    ServiceMetrics,
    SystemMetrics,
)
from app.services.scheduler import Scheduler


class FakeHub:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def broadcast(self, message: dict) -> None:
        self.messages.append(message)


class FakeEventLog:
    def __init__(self) -> None:
        self.drafts: list = []

    def record_many(self, drafts) -> None:
        self.drafts.extend(drafts)


class FakeSettings:
    def get(self) -> GeneralSettings:
        return GeneralSettings(scan_interval_seconds=3, sample_interval_seconds=2)


class FakeScanner:
    def __init__(self, snapshot: ScanSnapshot) -> None:
        self.snapshot = snapshot

    def scan(self) -> ScanSnapshot:
        return self.snapshot

    def latest(self) -> ScanSnapshot:
        return self.snapshot


class FakeDiscovery:
    def __init__(self, result: DiscoverySync) -> None:
        self.result = result

    def sync(self) -> DiscoverySync:
        return self.result


class FakeRegistry:
    def __init__(self, response: PortsResponse) -> None:
        self.response = response

    def ports_listing(self) -> PortsResponse:
        return self.response


class FakeSupervisor:
    def __init__(self, changes: list[StatusChange]) -> None:
        self.changes = changes

    def reconcile(self) -> list[StatusChange]:
        return self.changes

    def monitor_targets(self) -> list:
        return []


class FakeMonitor:
    def __init__(self, result: SampleResult) -> None:
        self.result = result

    def sample(self, targets, bindings) -> SampleResult:
        return self.result


def _candidate(candidate_id: str = "pid-1", port: int = 8123) -> DiscoveryCandidate:
    return DiscoveryCandidate(
        id=candidate_id,
        name="Demo",
        pid=100,
        process_create_time=1000.0,
        process_name="node",
        command="node server.js",
        cwd="/tmp",
        ports=[port],
        discovered_at=utcnow(),
    )


def _scheduler(hub: FakeHub, event_log: FakeEventLog) -> tuple[Scheduler, ScanSnapshot]:
    snapshot = ScanSnapshot(
        scanned_at=utcnow(),
        bindings=[
            PortBinding(
                protocol="tcp",
                local_address="127.0.0.1",
                port=8123,
                pid=100,
                process_create_time=1000.0,
            )
        ],
    )
    binding = PortBindingView(
        protocol="tcp",
        local_address="127.0.0.1",
        port=8123,
        pid=100,
        service_id="svc-1",
        service_name="Demo",
    )
    metrics = ServiceMetrics(
        service_id="svc-1",
        cpu_percent=2.5,
        memory_rss_bytes=1024,
        process_count=1,
        connection_count=2,
        sampled_at=utcnow(),
    )
    result = SampleResult(
        services={"svc-1": metrics},
        system=SystemMetrics(upload_bps=10, download_bps=20, sampled_at=utcnow()),
    )
    scheduler = Scheduler(
        settings_service=FakeSettings(),
        scanner=FakeScanner(snapshot),
        discovery=FakeDiscovery(
            DiscoverySync(added=(_candidate(),), removed=("gone-1",))
        ),
        monitor=FakeMonitor(result),
        supervisor=FakeSupervisor(
            [StatusChange("svc-1", "Demo", "RUNNING", None)]
        ),
        registry=FakeRegistry(
            PortsResponse(bindings=[binding], scanned_at=snapshot.scanned_at)
        ),
        event_log=event_log,
        hub=hub,
    )
    return scheduler, snapshot


def test_scan_cycle_broadcasts_snapshot_and_candidate_diff():
    hub = FakeHub()
    event_log = FakeEventLog()
    scheduler, _snapshot = _scheduler(hub, event_log)

    asyncio.run(scheduler._run_scan())

    types = [message["type"] for message in hub.messages]
    assert all(event_type in EVENT_TYPES for event_type in types)
    assert types == [
        "port.snapshot_updated",
        "service.event_created",
        "discovery.candidate_added",
        "discovery.candidate_removed",
    ]
    snapshot_message = hub.messages[0]
    assert snapshot_message["data"]["services"]["svc-1"][0]["port"] == 8123
    assert hub.messages[2]["data"]["candidate_id"] == "pid-1"
    assert hub.messages[3]["data"]["candidate_id"] == "gone-1"
    assert len(event_log.drafts) == 1
    assert event_log.drafts[0].metadata["candidate_id"] == "pid-1"


def test_sample_cycle_broadcasts_metrics_network_and_status():
    hub = FakeHub()
    event_log = FakeEventLog()
    scheduler, _snapshot = _scheduler(hub, event_log)

    asyncio.run(scheduler._run_sample())

    types = [message["type"] for message in hub.messages]
    assert types == [
        "metrics.update",
        "system.network_updated",
        "service.status_changed",
    ]
    assert hub.messages[0]["data"]["service_id"] == "svc-1"
    assert hub.messages[0]["data"]["cpu_percent"] == 2.5
    assert hub.messages[1]["data"]["download_bps"] == 20
    assert hub.messages[2]["data"]["service_name"] == "Demo"


def test_discovery_sync_reports_added_then_removed(tmp_path):
    binding = PortBinding(
        protocol="tcp",
        local_address="127.0.0.1",
        port=8124,
        pid=4242,
        process_name="node",
        process_create_time=1200.0,
        command="node server.js",
        ppid=1,
        cwd=str(tmp_path),
        uid=os.getuid(),
    )

    class SequenceScanner:
        def __init__(self) -> None:
            self.snapshots = [
                ScanSnapshot(scanned_at=utcnow(), bindings=[binding]),
                ScanSnapshot(scanned_at=utcnow(), bindings=[binding]),
                ScanSnapshot(scanned_at=utcnow(), bindings=[]),
            ]
            self.index = 0

        def snapshot_or_scan(self) -> ScanSnapshot:
            snapshot = self.snapshots[min(self.index, len(self.snapshots) - 1)]
            self.index += 1
            return snapshot

        def get_ancestors(self, pid: int) -> list:
            return []

    scanner = SequenceScanner()
    settings = type(
        "Settings",
        (),
        {"get": lambda self: GeneralSettings(dev_directories=[str(tmp_path)])},
    )()
    engine = DiscoveryEngine(scanner, settings, lambda: set(), current_uid=os.getuid())

    first = engine.sync()
    assert len(first.added) == 1
    assert first.removed == ()

    second = engine.sync()
    assert second.added == ()
    assert second.removed == ()

    third = engine.sync()
    assert third.added == ()
    assert third.removed == (first.added[0].id,)
