from __future__ import annotations

import keyring
from keyring.errors import KeyringError

from app.core.errors import SecretStoreError

KEYCHAIN_SERVICE = "DevHub"


class KeychainManager:
    """Store sensitive environment variables in the macOS Keychain."""

    def __init__(self, service_name: str = KEYCHAIN_SERVICE):
        self.service_name = service_name

    @staticmethod
    def _account(service_id: str, key: str) -> str:
        return f"{service_id}:{key}"

    def set_secret(self, service_id: str, key: str, value: str) -> None:
        try:
            keyring.set_password(self.service_name, self._account(service_id, key), value)
        except KeyringError as exc:
            raise SecretStoreError(
                "macOS Keychain is unavailable; sensitive values cannot be saved"
            ) from exc
        except Exception as exc:  # keyring backends raise platform-specific errors
            raise SecretStoreError(
                f"failed to write sensitive value to macOS Keychain: {exc}"
            ) from exc

    def get_secret(self, service_id: str, key: str) -> str | None:
        try:
            return keyring.get_password(self.service_name, self._account(service_id, key))
        except KeyringError as exc:
            raise SecretStoreError(
                "macOS Keychain is unavailable; sensitive values cannot be read"
            ) from exc
        except Exception as exc:
            raise SecretStoreError(
                f"failed to read sensitive value from macOS Keychain: {exc}"
            ) from exc

    def delete_secret(self, service_id: str, key: str) -> None:
        try:
            keyring.delete_password(self.service_name, self._account(service_id, key))
        except keyring.errors.PasswordDeleteError:
            return
        except KeyringError as exc:
            raise SecretStoreError(
                "macOS Keychain is unavailable; sensitive value cannot be deleted"
            ) from exc
        except Exception as exc:
            raise SecretStoreError(
                f"failed to delete sensitive value from macOS Keychain: {exc}"
            ) from exc
