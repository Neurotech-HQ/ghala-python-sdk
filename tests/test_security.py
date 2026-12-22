import pickle
import traceback

import httpx
import pytest

from ghala import AsyncGhala, Ghala, GhalaError, GhalaWebhookVerificationError, verify_webhook

from .conftest import SMS, Fake, error_body

KEY = "ghala_test_sekret_k3y_value"
CODE = "918" + "273"  # built, so the test file itself never holds the literal


def client(fake: Fake) -> Ghala:
    return Ghala(KEY, http_client=httpx.Client(transport=httpx.MockTransport(fake)), sleep=lambda s: None)


def test_no_dump_of_the_client_shows_the_key():
    g = client(Fake())
    seen = "\n".join(
        [repr(g), str(g), repr(vars(g)), repr(g.__dict__), repr(g.messages), repr(vars(g.messages)), repr(g._api_key)]
    )
    assert "sekret_k3y_value" not in seen


def test_the_key_is_not_picklable():
    with pytest.raises(TypeError):
        pickle.dumps(client(Fake())._api_key)


def test_the_key_still_goes_in_the_authorization_header():
    fake = Fake().reply(200, {"wallet": {"currency": "TZS"}})
    client(fake).wallet.balance()
    assert fake.header("authorization") == f"Bearer {KEY}"


def test_an_error_never_carries_the_key_or_the_request_content():
    fake = Fake().reply(422, error_body("invalid_code", False))
    with pytest.raises(GhalaError) as e:
        client(fake).otp.verify(to="255700000001", code=CODE)
    seen = " ".join([str(e.value), repr(e.value), repr(vars(e.value)), "".join(traceback.format_exception(e.value))])
    assert "sekret_k3y_value" not in seen
    assert CODE not in seen


def test_a_send_error_does_not_echo_the_message_text():
    fake = Fake().reply(400, error_body("unknown_field", False))
    with pytest.raises(GhalaError) as e:
        client(fake).messages.send(**{**SMS, "text": "private words 55123"}, idempotency_key="k-9")
    assert "private words" not in repr(vars(e.value)) + str(e.value)


@pytest.mark.parametrize(
    "key", ["ghala_test_a b", "ghala_test_a\nX-Evil: 1", "ghala_test_a\rb", "ghala_test_a\tb", "ghala_test_é"]
)
def test_refuses_a_key_that_could_break_a_header(key):
    with pytest.raises(ValueError):
        Ghala(key)


def test_a_trailing_newline_from_an_env_file_is_trimmed():
    fake = Fake().reply(200, {"wallet": {"currency": "TZS"}})
    Ghala("ghala_test_abc\n", http_client=httpx.Client(transport=httpx.MockTransport(fake))).wallet.balance()
    assert fake.header("authorization") == "Bearer ghala_test_abc"


def test_an_id_with_path_characters_cannot_change_the_path():
    fake = Fake().reply(200, {"id": "x"}).reply(200, {"id": "x"}).reply(204)
    g = client(fake)
    g.messages.get("../wallet")
    g.contacts.get("x?y=z")
    g.contacts.delete("a/b#c")
    paths = [r.url.raw_path.decode() for r in fake.requests]
    assert paths == ["/v1/messages/..%2Fwallet", "/v1/contacts/x%3Fy%3Dz", "/v1/contacts/a%2Fb%23c"]


def test_refuses_an_idempotency_key_that_could_break_a_header():
    with pytest.raises(ValueError):
        client(Fake()).messages.send(**SMS, idempotency_key="k1\r\nX-Evil: 1")


def test_refuses_an_answer_larger_than_the_limit_by_its_declared_size():
    fake = Fake().reply(200, {"ok": True}, {"Content-Length": "20000000"})
    # httpx checks the declared length against the body, so build the answer by hand.
    fake.queue[0] = httpx.Response(200, headers={"Content-Length": "20000000"}, stream=httpx.ByteStream(b"{}"))
    with pytest.raises(GhalaError) as e:
        client(fake).wallet.balance()
    assert e.value.error_code == "response_too_large" and e.value.retryable is False


def test_refuses_an_answer_larger_than_the_limit_by_what_it_streams():
    class Big(httpx.SyncByteStream):
        def __iter__(self):
            for _ in range(12):
                yield b"a" * 1_000_000

    fake = Fake()
    fake.queue.append(httpx.Response(200, stream=Big()))
    with pytest.raises(GhalaError) as e:
        client(fake).wallet.balance()
    assert e.value.error_code == "response_too_large"


@pytest.mark.parametrize("text", ['"just a string"', "12", "null", "\x00\ufffd not json"])
def test_a_body_that_is_not_an_object_is_an_error_or_empty_never_a_crash(text):
    fake = Fake().reply_raw(200, text)
    try:
        client(fake).wallet.balance()
    except GhalaError:
        pass


def test_an_answer_with_invalid_utf8_is_not_a_crash():
    fake = Fake()
    fake.queue.append(httpx.Response(200, content=b"\xff\xfe\xfa"))
    try:
        client(fake).wallet.balance()
    except GhalaError:
        pass


def test_the_async_client_also_caps_the_answer():
    import asyncio

    class Big(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(12):
                yield b"a" * 1_000_000

    def handler(request):
        return httpx.Response(200, stream=Big())

    async def go():
        async with AsyncGhala(KEY, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))) as g:
            await g.wallet.balance()

    with pytest.raises(GhalaError) as e:
        asyncio.run(go())
    assert e.value.error_code == "response_too_large"


def test_a_webhook_timestamp_with_non_ascii_digits_fails_closed():
    with pytest.raises(GhalaWebhookVerificationError):
        verify_webhook("{}", {"X-Ghala-Timestamp": "²³", "X-Ghala-Signature": "sha256=x"}, "whsec_x")
    with pytest.raises(GhalaWebhookVerificationError):
        verify_webhook("{}", {"X-Ghala-Timestamp": "١٢٣", "X-Ghala-Signature": "sha256=x"}, "whsec_x")
