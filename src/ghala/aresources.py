"""The async resources. Generated from resources.py by scripts/gen_async.py: do not edit by hand."""

from __future__ import annotations

from typing import Any, AsyncIterator, Dict, List, Optional, Sequence, Union

from ._core import Call, clean
from .models import Contact, LedgerEntry, Loose, Message, OtpSent, OtpVerified, SendResult, WalletBalance
from .pagination import AsyncPage


class _Resource:
    def __init__(self, client: Any) -> None:
        self._c = client


class Messages(_Resource):
    async def send(
        self,
        *,
        channel: str,
        to: Union[str, Sequence[str]],
        text: Optional[str] = None,
        template: Optional[Dict[str, Any]] = None,
        from_: Optional[str] = None,
        type: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        **extra: Any,
    ) -> SendResult:
        """One send for every channel: POST /v1/messages. `to` is one number or up to 1,000.

        SMS:       send(channel="sms", from_="MYSHOP", to="255712345678", text="Your order is ready.")
        WhatsApp:  send(channel="whatsapp", to=[...], template={"name": "order_update", "language": "en", "params": [...]})

        `type` is "text" when you give `text` and "template" when you give `template`. Pass an idempotency key
        tied to what you send for ("order-1042-ready"): a retry with the same key never sends twice. Without
        one the SDK makes a key and reuses it on its own retries. Other API fields go in as keyword arguments.
        """
        if type is None:
            type = "template" if template is not None else ("text" if text is not None else None)
        body = clean(
            {
                "channel": channel,
                "from": from_,
                "to": [to] if isinstance(to, str) else list(to),
                "type": type,
                "text": text,
                "template": template,
                **extra,
            }
        )
        return await self._c.run(
            Call(
                "POST", "/v1/messages", SendResult.from_raw, body=body, idempotent=True, idempotency_key=idempotency_key
            )
        )

    async def list(self, **query: Any) -> AsyncPage[Message]:
        """Message history, newest first. Filters: status, channel, phone, campaign_id, since, until, limit, cursor."""
        return await self._c.page("/v1/messages", query, Message.from_raw)

    def each(self, **query: Any) -> AsyncIterator[Message]:
        """Every message that matches, across pages."""
        return self._c.each("/v1/messages", query, Message.from_raw)

    async def get(self, id: str) -> Message:
        return await self._c.run(Call("GET", f"/v1/messages/{_seg(id)}", Message.from_raw))

    async def templates(self, **query: Any) -> Loose:
        """The WhatsApp templates you can send."""
        return await self._c.run(Call("GET", "/v1/messages/templates", Loose.from_raw, query=query))


class Otp(_Resource):
    async def send(
        self,
        *,
        identifier: str,
        channels: Optional[List[str]] = None,
        purpose: Optional[str] = None,
        ttl_seconds: Optional[int] = None,
        idempotency_key: Optional[str] = None,
        **extra: Any,
    ) -> OtpSent:
        """Sends a 6-digit code. Needs a key with otp:send."""
        body = clean(
            {"identifier": identifier, "channels": channels, "purpose": purpose, "ttl_seconds": ttl_seconds, **extra}
        )
        return await self._c.run(
            Call("POST", "/v1/otp", OtpSent.from_raw, body=body, idempotent=True, idempotency_key=idempotency_key)
        )

    async def resend(
        self,
        *,
        otp_id: Optional[str] = None,
        identifier: Optional[str] = None,
        purpose: Optional[str] = None,
        **extra: Any,
    ) -> OtpSent:
        """Sends the open code again, by otp_id or by identifier and purpose. Too soon is 429 resend_too_soon."""
        body = clean({"otp_id": otp_id, "identifier": identifier, "purpose": purpose, **extra})
        return await self._c.run(Call("POST", "/v1/otp/resend", OtpSent.from_raw, body=body))

    async def verify(
        self,
        *,
        code: str,
        otp_id: Optional[str] = None,
        identifier: Optional[str] = None,
        purpose: Optional[str] = None,
        **extra: Any,
    ) -> OtpVerified:
        """Checks a code. A wrong, expired or used code raises GhalaError with error_code "invalid_code"."""
        body = clean({"code": code, "otp_id": otp_id, "identifier": identifier, "purpose": purpose, **extra})
        return await self._c.run(Call("POST", "/v1/otp/verify", OtpVerified.from_raw, body=body))


class Contacts(_Resource):
    async def create(
        self,
        *,
        phone: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
        **extra: Any,
    ) -> Contact:
        """Creates a contact, or merges into the one with the same number. `was_created` tells the two apart."""
        body = clean({"phone": phone, "name": name, "email": email, "attributes": attributes, **extra})
        return await self._c.run(Call("POST", "/v1/contacts", _upserted, body=body))

    async def import_(self, *, contacts: List[Dict[str, Any]], **extra: Any) -> Loose:
        """Imports up to 10,000 rows. A row without a phone is reported in `failures`."""
        return await self._c.run(
            Call("POST", "/v1/contacts/import", Loose.from_raw, body=clean({"contacts": contacts, **extra}))
        )

    async def list(self, **query: Any) -> AsyncPage[Contact]:
        return await self._c.page("/v1/contacts", query, Contact.from_raw)

    def each(self, **query: Any) -> AsyncIterator[Contact]:
        return self._c.each("/v1/contacts", query, Contact.from_raw)

    async def get(self, id: str) -> Contact:
        return await self._c.run(Call("GET", f"/v1/contacts/{_seg(id)}", Contact.from_raw))

    async def update(
        self,
        id: str,
        *,
        phone: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
        **extra: Any,
    ) -> Contact:
        """Replaces the contact (PUT)."""
        body = clean({"phone": phone, "name": name, "email": email, "attributes": attributes, **extra})
        return await self._c.run(Call("PUT", f"/v1/contacts/{_seg(id)}", Contact.from_raw, body=body))

    async def delete(self, id: str) -> Loose:
        return await self._c.run(Call("DELETE", f"/v1/contacts/{_seg(id)}", Loose.from_raw))


class Wallet(_Resource):
    async def balance(self) -> WalletBalance:
        """The balance. Needs wallet:read. Money is an integer in minor units, in fields ending _minor."""
        return await self._c.run(Call("GET", "/v1/wallet", WalletBalance.from_raw))

    async def ledger(self, **query: Any) -> AsyncPage[LedgerEntry]:
        """Every charge and top-up, newest first."""
        return await self._c.page("/v1/wallet/ledger", query, LedgerEntry.from_raw)


def _upserted(raw: Dict[str, Any], meta: Any) -> Contact:
    return Contact.from_raw(raw, meta, upserted=True)


def _seg(value: str) -> str:
    from urllib.parse import quote

    return quote(str(value), safe="")
