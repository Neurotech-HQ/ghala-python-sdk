import dataclasses

import pytest

from ghala import Contact, GhalaError, SendResult

from .conftest import SMS, error_body


def test_send_turns_one_number_into_a_list_and_defaults_type_to_text(rig):
    rig.http.reply(201, {"job_id": "j1"})
    rig.ghala.messages.send(
        channel="sms",
        from_="MYSHOP",
        to="+255700000000",
        text="Your order 1042 is ready.",
        idempotency_key="order-1042-ready",
    )
    r = rig.http.requests[0]
    assert (r.method, str(r.url)) == ("POST", "https://api.ghala.io/v1/messages")
    assert r.headers["content-type"] == "application/json"
    assert rig.http.json() == {
        "channel": "sms",
        "from": "MYSHOP",
        "to": ["+255700000000"],
        "text": "Your order 1042 is ready.",
        "type": "text",
    }


def test_send_keeps_a_template_and_sets_its_type(rig):
    rig.http.reply(201, {"job_id": "j1"})
    tpl = {"name": "order_update", "language": "en", "params": ["Customer name", "1042"]}
    rig.ghala.messages.send(channel="whatsapp", to=["255712345678", "255754000111"], template=tpl)
    body = rig.http.json()
    assert body["type"] == "template" and body["template"] == tpl and len(body["to"]) == 2


def test_send_does_not_overwrite_a_type_and_passes_other_fields(rig):
    rig.http.reply(201, {"job_id": "j1"})
    rig.ghala.messages.send(
        channel="instagram",
        to="1784",
        type="quick_replies",
        text="Which size?",
        quick_replies=[{"title": "S", "payload": "s"}],
    )
    body = rig.http.json()
    assert body["type"] == "quick_replies" and body["quick_replies"] == [{"title": "S", "payload": "s"}]


def test_get_and_templates_paths(rig):
    rig.http.reply(200, {"id": "abc"}).reply(200, {"data": []})
    rig.ghala.messages.get("a b/c")
    rig.ghala.messages.templates(limit=10)
    assert str(rig.http.requests[0].url) == "https://api.ghala.io/v1/messages/a%20b%2Fc"
    assert str(rig.http.requests[1].url) == "https://api.ghala.io/v1/messages/templates?limit=10"


def test_a_send_result_is_typed_and_keeps_raw_and_meta(rig):
    rig.http.reply(
        201,
        {
            "job_id": "job_1",
            "status": "queued",
            "parts": 1,
            "charged_minor": 20000,
            "invalid": ["abc"],
            "messages": [
                {
                    "id": "m1",
                    "phone": "255712345678",
                    "channel": "sms",
                    "status": "queued",
                    "price_minor": 20000,
                    "test": True,
                }
            ],
            "something_new": "kept",
        },
        {
            "X-Request-Id": "req_9",
            "Idempotency-Replayed": "true",
            "X-RateLimit-Limit": "600",
            "X-RateLimit-Remaining": "598",
            "X-RateLimit-Reset": "1766318400",
        },
    )
    r = rig.ghala.messages.send(**SMS, idempotency_key="k-9")
    assert isinstance(r, SendResult) and r.job_id == "job_1" and r.charged_minor == 20000 and r.invalid == ["abc"]
    assert r.messages[0].test is True and r.messages[0].price_minor == 20000
    assert r.raw["something_new"] == "kept" and r["job_id"] == "job_1"
    assert "raw" not in repr(r) and "meta" not in repr(r)
    m = r.meta
    assert (m.status, m.request_id, m.idempotency_key, m.replayed) == (201, "req_9", "k-9", True)
    assert (m.rate_limit.limit, m.rate_limit.remaining, m.rate_limit.resets_at) == (600, 598, 1766318400)


