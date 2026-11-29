from __future__ import annotations


class DevHubError(Exception):
    status_code = 400
    code = "devhub_error"


class NotFoundError(DevHubError):
    status_code = 404
    code = "not_found"


class ConflictError(DevHubError):
    status_code = 409
    code = "conflict"


class ValidationError(DevHubError):
    status_code = 422
    code = "validation_error"


class ProcessIdentityError(ConflictError):
    code = "process_identity_mismatch"


class ProcessOperationError(DevHubError):
    status_code = 500
    code = "process_operation_failed"


class SecretStoreError(DevHubError):
    status_code = 503
    code = "secret_store_unavailable"
