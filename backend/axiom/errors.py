from __future__ import annotations

STATUS = {"bad_request": 400, "host_not_allowed": 403, "adapter_not_allowed": 403, "not_found": 404, "conflict": 409,
          "benchmark_manifest_mismatch": 409, "unsupported_media_type": 415, "validation_error": 422, "limit_exceeded": 422,
          "adapter_unreachable": 502, "provider_error": 502, "provider_not_configured": 503, "internal_error": 500}

class ApiError(Exception):
    def __init__(self, code: str, message: str, details: list[dict] | None = None):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details or []
        self.status = STATUS[code]
    def body(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, "details": self.details}}
