from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx
import pytest

from ghala import AsyncGhala, Ghala

KEY = "ghala_test_abc123_secretsecretsecret"
SMS = dict(channel="sms", from_="ACME", to="255712345678", text="Hi")


@dataclass
class Fake:
    """Answers from a queue and records every request. No network. Serves the sync and the async client."""

    queue: List[Any] = field(default_factory=list)
    requests: List[httpx.Request] = field(default_factory=list)

    def reply(self, status: int, body: Any = None, headers: Optional[Dict[str, str]] = None) -> Fake:
        content = b"" if body is None else json.dumps(body).encode()
        self.queue.append(httpx.Response(status, content=content, headers=headers or {}))
        return self

    def reply_raw(self, status: int, text: str) -> Fake:
        self.queue.append(httpx.Response(status, content=text.encode()))
        return self

    def fail(self, error: Exception) -> Fake:
        self.queue.append(error)
        return self

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.queue:
            raise AssertionError(f"Fake has no answer queued for {request.method} {request.url}")
        nxt = self.queue.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    def json(self, index: int = 0) -> Dict[str, Any]:
        return json.loads(self.requests[index].content)

    def header(self, name: str, index: int = 0) -> Optional[str]:
        return self.requests[index].headers.get(name)


@dataclass
class Rig:
    http: Fake
    ghala: Ghala
    slept: List[float]


def make_rig(**options: Any) -> Rig:
    fake = Fake()
    slept: List[float] = []
    options.setdefault("api_key", KEY)
    options.setdefault("sleep", slept.append)
    ghala = Ghala(http_client=httpx.Client(transport=httpx.MockTransport(fake)), **options)
    return Rig(fake, ghala, slept)


@pytest.fixture
def rig() -> Rig:
    return make_rig()


@pytest.fixture
def make():
    return make_rig


@dataclass
class ARig:
    http: Fake
    ghala: AsyncGhala
    slept: List[float]


@pytest.fixture
def arig() -> ARig:
    fake = Fake()
    slept: List[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    ghala = AsyncGhala(KEY, http_client=httpx.AsyncClient(transport=httpx.MockTransport(fake)), sleep=sleep)
    return ARig(fake, ghala, slept)


def error_body(code: str, retryable: bool, **extra: Any) -> Dict[str, Any]:
    return {
        "code": code,
        "message": "reason text",
        "error": {
            "type": "invalid",
            "code": code,
            "reason": "reason text",
            "retryable": retryable,
            "request_id": "req_123",
            **extra,
        },
    }


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GHALA_KEY", raising=False)
    monkeypatch.delenv("GHALA_API_URL", raising=False)
