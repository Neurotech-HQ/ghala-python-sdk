"""Typed answers. Field names are the API's own, in snake_case.

Every answer also has ``.raw`` (everything the API sent, so a field added later is never lost) and ``.meta``
(status, request id, idempotency key, replay flag and rate limit). Neither shows in ``repr`` or equality.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any, Dict, List, Optional, Type, TypeVar

from .errors import RateLimit


@dataclass(frozen=True)
class Meta:
    status: int
    request_id: Optional[str] = None
    idempotency_key: Optional[str] = None
    #: True when Ghala answered from an earlier call with the same key and sent nothing new.
    replayed: bool = False
    rate_limit: Optional[RateLimit] = None


_EMPTY = Meta(status=0)

T = TypeVar("T", bound="Model")


@dataclass(frozen=True)
class Model:
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False, kw_only=True)
    meta: Meta = field(default=_EMPTY, repr=False, compare=False, kw_only=True)

    def __getitem__(self, key: str) -> Any:
        return self.raw[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.raw.get(key, default)

    @classmethod
    def _values(cls, raw: Dict[str, Any]) -> Dict[str, Any]:
        return {f.name: raw.get(f.name) for f in fields(cls) if f.name not in ("raw", "meta")}

    @classmethod
    def from_raw(cls: Type[T], raw: Dict[str, Any], meta: Meta) -> T:
        return cls(**cls._values(raw), raw=raw, meta=meta)


def _s(v: Any) -> str:
    return "" if v is None else str(v)


def _i(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _o(raw: Dict[str, Any], key: str) -> Optional[str]:
    return None if raw.get(key) is None else str(raw[key])


def _rows(raw: Dict[str, Any], key: str) -> List[Any]:
    v = raw.get(key)
    return v if isinstance(v, list) else []


def _strs(v: Any) -> List[str]:
    return [str(x) for x in v] if isinstance(v, list) else []


@dataclass(frozen=True)
class Message(Model):
    id: str = ""
    phone: str = ""
    channel: str = ""
    status: str = ""
    direction: str = ""
    body: Optional[str] = None
    sender: Optional[str] = None  # the API's `from`
    parts: int = 0
    price_minor: int = 0
    test: bool = False
    sandbox: bool = False
    error: Optional[str] = None
    campaign_id: Optional[str] = None
    request_id: Optional[str] = None
    provider_message_id: Optional[str] = None
    created_at: Optional[str] = None
    submitted_at: Optional[str] = None
    delivered_at: Optional[str] = None
    read_at: Optional[str] = None
    failed_at: Optional[str] = None

    @classmethod
    def from_raw(cls, raw: Dict[str, Any], meta: Meta) -> Message:
        return cls(
            id=_s(raw.get("id")),
            phone=_s(raw.get("phone")),
            channel=_s(raw.get("channel")),
            status=_s(raw.get("status")),
            direction=_s(raw.get("direction")),
            body=_o(raw, "body"),
            sender=_o(raw, "from") or _o(raw, "sender_id"),
            parts=_i(raw.get("parts")),
            price_minor=_i(raw.get("price_minor")),
            test=raw.get("test") is True,
            sandbox=raw.get("sandbox") is True,
            error=_o(raw, "error"),
            campaign_id=_o(raw, "campaign_id"),
            request_id=_o(raw, "request_id"),
            provider_message_id=_o(raw, "provider_message_id"),
            created_at=_o(raw, "created_at"),
            submitted_at=_o(raw, "submitted_at"),
            delivered_at=_o(raw, "delivered_at"),
            read_at=_o(raw, "read_at"),
            failed_at=_o(raw, "failed_at"),
            raw=raw,
            meta=meta,
        )

    def is_delivered(self) -> bool:
        return self.status in ("delivered", "read")

    def is_failed(self) -> bool:
        return self.status in ("failed", "expired")


@dataclass(frozen=True)
class SendResult(Model):
    job_id: str = ""
    status: str = ""
    messages: List[Message] = field(default_factory=list)
    invalid: List[str] = field(default_factory=list)
    suppressed: List[str] = field(default_factory=list)
    duplicates: List[str] = field(default_factory=list)
    parts: int = 0
    charged_minor: int = 0

    @classmethod
    def from_raw(cls, raw: Dict[str, Any], meta: Meta) -> SendResult:
        rows = _rows(raw, "messages")
        return cls(
            job_id=_s(raw.get("job_id")),
            status=_s(raw.get("status")),
            messages=[Message.from_raw(r if isinstance(r, dict) else {}, meta) for r in rows],
            invalid=_strs(raw.get("invalid")),
            suppressed=_strs(raw.get("suppressed")),
            duplicates=_strs(raw.get("duplicates")),
            parts=_i(raw.get("parts")),
            charged_minor=_i(raw.get("charged_minor")),
            raw=raw,
            meta=meta,
        )


@dataclass(frozen=True)
class Contact(Model):
    id: str = ""
    phone: str = ""
    name: Optional[str] = None
    email: Optional[str] = None
    attributes: Dict[str, Any] = field(default_factory=dict)
    opted_in_at: Optional[str] = None
    opt_in_source: Optional[str] = None
    suppression: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    #: Set by ``contacts.create``: True when a new contact was made, False when it merged into one.
    was_created: Optional[bool] = field(default=None, compare=False)

    @classmethod
    def from_raw(cls, raw: Dict[str, Any], meta: Meta, *, upserted: bool = False) -> Contact:
        return cls(
            id=_s(raw.get("id")),
            phone=_s(raw.get("phone")),
            name=_o(raw, "name"),
            email=_o(raw, "email"),
            attributes=raw["attributes"] if isinstance(raw.get("attributes"), dict) else {},
            opted_in_at=_o(raw, "opted_in_at"),
            opt_in_source=_o(raw, "opt_in_source"),
            suppression=_o(raw, "suppression"),
            created_at=_o(raw, "created_at"),
            updated_at=_o(raw, "updated_at"),
            was_created=(meta.status == 201) if upserted else None,
            raw=raw,
            meta=meta,
        )


@dataclass(frozen=True)
class OtpSent(Model):
    otp_id: str = ""
    expires_at: str = ""
    channels: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_raw(cls, raw: Dict[str, Any], meta: Meta) -> OtpSent:
        rows = _rows(raw, "channels")
        return cls(
            otp_id=_s(raw.get("otp_id")),
            expires_at=_s(raw.get("expires_at")),
            channels=[r for r in rows if isinstance(r, dict)],
            raw=raw,
            meta=meta,
        )


@dataclass(frozen=True)
class OtpVerified(Model):
    otp_id: str = ""
    verified: bool = False
    purpose: str = ""
    identifier: str = ""
    channel: str = ""
    verified_at: str = ""

    @classmethod
    def from_raw(cls, raw: Dict[str, Any], meta: Meta) -> OtpVerified:
        return cls(
            otp_id=_s(raw.get("otp_id")),
            verified=raw.get("verified") is True,
            purpose=_s(raw.get("purpose")),
            identifier=_s(raw.get("identifier")),
            channel=_s(raw.get("channel")),
            verified_at=_s(raw.get("verified_at")),
            raw=raw,
            meta=meta,
        )


@dataclass(frozen=True)
class WalletBalance(Model):
    currency: str = ""
    balance_minor: int = 0
    reserved_minor: int = 0
    available_minor: int = 0
    rate_minor_per_part: int = 0

    @classmethod
    def from_raw(cls, raw: Dict[str, Any], meta: Meta) -> WalletBalance:
        w = raw["wallet"] if isinstance(raw.get("wallet"), dict) else {}
        return cls(
            currency=_s(w.get("currency")),
            balance_minor=_i(w.get("balance_minor")),
            reserved_minor=_i(w.get("reserved_minor")),
            available_minor=_i(w.get("available_minor")),
            rate_minor_per_part=_i(raw.get("rate_minor_per_part")),
            raw=raw,
            meta=meta,
        )


@dataclass(frozen=True)
class LedgerEntry(Model):
    id: str = ""
    kind: str = ""
    amount_minor: int = 0
    balance_after_minor: int = 0
    memo: Optional[str] = None
    reference_type: Optional[str] = None
    reference_id: Optional[str] = None
    created_at: Optional[str] = None

    @classmethod
    def from_raw(cls, raw: Dict[str, Any], meta: Meta) -> LedgerEntry:
        return cls(
            id=_s(raw.get("id")),
            kind=_s(raw.get("kind")),
            amount_minor=_i(raw.get("amount_minor")),
            balance_after_minor=_i(raw.get("balance_after_minor")),
            memo=_o(raw, "memo"),
            reference_type=_o(raw, "reference_type"),
            reference_id=_o(raw, "reference_id"),
            created_at=_o(raw, "created_at"),
            raw=raw,
            meta=meta,
        )


@dataclass(frozen=True)
class Loose(Model):
    """Answers the SDK does not type (templates, imports, deletes): read them from ``raw`` or by key."""

    @classmethod
    def from_raw(cls, raw: Dict[str, Any], meta: Meta) -> Loose:
        return cls(raw=raw, meta=meta)
