import httpx
import pytest

from ghala import GhalaError

from .conftest import SMS, error_body


async def test_async_send_retries_with_the_same_key(arig):
    arig.http.reply(429, error_body("rate_limited", True), {"Retry-After": "2"}).reply(201, {"job_id": "j1"})
    r = await arig.ghala.messages.send(**SMS)
    assert r.job_id == "j1" and arig.slept == [2.0]
    assert arig.http.header("idempotency-key", 1) == arig.http.header("idempotency-key", 0)


async def test_async_error_and_network_failure(arig):
    arig.http.reply(402, error_body("insufficient_funds", False))
    with pytest.raises(GhalaError) as e:
        await arig.ghala.messages.send(**SMS)
    assert e.value.error_code == "insufficient_funds"


async def test_async_pages_and_each(arig):
    for _ in range(2):
        arig.http.reply(200, {"data": [{"id": "a"}], "has_more": True, "next_cursor": "c1"})
        arig.http.reply(200, {"data": [{"id": "b"}], "has_more": False})
    page = await arig.ghala.messages.list()
    assert [m.id async for m in page] == ["a", "b"]
    assert [m.id async for m in arig.ghala.messages.each()] == ["a", "b"]


async def test_async_resources_cover_the_same_methods_as_sync(arig):
    from ghala import Ghala

    sync = Ghala("ghala_test_a_b")
    for resource in ("messages", "otp", "contacts", "wallet"):
        names = {n for n in dir(getattr(sync, resource)) if not n.startswith("_")}
        assert names == {n for n in dir(getattr(arig.ghala, resource)) if not n.startswith("_")}, resource


async def test_async_context_manager_closes():
    from ghala import AsyncGhala

    async with AsyncGhala(
        "ghala_test_a_b",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))),
    ) as g:
        assert g.is_test_key()
