from __future__ import annotations

import keyring
from keyring.errors import KeyringError

from app.core.errors import SecretStoreError
from app.services.keychain_manager import KeychainManager


def test_keychain_manager_reports_backend_failures(monkeypatch):
    manager = KeychainManager()

    def fail(*args, **kwargs):
        raise KeyringError("no backend")

    monkeypatch.setattr(keyring, "set_password", fail)
    try:
        manager.set_secret("service", "TOKEN", "value")
    except SecretStoreError as exc:
        assert "Keychain" in str(exc)
    else:
        raise AssertionError("expected SecretStoreError")

    monkeypatch.setattr(keyring, "get_password", fail)
    try:
        manager.get_secret("service", "TOKEN")
    except SecretStoreError:
        pass
    else:
        raise AssertionError("expected SecretStoreError")


def test_secret_lifecycle_never_returns_values(client, app_context):
    response = client.post(
        "/api/v1/services",
        json={
            "name": "Secret Service",
            "secret_env": {"API_TOKEN": "top-secret-value"},
        },
    )
    assert response.status_code == 201
    service = response.json()
    assert service["secret_env_keys"] == ["API_TOKEN"]
    assert "top-secret-value" not in response.text
    assert app_context.keychain.values[(service["id"], "API_TOKEN")] == "top-secret-value"
    persisted = b"".join(
        path.read_bytes()
        for path in app_context.settings.data_dir.rglob("*")
        if path.is_file()
    )
    assert b"top-secret-value" not in persisted

    updated = client.patch(
        f"/api/v1/services/{service['id']}",
        json={"secret_env": {"API_TOKEN": "rotated-value"}},
    )
    assert updated.status_code == 200
    assert app_context.keychain.values[(service["id"], "API_TOKEN")] == "rotated-value"
    assert "rotated-value" not in updated.text
    persisted = b"".join(
        path.read_bytes()
        for path in app_context.settings.data_dir.rglob("*")
        if path.is_file()
    )
    assert b"rotated-value" not in persisted

    deleted = client.patch(
        f"/api/v1/services/{service['id']}",
        json={"secret_env_delete": ["API_TOKEN"]},
    )
    assert deleted.status_code == 200
    assert deleted.json()["secret_env_keys"] == []
    assert (service["id"], "API_TOKEN") not in app_context.keychain.values

    client.patch(
        f"/api/v1/services/{service['id']}",
        json={"secret_env": {"OTHER": "another-secret"}},
    )
    assert client.delete(f"/api/v1/services/{service['id']}").status_code == 204
    assert not any(
        stored_service == service["id"]
        for stored_service, _key in app_context.keychain.values
    )


def test_keychain_failure_blocks_secret_storage(client, app_context):
    app_context.keychain.fail = True
    response = client.post(
        "/api/v1/services",
        json={"name": "No Keychain", "secret_env": {"TOKEN": "value"}},
    )
    assert response.status_code == 503
    assert "Keychain" in response.json()["detail"]
    assert client.get("/api/v1/services").json() == []
    app_context.keychain.fail = False
