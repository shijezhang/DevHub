"""Domain-level enumerations shared by models, schemas, and services.

This module must stay dependency-free so every layer can import it without
creating a cycle.
"""

from __future__ import annotations

from enum import Enum


class ServiceStatus(str, Enum):
    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    STOPPING = "STOPPING"
    ERROR = "ERROR"
    UNKNOWN = "UNKNOWN"


class ManagementMode(str, Enum):
    MANAGED = "MANAGED"
    ADOPTED = "ADOPTED"


# Statuses that mean a runtime row still claims a process identity or an
# operation in progress.  Used by recovery/reconciliation and metric views.
ACTIVE_SERVICE_STATUSES = frozenset(
    {
        ServiceStatus.RUNNING,
        ServiceStatus.STARTING,
        ServiceStatus.STOPPING,
        ServiceStatus.UNKNOWN,
    }
)


def parse_service_status(value: object) -> ServiceStatus:
    """Parse a stored status, falling back to UNKNOWN for corrupt values."""

    if isinstance(value, ServiceStatus):
        return value
    try:
        return ServiceStatus(str(value))
    except ValueError:
        return ServiceStatus.UNKNOWN


def parse_management_mode(value: object) -> ManagementMode:
    """Parse a stored mode, falling back to MANAGED for corrupt values."""

    if isinstance(value, ManagementMode):
        return value
    try:
        return ManagementMode(str(value))
    except ValueError:
        return ManagementMode.MANAGED
