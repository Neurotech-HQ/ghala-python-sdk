from __future__ import annotations

import asyncio
import os
import re
import time
from typing import Any, AsyncIterator, Callable, Dict, Iterator, Mapping, Optional

import httpx

from . import _core
from ._core import Call
from .aresources import Contacts as AsyncContacts
from .aresources import Messages as AsyncMessages
from .aresources import Otp as AsyncOtp
from .aresources import Wallet as AsyncWallet
from .errors import GhalaError
from .models import Meta
from .pagination import AsyncPage, Page, read_page
from .resources import Contacts, Messages, Otp, Wallet

DEFAULT_BASE_URL = "https://api.ghala.io"


def _setup(api_key: Optional[str], base_url: Optional[str]) -> tuple:
    key = (api_key or os.environ.get("GHALA_KEY") or "").strip()
    if not key:
        raise ValueError("No Ghala key. Pass one, or set the GHALA_KEY environment variable.")
    # Visible ASCII only: a space, a newline or a control character would let a key break out of its header.
    if not re.fullmatch(r"[\x21-\x7e]+", key):
        raise ValueError("The Ghala key has a space, a newline or another character it cannot hold. Check it.")
    url = (base_url or os.environ.get("GHALA_API_URL") or DEFAULT_BASE_URL).rstrip("/")
    _assert_secure(url)
    return _Secret(key), url


def _assert_secure(url: str) -> None:
    """The key goes in a header on every call, so it only travels over https. Loopback is allowed for local testing."""
    from urllib.parse import urlsplit

    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        raise ValueError(f"The Ghala base URL is not a valid URL: {url}") from None
    loopback = host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")
    if parts.scheme == "https" and host:
        return
    if parts.scheme == "http" and loopback:
        return
    raise ValueError(
        "The Ghala base URL must be https, so the key is never sent in clear text. http is only allowed for localhost."
    )


class _Secret:
    """Holds the key so vars(client), repr and logs show only a masked form."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return f"{self._value[:15]}..."

    __str__ = __repr__

    def __reduce__(self) -> Any:
        raise TypeError("A Ghala key is not picklable.")


class _ClientBase:
    _api_key: _Secret
    base_url: str
    timeout: float
    max_retries: int

    def is_test_key(self) -> bool:
        """True for a ghala_test_ key, which sends through the sandbox and costs nothing."""
        return self._api_key.reveal().startswith("ghala_test_")

    def _prepare(self, call: Call) -> tuple:
        key = _core.resolve_key(call.idempotency_key) if call.idempotent else None
        headers = _core.build_headers(self._api_key.reveal(), key, call.body is not None)
        return key, headers, self.base_url + call.path

    def __repr__(self) -> str:
        return f"{type(self).__name__}(base_url={self.base_url!r}, key={self._api_key!r})"

    def __getstate__(self) -> Dict[str, Any]:
        raise TypeError("A Ghala client holds your key and is not picklable.")


class Ghala(_ClientBase):
    """The Ghala client. The key comes from `api_key`, or from the GHALA_KEY environment variable.

    ghala = Ghala()
    ghala.messages.send(channel="sms", from_="MYSHOP", to="255712345678", text="Your order is ready.",
                        idempotency_key="order-1042-ready")
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        max_retries: int = 2,
        http_client: Optional[httpx.Client] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._api_key, self.base_url = _setup(api_key, base_url)
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self._sleep = sleep
        self._http = http_client or httpx.Client(timeout=timeout, follow_redirects=False)
        self.messages = Messages(self)
        self.otp = Otp(self)
        self.contacts = Contacts(self)
        self.wallet = Wallet(self)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Ghala:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def run(self, call: Call) -> Any:
        key, headers, url = self._prepare(call)
        attempt = 0
        while True:
            try:
                data, meta = self._once(call, url, headers, key)
                return call.parse(data, meta)
            except GhalaError as error:
                if not _core.should_retry(call, key, error, attempt, self.max_retries):
                    raise
                self._sleep(_core.delay_seconds(attempt, error.retry_after))
                attempt += 1

    def _once(self, call: Call, url: str, headers: Dict[str, str], key: Optional[str]) -> tuple:
        try:
            with self._http.stream(
                call.method,
                url,
                headers=headers,
                params=_core.query_pairs(call.query) or None,
                content=None if call.body is None else _json(call.body),
                timeout=self.timeout,
            ) as response:
                answer_headers = _lower(response.headers)
                _core.check_declared_size(answer_headers, response.status_code, key)
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    _core.check_size(len(body), response.status_code, key)
                status = response.status_code
        except httpx.TimeoutException as cause:
            raise _core.network_error(cause, True, self.timeout, key) from cause
        except httpx.HTTPError as cause:
            raise _core.network_error(cause, False, self.timeout, key) from cause
        return _core.read_answer(status, answer_headers, body.decode("utf-8", errors="replace"), key)

    def page(self, path: str, query: Mapping[str, Any], convert: Callable[[dict, Meta], Any]) -> Page:
        def build(q: Mapping[str, Any]) -> Page:
            data, meta = self.run(Call("GET", path, lambda d, m: (d, m), query=q))
            items, has_more, cursor = read_page(data, meta, convert)
            return Page(items, has_more, cursor, meta, lambda c: build({**q, "cursor": c}))

        return build(dict(query))

    def each(self, path: str, query: Mapping[str, Any], convert: Callable[[dict, Meta], Any]) -> Iterator[Any]:
        return iter(self.page(path, query, convert))


