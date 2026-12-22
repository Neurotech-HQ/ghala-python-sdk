"""The SDK against spec/ghala.snapshot.json, which scripts/sync-spec.py builds from the real openapi.yaml.
Offline. When the API changes, the CI job "Spec drift" fails first; these tests then show which SDK method or
model has to follow."""

import dataclasses
import json
from pathlib import Path

import pytest

import ghala
from ghala import models

from .conftest import make_rig

ROOT = Path(__file__).parent.parent
SCOPE = json.loads((ROOT / "spec/operations.json").read_text())
SNAP = json.loads((ROOT / "spec/ghala.snapshot.json").read_text())

SMS = dict(channel="sms", from_="ACME", to="255712345678", text="Hi")
CALLS = {
    "sendMessage": (lambda g: g.messages.send(**SMS), {}),
    "listMessages": (lambda g: g.messages.list(), {"data": [], "has_more": False}),
    "getMessage": (lambda g: g.messages.get("abc"), {}),
    "listMessageTemplates": (lambda g: g.messages.templates(), {"data": []}),
    "sendOTP": (lambda g: g.otp.send(identifier="255712345678"), {}),
    "resendOTP": (lambda g: g.otp.resend(otp_id="o1"), {}),
    "verifyOTP": (lambda g: g.otp.verify(otp_id="o1", code="1"), {}),
    "upsertContact": (lambda g: g.contacts.create(phone="255712345678"), {}),
    "importContacts": (lambda g: g.contacts.import_(contacts=[]), {}),
    "listContacts": (lambda g: g.contacts.list(), {"data": [], "has_more": False}),
    "getContact": (lambda g: g.contacts.get("abc"), {}),
    "replaceContact": (lambda g: g.contacts.update("abc", phone="255712345678"), {}),
    "deleteContact": (lambda g: g.contacts.delete("abc"), {}),
    "getWallet": (lambda g: g.wallet.balance(), {}),
    "listLedger": (lambda g: g.wallet.ledger(), {"data": [], "has_more": False}),
}


def test_every_covered_operation_is_a_public_sdk_method():
    g = make_rig().ghala
    for operation, target in SCOPE["covered"].items():
        resource, method = target.split(".")
        assert callable(getattr(getattr(g, resource), method, None)), (
            f"{operation} maps to {target}, which does not exist"
        )


def test_the_snapshot_and_the_scope_agree():
    assert sorted(SNAP["operations"]) == sorted(SCOPE["covered"])
    assert SNAP["undecided_operations"] == [], "The spec has operations nobody placed in spec/operations.json"
    assert SNAP["unknown_tags"] == []
    assert all("missing" not in d for d in SNAP["operations"].values())


def test_every_covered_operation_has_a_call_in_this_test():
    assert sorted(CALLS) == sorted(SCOPE["covered"])


@pytest.mark.parametrize("operation", sorted(CALLS))
def test_calls_the_method_and_path_the_spec_gives(operation):
    spec = SNAP["operations"][operation]
    call, body = CALLS[operation]
    rig = make_rig()
    rig.http.reply(int(spec["success"][0]), body)
    call(rig.ghala)
    request = rig.http.requests[0]
    assert request.method == spec["method"], f"{operation}: method"
    import re

    assert request.url.path == re.sub(r"\{[^}]+\}", "abc", spec["path"]), f"{operation}: path"


@pytest.mark.parametrize(
    "operation,expects_key",
    [
        ("sendMessage", True),
        ("sendOTP", True),
        ("getMessage", False),
        ("getWallet", False),
        ("listContacts", False),
        ("verifyOTP", False),
    ],
)
def test_sends_carry_a_key_and_reads_do_not(operation, expects_key):
    rig = make_rig()
    rig.http.reply(200, {"data": [], "has_more": False})
    CALLS[operation][0](rig.ghala)
    assert (rig.http.header("idempotency-key") is not None) is expects_key


@pytest.mark.parametrize("schema", sorted(SCOPE["models"]))
def test_every_field_of_a_typed_answer_is_mapped_or_declared_raw_only(schema):
    model = SCOPE["models"][schema]
    spec = SNAP["schemas"][schema]
    known = list(model["map"]) + model["raw_only"]
    for p in spec["properties"]:
        assert p in known, f"{schema}.{p} is in the spec but neither typed nor raw_only in spec/operations.json"
    for p in known:
        assert p in spec["properties"], f"{schema}.{p} is mapped, but the spec no longer has it"
    for p in spec["required"]:
        assert p in known, f"{schema}.{p} is required by the spec and not read by the SDK"

    cls = getattr(models, model["class"])
    attrs = {f.name for f in dataclasses.fields(cls)}
    targets = list(model["map"].values()) + [v for n in model.get("nested", {}).values() for v in n.values()]
    for t in targets:
        assert t in attrs, f"{model['class']} has no field {t}"


def test_only_uses_request_fields_the_spec_knows():
    used = {
        "sendMessage": ["channel", "from", "to", "text", "type", "template"],
        "upsertContact": ["phone", "name", "attributes"],
        "importContacts": ["contacts"],
        "sendOTP": ["identifier", "channels", "purpose"],
        "resendOTP": ["otp_id"],
        "verifyOTP": ["otp_id", "code", "identifier", "purpose"],
    }
    for operation, fields in used.items():
        for f in fields:
            assert f in SNAP["operations"][operation]["body"], f"{operation}: the spec has no body field {f}"


def test_the_async_resources_are_current():
    import subprocess
    import sys

    r = subprocess.run([sys.executable, str(ROOT / "scripts/gen_async.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_public_names_exist():
    for name in ghala.__all__:
        assert hasattr(ghala, name)
