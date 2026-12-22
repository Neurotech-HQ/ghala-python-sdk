"""Errors. Every failed call raises a GhalaError: branch on `error_code`, never on the message."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class RateLimit:
    limit: int
    remaining: int
    resets_at: int  # Unix seconds


class GhalaError(Exception):
    """Raised for every failed call.

    SDK-side codes, when no answer came back: ``network_error``, ``timeout``, ``unknown``.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int,
        error_code: str = "unknown",
        retryable: bool = False,
        field: Optional[str] = None,
        request_id: Optional[str] = None,
        retry_after: Optional[int] = None,
        idempotency_key: Optional[str] = None,
        rate_limit: Optional[RateLimit] = None,
        raw: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        #: The HTTP status, or 0 when the request never got an answer.
        self.status = status
        #: The stable error code, such as ``insufficient_funds``.
        self.error_code = error_code
        #: True only when repeating the same request could work.
        self.retryable = retryable
        #: The input to mark, when the error names one.
        self.field = field
        #: Quote this to support.
        self.request_id = request_id
        #: Seconds to wait, on a rate limit.
        self.retry_after = retry_after
        #: The key the failed request used. Pass it back when you retry yourself.
        self.idempotency_key = idempotency_key
        self.rate_limit = rate_limit
        #: The decoded error body, when there was one.
        self.raw = raw

    def __str__(self) -> str:
        return f"{self.error_code}: {self.message}"

    @classmethod
    def from_response(
        cls,
        status: int,
        body: Any,
        *,
        request_id: Optional[str] = None,
        retry_after: Optional[int] = None,
        idempotency_key: Optional[str] = None,
        rate_limit: Optional[RateLimit] = None,
    ) -> GhalaError:
        envelope = body if isinstance(body, dict) else {}
        error: dict[str, Any] = envelope["error"] if isinstance(envelope.get("error"), dict) else {}
        kwargs = dict(
            status=status,
            error_code=str(error.get("code") or envelope.get("code") or "unknown"),
            retryable=error.get("retryable") is True,
            field=error.get("field") if isinstance(error.get("field"), str) else None,
            request_id=error.get("request_id") if isinstance(error.get("request_id"), str) else request_id,
            retry_after=retry_after,
            idempotency_key=idempotency_key,
            rate_limit=rate_limit,
            raw=body,
        )
        message = str(error.get("reason") or envelope.get("message") or f"Ghala answered HTTP {status}")
        if status in (401, 403):
            return GhalaAuthenticationError(message, **kwargs)
        if status == 429:
            return GhalaRateLimitError(message, **kwargs)
        return cls(message, **kwargs)


class GhalaAuthenticationError(GhalaError):
    """401 or 403: the key is missing, wrong, revoked, or lacks the scope."""


class GhalaRateLimitError(GhalaError):
    """429: slow down. `retry_after` says how long."""


class GhalaWebhookVerificationError(GhalaError):
    """A webhook delivery whose signature or timestamp does not check out."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status=0, error_code="webhook_verification")
