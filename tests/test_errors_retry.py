import httpx
import pytest

from ghala import GhalaAuthenticationError, GhalaError, GhalaRateLimitError

from .conftest import SMS, error_body


def test_turns_the_envelope_into_a_typed_error(rig):
    rig.http.reply(402, error_body("insufficient_funds", False), {"Retry-After": "12"})
    with pytest.raises(GhalaError) as e:
        rig.ghala.messages.send(**SMS, idempotency_key="k-1")
    err = e.value
    assert (err.error_code, err.status, err.retryable, err.request_id, err.retry_after, err.idempotency_key) == (
        "insufficient_funds",
        402,
        False,
        "req_123",
        12,
        "k-1",
    )
    assert "insufficient_funds" in str(err)


def test_keeps_the_field(rig):
    rig.http.reply(400, error_body("unknown_field", False, field="too"))
    with pytest.raises(GhalaError) as e:
        rig.ghala.contacts.create(phone="1")
    assert e.value.field == "too"


def test_subclasses_for_auth_and_rate_limit(make):
    r = make(max_retries=0)
    r.http.reply(401, error_body("unauthorized", False)).reply(403, error_body("forbidden", False))
    r.http.reply(429, error_body("rate_limited", True))
    for expected in (GhalaAuthenticationError, GhalaAuthenticationError, GhalaRateLimitError):
        with pytest.raises(expected):
            r.ghala.wallet.balance()


def test_a_body_without_an_envelope_still_has_a_code(make):
    r = make(max_retries=0)
    r.http.reply(500, {"message": "boom"})
    with pytest.raises(GhalaError) as e:
        r.ghala.wallet.balance()
    assert (e.value.error_code, e.value.status, e.value.retryable) == ("unknown", 500, False)


def test_carries_the_rate_limit_on_a_failure(make):
    r = make(max_retries=0)
    r.http.reply(
        429,
        error_body("rate_limited", True),
        {
            "Retry-After": "5",
            "X-RateLimit-Limit": "600",
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": "1766318400",
        },
    )
    with pytest.raises(GhalaError) as e:
        r.ghala.contacts.get("c1")
    assert (e.value.rate_limit.limit, e.value.rate_limit.remaining, e.value.rate_limit.resets_at) == (
        600,
        0,
        1766318400,
    )
    assert e.value.retry_after == 5


def test_network_failure_and_timeout(make):
    r = make(max_retries=0)
    r.http.fail(httpx.ConnectError("down")).fail(httpx.ReadTimeout("slow"))
    with pytest.raises(GhalaError) as e1:
        r.ghala.wallet.balance()
    with pytest.raises(GhalaError) as e2:
        r.ghala.wallet.balance()
    assert (e1.value.error_code, e1.value.status, e1.value.retryable) == ("network_error", 0, True)
    assert e2.value.error_code == "timeout"


# --- retries ---


def test_repeats_a_retryable_send_with_the_same_key_after_the_pause_asked_for(rig):
    rig.http.reply(429, error_body("rate_limited", True), {"Retry-After": "3"}).reply(201, {"job_id": "j1"})
    result = rig.ghala.messages.send(**SMS)
    assert result.job_id == "j1" and len(rig.http.requests) == 2
    first = rig.http.header("idempotency-key", 0)
    assert first.startswith("ghala-py-") and len(first) == len("ghala-py-") + 32
    assert rig.http.header("idempotency-key", 1) == first
    assert rig.slept == [3.0]


def test_uses_a_key_you_give_as_is(rig):
    rig.http.reply(201, {"job_id": "j1"})
    rig.ghala.messages.send(**SMS, idempotency_key="order-1042-ready")
    assert rig.http.header("idempotency-key") == "order-1042-ready"


def test_does_not_repeat_a_non_retryable_error(rig):
    rig.http.reply(402, error_body("insufficient_funds", False))
    with pytest.raises(GhalaError):
        rig.ghala.messages.send(**SMS)
    assert len(rig.http.requests) == 1


def test_never_repeats_provider_unavailable_on_a_send(rig):
    rig.http.reply(503, error_body("provider_unavailable", True, type="unavailable"))
    with pytest.raises(GhalaError) as e:
        rig.ghala.messages.send(**SMS)
    assert e.value.error_code == "provider_unavailable" and len(rig.http.requests) == 1


def test_repeats_a_network_failure_on_a_send_with_the_same_key(rig):
    rig.http.fail(httpx.ConnectError("down")).reply(201, {"job_id": "j2"})
    rig.ghala.messages.send(**SMS)
    assert len(rig.http.requests) == 2
    assert rig.http.header("idempotency-key", 1) == rig.http.header("idempotency-key", 0)


def test_never_repeats_a_write_without_a_key(rig):
    rig.http.reply(429, error_body("rate_limited", True))
    with pytest.raises(GhalaError):
        rig.ghala.contacts.create(phone="255712345678")
    assert len(rig.http.requests) == 1


def test_repeats_a_read(rig):
    rig.http.reply(500, error_body("internal", True)).reply(200, {"wallet": {"balance_minor": 5}})
    assert rig.ghala.wallet.balance().balance_minor == 5
    assert len(rig.http.requests) == 2


def test_gives_up_after_the_limit(make):
    r = make(max_retries=2)
    for _ in range(3):
        r.http.reply(429, error_body("rate_limited", True))
    with pytest.raises(GhalaError):
        r.ghala.messages.send(**SMS)
    assert len(r.http.requests) == 3


def test_no_retries_when_set_to_zero(make):
    r = make(max_retries=0)
    r.http.reply(429, error_body("rate_limited", True))
    with pytest.raises(GhalaError):
        r.ghala.messages.send(**SMS)
    assert len(r.http.requests) == 1


@pytest.mark.parametrize("bad", ["", "x" * 256, "has space", "tab\there", "é"])
def test_refuses_a_bad_key_before_sending_anything(rig, bad):
    with pytest.raises(ValueError):
        rig.ghala.messages.send(**SMS, idempotency_key=bad)
    assert rig.http.requests == []
