from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, Union

from .errors import GhalaWebhookVerificationError


@dataclass(frozen=True)
class WebhookEvent:
    """A verified delivery."""

    #: message.queued, message.sent, message.delivered, message.read, message.failed, message.expired,
    #: message.unknown, message.received or wallet.topped_up.
    type: str
    #: The same on every retry of a delivery: dedupe on it.
    delivery_id: str
    occurred_at: Optional[str]
    #: The event's body as Ghala sent it.
    data: Dict[str, Any] = field(default_factory=dict)
    #: The message, or top-up, the event is about.
    id: Optional[str] = None
    #: True when a test key sent the message.
    test: bool = False


def verify_webhook(
    raw_body: Union[str, bytes],
    headers: Mapping[str, str],
    secret: str,
    *,
    tolerance_seconds: int = 300,
    now: Optional[float] = None,
) -> WebhookEvent:
    """Checks that a delivery came from Ghala and returns it parsed.

    ``raw_body`` is the exact bytes you received. Never parse and re-encode the JSON first: that changes the
    bytes and breaks the signature. Raises GhalaWebhookVerificationError otherwise.
    """
    h = {k.lower(): v for k, v in headers.items()}
    timestamp = h.get("x-ghala-timestamp", "")
    signature = h.get("x-ghala-signature", "")
    current = time.time() if now is None else now

    if not secret:
        raise GhalaWebhookVerificationError(
            "No webhook signing secret. It starts with whsec_ and is shown once in the dashboard."
        )
    if not (timestamp.isascii() and timestamp.isdigit()):
        raise GhalaWebhookVerificationError("The delivery has no valid X-Ghala-Timestamp header.")
    if abs(current - int(timestamp)) > tolerance_seconds:
        raise GhalaWebhookVerificationError("The delivery is too old, or the clock differs. It may be a replay.")

    body = raw_body.encode("utf-8") if isinstance(raw_body, str) else bytes(raw_body)
    # The key is the whole secret, whsec_ included, over "{timestamp}.{raw body}".
    expected = "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        raise GhalaWebhookVerificationError(
            "The signature does not match. Check the secret and that you passed the raw body."
        )

    try:
        payload = json.loads(body)
    except ValueError:
        raise GhalaWebhookVerificationError("The delivery body is not JSON.") from None
    if not isinstance(payload, dict):
        raise GhalaWebhookVerificationError("The delivery body is not an object.")

    data = payload["data"] if isinstance(payload.get("data"), dict) else {}
    occurred = payload.get("occurred_at")
    return WebhookEvent(
        type=h.get("x-ghala-event") or str(payload.get("event", "")),
        delivery_id=h.get("x-ghala-delivery", ""),
        occurred_at=occurred if isinstance(occurred, str) else None,
        data=data,
        id=None if data.get("id") is None else str(data["id"]),
        test=data.get("test") is True,
    )
