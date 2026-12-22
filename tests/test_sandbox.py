"""The real API, with a test key: nothing is charged to you and nothing is sent to a customer.

Needs GHALA_TEST_KEY (a ghala_test_ key). Tests that send also need GHALA_TEST_PHONE: with the real sandbox on,
SMS and WhatsApp really go out, so use a number you own. GHALA_TEST_FROM picks the sender (default GhalaTest).
GHALA_API_URL points the run at another host. Without the key every test here is skipped.
"""

import os
import secrets

import pytest

from ghala import Ghala, GhalaError

pytestmark = pytest.mark.sandbox

KEY = os.environ.get("GHALA_TEST_KEY", "")
PHONE = os.environ.get("GHALA_TEST_PHONE", "")
API_URL = os.environ.get("GHALA_API_URL") or None  # read before conftest clears it
FROM = os.environ.get("GHALA_TEST_FROM") or "GhalaTest"
SANDBOX_SKIPS = {"sandbox_cap_reached", "sandbox_recipient_cap_reached", "sandbox_paused", "otp_not_on"}


@pytest.fixture
def ghala():
    if not KEY:
        pytest.skip("Set GHALA_TEST_KEY to a ghala_test_ key to run this.")
    if not KEY.startswith("ghala_test_"):
        pytest.skip("GHALA_TEST_KEY must be a test key. A live key is never used here.")
    with Ghala(KEY, base_url=API_URL) as g:
        yield g


@pytest.fixture
def phone():
    if not PHONE:
        pytest.skip("Set GHALA_TEST_PHONE to a number you own to run the tests that send.")
    return PHONE


def sms(to, text="Ghala SDK sandbox check"):
    return dict(channel="sms", from_=FROM, to=to, text=text)


def guard(call):
    """A sandbox cap, a paused sandbox or a key without the scope is not a bug in the SDK: skip."""
    try:
        return call()
    except GhalaError as e:
        if e.error_code in SANDBOX_SKIPS:
            pytest.skip(f"The sandbox said {e.error_code}: {e.message}")
        if e.status == 403:
            pytest.skip(f"This test key lacks a scope for this call ({e.error_code}).")
        raise


def test_a_send_answers_and_a_replay_on_the_same_key_sends_nothing_new(ghala, phone):
    key = f"sdk-sandbox-{secrets.token_hex(8)}"
    first = guard(lambda: ghala.messages.send(**sms(phone), idempotency_key=key))
    again = ghala.messages.send(**sms(phone), idempotency_key=key)
    assert first.job_id and not first.meta.replayed and first.meta.idempotency_key == key
    assert first.meta.request_id and first.messages and first.messages[0].test is True
    assert again.job_id == first.job_id and again.meta.replayed is True


def test_the_same_key_with_a_different_body_is_refused(ghala, phone):
    key = f"sdk-sandbox-{secrets.token_hex(8)}"
    guard(lambda: ghala.messages.send(**sms(phone, "first"), idempotency_key=key))
    with pytest.raises(GhalaError) as e:
        ghala.messages.send(**sms(phone, "second"), idempotency_key=key)
    assert (e.value.error_code, e.value.status, e.value.retryable) == ("idempotency_key_reused", 409, False)


def test_an_unknown_field_is_refused_with_its_name(ghala):
    with pytest.raises(GhalaError) as e:
        ghala.messages.send(**sms("255700000000"), not_a_field=1)
    assert (e.value.status, e.value.error_code, e.value.retryable) == (400, "unknown_field", False)
    assert e.value.request_id


def test_a_sent_message_can_be_read_back_and_listed(ghala, phone):
    sent = guard(lambda: ghala.messages.send(**sms(phone)))
    message = ghala.messages.get(sent.messages[0].id)
    assert message.id == sent.messages[0].id and message.test is True
    page = ghala.messages.list(limit=5)
    assert len(page) >= 1 and page.meta.rate_limit is not None and page.meta.rate_limit.limit > 0


def test_a_wrong_otp_code_is_invalid_code(ghala, phone):
    sent = guard(lambda: ghala.otp.send(identifier=phone, channels=["sms"], purpose="sdk-sandbox"))
    assert sent.otp_id
    with pytest.raises(GhalaError) as e:
        ghala.otp.verify(otp_id=sent.otp_id, code="000000")
    assert (e.value.error_code, e.value.status) == ("invalid_code", 422)


def test_a_contact_is_created_merged_updated_read_and_deleted(ghala):
    # A made-up number, so no real person's contact is touched. Nothing is ever sent to it.
    number = f"255700{secrets.randbelow(1_000_000):06d}"
    created = guard(lambda: ghala.contacts.create(phone=number, name="SDK sandbox"))
    try:
        assert created.was_created is True and created.id
        merged = ghala.contacts.create(phone=number, name="SDK sandbox merged")
        assert merged.was_created is False and merged.id == created.id
        updated = ghala.contacts.update(created.id, phone=number, name="SDK sandbox renamed")
        assert updated.name == "SDK sandbox renamed"
        assert ghala.contacts.get(created.id).name == "SDK sandbox renamed"
    finally:
        ghala.contacts.delete(created.id)
    with pytest.raises(GhalaError) as e:
        ghala.contacts.get(created.id)
    assert e.value.status == 404


def test_the_wallet_answers(ghala):
    balance = guard(lambda: ghala.wallet.balance())
    assert balance.currency and balance.available_minor >= 0
    assert len(ghala.wallet.ledger(limit=3)) <= 3
