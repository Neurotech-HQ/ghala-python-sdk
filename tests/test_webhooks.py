import pytest

from ghala import GhalaWebhookVerificationError, verify_webhook

SECRET = "whsec_test_secret"
TIMESTAMP = "1764352602"
BODY = (
    '{"event":"message.delivered","occurred_at":"2026-11-28T17:54:53.338Z","data":{"id":"beed6233-06e0-4805-aba8-'
    'c506fe88ab88","status":"delivered","channel":"sms","to":"255712345678","test":true}}'
)
# Computed apart from this SDK, with Python's hmac, over "{timestamp}.{body}". The PHP and JS SDKs use the same one.
SIGNATURE = "sha256=c75bf14e965381f946d555b3b2c29686f6dbb8b3929cab5b20f9c0f10097216d"


def headers():
    return {
        "X-Ghala-Event": "message.delivered",
        "X-Ghala-Delivery": "4b65e28e-7b5b-41ab-bd1c-618fbb7adc58",
        "X-Ghala-Timestamp": TIMESTAMP,
        "X-Ghala-Signature": SIGNATURE,
    }


def verify(**over):
    args = dict(raw_body=BODY, headers=headers(), secret=SECRET, now=1764352700)
    args.update(over)
    return verify_webhook(**args)


def test_parses_a_valid_delivery():
    e = verify()
    assert (e.type, e.delivery_id, e.id, e.test, e.occurred_at) == (
        "message.delivered",
        "4b65e28e-7b5b-41ab-bd1c-618fbb7adc58",
        "beed6233-06e0-4805-aba8-c506fe88ab88",
        True,
        "2026-11-28T17:54:53.338Z",
    )
    assert e.data["status"] == "delivered"


def test_takes_bytes_and_any_header_casing():
    assert verify(raw_body=BODY.encode()).type == "message.delivered"
    assert verify(headers={k.lower(): v for k, v in headers().items()}).type == "message.delivered"


def test_refuses_a_changed_or_reencoded_body():
    import json

    with pytest.raises(GhalaWebhookVerificationError):
        verify(raw_body=BODY.replace("delivered", "failed"))
    with pytest.raises(GhalaWebhookVerificationError, match="signature"):
        verify(raw_body=json.dumps(json.loads(BODY), indent=2))


def test_refuses_a_wrong_or_missing_secret():
    with pytest.raises(GhalaWebhookVerificationError):
        verify(secret="whsec_other")
    with pytest.raises(GhalaWebhookVerificationError, match="signing secret"):
        verify(secret="")


def test_timestamp_tolerance_and_its_edge():
    with pytest.raises(GhalaWebhookVerificationError, match="too old"):
        verify(now=1764352602 + 301)
    assert verify(now=1764352602 + 300).type == "message.delivered"
    with pytest.raises(GhalaWebhookVerificationError, match="too old"):
        verify(now=1764352602 - 301)


def test_missing_or_bad_headers():
    h = headers()
    del h["X-Ghala-Signature"]
    with pytest.raises(GhalaWebhookVerificationError):
        verify(headers=h)
    with pytest.raises(GhalaWebhookVerificationError, match="Timestamp"):
        verify(headers={**headers(), "X-Ghala-Timestamp": "soon"})
    with pytest.raises(GhalaWebhookVerificationError):
        verify(headers={})
    with pytest.raises(GhalaWebhookVerificationError):
        verify(headers={**headers(), "X-Ghala-Signature": "sha256=abc"})
