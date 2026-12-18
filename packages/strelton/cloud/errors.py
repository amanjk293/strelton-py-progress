from __future__ import annotations

from typing import Optional


class CloudError(Exception):
    status = 400
    code = "bad_request"

    def __init__(
        self,
        message: str,
        *,
        retry_after: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "ok": False,
            "code": self.code,
            "message": self.message,
        }
        if self.retry_after is not None:
            payload["retry_after"] = self.retry_after
        return payload


class AuthenticationError(CloudError):
    status = 401
    code = "unauthenticated"


class AuthorizationError(CloudError):
    status = 403
    code = "forbidden"


class NotFoundError(CloudError):
    status = 404
    code = "not_found"


class ConflictError(CloudError):
    status = 409
    code = "conflict"


class RegionMismatchError(CloudError):
    status = 409
    code = "region_mismatch"


class PayloadTooLargeError(CloudError):
    status = 413
    code = "payload_too_large"


class RateLimitedError(CloudError):
    status = 429
    code = "rate_limited"


class UnsupportedPlanError(CloudError):
    status = 400
    code = "unsupported_plan"


class UnknownRegionError(CloudError):
    status = 400
    code = "unknown_region"


__all__ = [
    "AuthenticationError",
    "AuthorizationError",
    "CloudError",
    "ConflictError",
    "NotFoundError",
    "PayloadTooLargeError",
    "RateLimitedError",
    "RegionMismatchError",
    "UnknownRegionError",
    "UnsupportedPlanError",
]