class AsyncGhala(_ClientBase):
    """The same client for asyncio. Every call is awaited; `async for` walks a page and the pages after it."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        max_retries: int = 2,
        http_client: Optional[httpx.AsyncClient] = None,
        sleep: Optional[Callable[[float], Any]] = None,
    ) -> None:
        self._api_key, self.base_url = _setup(api_key, base_url)
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self._sleep = sleep or asyncio.sleep
        self._http = http_client or httpx.AsyncClient(timeout=timeout, follow_redirects=False)
        self.messages = AsyncMessages(self)
        self.otp = AsyncOtp(self)
        self.contacts = AsyncContacts(self)
        self.wallet = AsyncWallet(self)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> AsyncGhala:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def run(self, call: Call) -> Any:
        key, headers, url = self._prepare(call)
        attempt = 0
        while True:
            try:
                data, meta = await self._once(call, url, headers, key)
                return call.parse(data, meta)
            except GhalaError as error:
                if not _core.should_retry(call, key, error, attempt, self.max_retries):
                    raise
                await self._sleep(_core.delay_seconds(attempt, error.retry_after))
                attempt += 1

    async def _once(self, call: Call, url: str, headers: Dict[str, str], key: Optional[str]) -> tuple:
        try:
            async with self._http.stream(
                call.method,
                url,
                headers=headers,
                params=_core.query_pairs(call.query) or None,
                content=None if call.body is None else _json(call.body),
                timeout=self.timeout,
            ) as response:
                answer_headers = _lower(response.headers)
                _core.check_declared_size(answer_headers, response.status_code, key)
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    _core.check_size(len(body), response.status_code, key)
                status = response.status_code
        except httpx.TimeoutException as cause:
            raise _core.network_error(cause, True, self.timeout, key) from cause
        except httpx.HTTPError as cause:
            raise _core.network_error(cause, False, self.timeout, key) from cause
        return _core.read_answer(status, answer_headers, body.decode("utf-8", errors="replace"), key)

    async def page(self, path: str, query: Mapping[str, Any], convert: Callable[[dict, Meta], Any]) -> AsyncPage:
        async def build(q: Mapping[str, Any]) -> AsyncPage:
            data, meta = await self.run(Call("GET", path, lambda d, m: (d, m), query=q))
            items, has_more, cursor = read_page(data, meta, convert)
            return AsyncPage(items, has_more, cursor, meta, lambda c: build({**q, "cursor": c}))

        return await build(dict(query))

    async def each(
        self, path: str, query: Mapping[str, Any], convert: Callable[[dict, Meta], Any]
    ) -> AsyncIterator[Any]:
        async for item in await self.page(path, query, convert):
            yield item


def _json(body: Dict[str, Any]) -> bytes:
    import json

    return json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _lower(headers: httpx.Headers) -> Dict[str, str]:
    return {k.lower(): v for k, v in headers.items()}
