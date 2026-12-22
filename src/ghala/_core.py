"""Everything the sync and async clients share: building a request, reading an answer, deciding to retry."""

from __future__ import annotations

import json
import random
import re
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

from ._version import VERSION
from .errors import GhalaError, RateLimit
from .models import Meta

_KEY = re.compile(r"^[\x21-\x7e]{1,255}$")
_DIGITS = re.compile(r"^\d+$")


@dataclass(frozen=True)
class Call:
    """One API call, described. The resources build these, the clients run them."""

    method: str
    path: str
    parse: Callable[[Dict[str, Any], Meta], Any]
    query: Optional[Mapping[str, Any]] = None
    body: Optional[Dict[str, Any]] = None
    #: True for a send: carries an Idempotency-Key and is safe to repeat.
    idempotent: bool = False
    idempotency_key: Optional[str] = None


def resolve_key(given: Optional[str]) -> str:
    if given is None:
        return f"ghala-py-{uuid.uuid4().hex}"
    # 1 to 255 visible ASCII characters. An empty key would switch deduplication off.
    if not _KEY.match(given):
        raise ValueError("An idempotency key is 1 to 255 visible ASCII characters, with no spaces.")
    return given


def clean(params: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Drops None values. Names are the API's own, in snake_case."""
    return {k: v for k, v in (params or {}).items() if v is not None}


def query_pairs(query: Optional[Mapping[str, Any]]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for name, value in (query or {}).items():
        if value is None:
            continue
        out[name] = ("true" if value else "false") if isinstance(value, bool) else str(value)
    return out


def build_headers(api_key: str, key: Optional[str], has_body: bool) -> Dict[str, str]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": f"ghala-python/{VERSION}",
    }
    if has_body:
        headers["Content-Type"] = "application/json"
    if key is not None:
        headers["Idempotency-Key"] = key
    return headers


def _retry_after(headers: Mapping[str, str]) -> Optional[int]:
    v = headers.get("retry-after")
    return int(v) if v is not None and _DIGITS.match(v) else None


def _rate_limit(headers: Mapping[str, str]) -> Optional[RateLimit]:
    vals = [headers.get(h) for h in ("x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset")]
    if any(v is None or not _DIGITS.match(v) for v in vals):
        return None
    return RateLimit(int(vals[0]), int(vals[1]), int(vals[2]))  # type: ignore[arg-type]


MAX_BODY = 10_000_000
"""The most an answer may hold, in bytes. Ghala answers are small; more is refused, not read into memory."""


def check_size(size: int, status: int, key: Optional[str]) -> None:
    if size > MAX_BODY:
        raise GhalaError(
            "The answer is larger than the SDK accepts.",
            status=status,
            error_code="response_too_large",
            retryable=False,
            idempotency_key=key,
        )


def check_declared_size(headers: Mapping[str, str], status: int, key: Optional[str]) -> None:
    declared = headers.get("content-length", "")
    if declared.isascii() and declared.isdigit():
        check_size(int(declared), status, key)


def read_answer(status: int, headers: Mapping[str, str], text: str, key: Optional[str]) -> Tuple[Dict[str, Any], Meta]:
    """Turns an HTTP answer into (data, meta), or raises GhalaError. `headers` must be lower-cased."""
    request_id = headers.get("x-request-id")
    rate_limit = _rate_limit(headers)

    parsed: Any = {}
    if text != "":
        try:
            parsed = json.loads(text)
        except ValueError:
            raise GhalaError(
                f"Ghala answered with something that is not JSON (HTTP {status}).",
                status=status,
                error_code="unknown",
                retryable=status >= 500,
                request_id=request_id,
                idempotency_key=key,
                rate_limit=rate_limit,
            ) from None
    if 300 <= status < 400:
        # Never follow a redirect: it would send the key to another host. A base URL like http://... gets here.
        raise GhalaError(
            f"Ghala answered with a redirect (HTTP {status}). Check the base URL: it should be https://api.ghala.io.",
            status=status,
            error_code="unexpected_redirect",
            retryable=False,
            request_id=request_id,
            idempotency_key=key,
            rate_limit=rate_limit,
        )
    if status >= 400:
        raise GhalaError.from_response(
            status,
            parsed,
            request_id=request_id,
            retry_after=_retry_after(headers),
            idempotency_key=key,
            rate_limit=rate_limit,
        )
    data = parsed if isinstance(parsed, dict) else {}
    meta = Meta(
        status=status,
        request_id=request_id,
        idempotency_key=key,
        replayed=headers.get("idempotency-replayed", "").lower() == "true",
        rate_limit=rate_limit,
    )
    return data, meta


def network_error(cause: Exception, timed_out: bool, timeout: float, key: Optional[str]) -> GhalaError:
    if timed_out:
        return GhalaError(
            f"Ghala did not answer within {timeout:g} s.",
            status=0,
            error_code="timeout",
            retryable=True,
            idempotency_key=key,
        )
    return GhalaError(
        f"Could not reach Ghala: {cause}", status=0, error_code="network_error", retryable=True, idempotency_key=key
    )


def should_retry(call: Call, key: Optional[str], error: GhalaError, attempt: int, max_retries: int) -> bool:
    repeatable = call.method == "GET" or key is not None
    # provider_unavailable may mean the message went out. The key replays that answer, so asking again
    # gains nothing: look the message up instead, as the docs say.
    return repeatable and error.retryable and error.error_code != "provider_unavailable" and attempt < max_retries


def delay_seconds(attempt: int, retry_after: Optional[int]) -> float:
    if retry_after is not None:
        return float(min(retry_after, 60))
    return min(8.0, 0.5 * 2**attempt) + random.random() * 0.25