def test_answers_are_frozen_and_fill_in_missing_fields(rig):
    rig.http.reply(201, {})
    r = rig.ghala.messages.send(**SMS)
    assert (r.job_id, r.messages, r.charged_minor) == ("", [], 0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.job_id = "x"  # type: ignore[misc]


def test_meta_without_replay_or_rate_limit(rig):
    rig.http.reply(200, {"wallet": {}})
    m = rig.ghala.wallet.balance().meta
    assert m.replayed is False and m.rate_limit is None and m.idempotency_key is None


def test_otp_send_verify_resend(rig):
    rig.http.reply(201, {"otp_id": "o1", "expires_at": "2026-12-21T12:00:00Z", "channels": [{"channel": "sms"}]})
    rig.http.reply(200, {"otp_id": "o1", "verified": True, "purpose": "login", "channel": "sms"})
    rig.http.reply(201, {"otp_id": "o1"})
    sent = rig.ghala.otp.send(identifier="255712345678", channels=["sms"], purpose="login", ttl_seconds=300)
    checked = rig.ghala.otp.verify(otp_id=sent.otp_id, code="482913")
    rig.ghala.otp.resend(otp_id="o1")
    assert sent.channels[0]["channel"] == "sms" and checked.verified is True
    assert rig.http.header("idempotency-key", 0) and rig.http.header("idempotency-key", 1) is None
    assert rig.http.json(0)["ttl_seconds"] == 300 and rig.http.json(1) == {"code": "482913", "otp_id": "o1"}
    assert [str(r.url).split("/v1")[1] for r in rig.http.requests] == ["/otp", "/otp/verify", "/otp/resend"]


def test_a_wrong_code_is_invalid_code_with_attempts_left(rig):
    rig.http.reply(422, error_body("invalid_code", False, attempts_left=4))
    with pytest.raises(GhalaError) as e:
        rig.ghala.otp.verify(otp_id="o1", code="000000")
    assert (e.value.error_code, e.value.status, e.value.raw["error"]["attempts_left"]) == ("invalid_code", 422, 4)


def test_contacts_tell_created_from_merged(rig):
    rig.http.reply(201, {"id": "c1", "phone": "255712345678", "attributes": {"city": "Dar"}}).reply(200, {"id": "c1"})
    created = rig.ghala.contacts.create(phone="255712345678", attributes={"firstName": "Amani"})
    merged = rig.ghala.contacts.create(phone="255712345678")
    assert isinstance(created, Contact) and created.was_created is True and merged.was_created is False
    assert created.attributes == {"city": "Dar"} and rig.http.json(0)["attributes"] == {"firstName": "Amani"}


def test_contact_methods_and_paths(rig):
    rig.http.reply(200, {"id": "c1"}).reply(200, {"id": "c1"}).reply(204).reply(200, {"created": 1})
    rig.ghala.contacts.get("c1")
    rig.ghala.contacts.update("c1", phone="255712345678", name="New name", group_ids=["g1"])
    rig.ghala.contacts.delete("c1")
    rig.ghala.contacts.import_(contacts=[{"phone": "255712345678"}], group_id="g1")
    assert [f"{r.method} {r.url}" for r in rig.http.requests] == [
        "GET https://api.ghala.io/v1/contacts/c1",
        "PUT https://api.ghala.io/v1/contacts/c1",
        "DELETE https://api.ghala.io/v1/contacts/c1",
        "POST https://api.ghala.io/v1/contacts/import",
    ]
    assert rig.http.json(1)["group_ids"] == ["g1"] and rig.http.json(3)["group_id"] == "g1"


def test_wallet_balance_and_ledger(rig):
    rig.http.reply(
        200,
        {
            "wallet": {
                "currency": "TZS",
                "balance_minor": 5000000,
                "reserved_minor": 212000,
                "available_minor": 4788000,
            },
            "rate_minor_per_part": 20000,
        },
    )
    rig.http.reply(
        200, {"data": [{"id": "l1", "kind": "charge", "amount_minor": -20000, "reference_id": "m1"}], "has_more": False}
    )
    b = rig.ghala.wallet.balance()
    assert (b.currency, b.balance_minor, b.available_minor, b.rate_minor_per_part) == ("TZS", 5000000, 4788000, 20000)
    page = rig.ghala.wallet.ledger(limit=3)
    assert page.items[0].amount_minor == -20000 and page.items[0].reference_id == "m1"
    assert str(rig.http.requests[1].url).endswith("/v1/wallet/ledger?limit=3")


# --- pagination ---


def test_walks_every_page_and_fetches_as_it_goes(rig):
    rig.http.reply(200, {"data": [{"id": "a"}, {"id": "b"}], "has_more": True, "next_cursor": "c1"})
    rig.http.reply(200, {"data": [{"id": "c"}], "has_more": False})
    assert [m.id for m in rig.ghala.messages.list(status="failed")] == ["a", "b", "c"]
    assert str(rig.http.requests[1].url) == "https://api.ghala.io/v1/messages?status=failed&cursor=c1"


def test_each_and_manual_paging(rig):
    rig.http.reply(200, {"data": [{"id": "a"}], "has_more": True, "next_cursor": "c1"})
    rig.http.reply(200, {"data": [{"id": "b"}], "has_more": False})
    first = rig.ghala.contacts.list()
    assert first.has_next_page()
    second = first.next_page()
    assert second.items[0].id == "b" and not second.has_next_page() and second.next_page() is None

    rig.http.reply(200, {"data": [{"id": "a"}], "has_more": True, "next_cursor": "c1"})
    rig.http.reply(200, {"data": [{"id": "b"}], "has_more": False})
    assert [c.id for c in rig.ghala.contacts.each()] == ["a", "b"]
