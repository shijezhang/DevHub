"""Executable OpenAPI contract for the V1.0 surface.

The frontend keeps hand-written types (ADR-009).  These checks make route
additions/removals and key DTO drift fail in pytest instead of relying on
code generation.
"""

from __future__ import annotations


def _schema(app_context) -> dict:
    return app_context.app.openapi()


def test_openapi_paths_and_methods_match_the_contract(app_context):
    schema = _schema(app_context)
    expected = {
        "/api/v1/health": {"get"},
        "/api/v1/dashboard/summary": {"get"},
        "/api/v1/dashboard/top-resources": {"get"},
        "/api/v1/dashboard/events": {"get"},
        "/api/v1/services": {"get", "post"},
        "/api/v1/services/{service_id}": {"get", "patch", "delete"},
        "/api/v1/services/{service_id}/start": {"post"},
        "/api/v1/services/{service_id}/stop": {"post"},
        "/api/v1/services/{service_id}/restart": {"post"},
        "/api/v1/services/{service_id}/processes": {"get"},
        "/api/v1/services/{service_id}/logs": {"get"},
        "/api/v1/services/{service_id}/metrics": {"get"},
        "/api/v1/services/{service_id}/health-check": {"post"},
        "/api/v1/discovery/candidates": {"get"},
        "/api/v1/discovery/candidates/{candidate_id}/claim": {"post"},
        "/api/v1/discovery/candidates/{candidate_id}/dismiss": {"post"},
        "/api/v1/discovery/scan": {"post"},
        "/api/v1/ports/listening": {"get"},
        "/api/v1/settings": {"get", "patch"},
    }
    actual = {
        path: {
            method
            for method in operations
            if method
            in {"get", "post", "put", "patch", "delete", "options", "head"}
        }
        for path, operations in schema["paths"].items()
    }
    assert actual == expected


def test_openapi_core_components_expose_the_frontend_fields(app_context):
    schemas = _schema(app_context)["components"]["schemas"]
    required = {
        "ServiceListItem": {
            "id",
            "name",
            "runtime",
            "metrics",
            "ports",
            "start_configuration_error",
        },
        "ServiceDetail": {
            "command",
            "health_check_url",
            "env",
            "env_keys",
            "secret_env_keys",
        },
        "ServiceMetricsView": {
            "cpu_percent",
            "memory_rss_bytes",
            "process_count",
            "connection_count",
            "connections_limited",
            "sampled_at",
        },
        "PortBindingView": {"protocol", "local_address", "port", "pid"},
        "DiscoveryResponse": {
            "candidates",
            "other_ports",
            "scanned_at",
            "scan_errors",
            "dev_directories",
        },
        "DashboardSummary": {
            "running_services",
            "registered_services",
            "active_ports",
            "total_cpu_percent",
            "total_memory_rss_bytes",
        },
        "ActionResult": {
            "service_id",
            "status",
            "message",
            "still_running",
        },
    }
    for name, fields in required.items():
        properties = set(schemas[name]["properties"])
        assert fields <= properties, (name, fields - properties)
