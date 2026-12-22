"""Installs nothing. Run it with the Python that has the built wheel installed, to prove the package a client
gets (not the working copy) can talk to an API. It starts a tiny fake Ghala on localhost and checks a send, an
idempotent replay, a retry, an error, a redirect and the webhook check.

    python -m venv /tmp/clean && /tmp/clean/bin/pip install dist/*.whl && /tmp/clean/bin/python scripts/smoke.py
"""

import hashlib
import hmac
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import ghala

SEEN: dict = {}
CALLS = {"flaky": 0}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _send(self, status, body=None, headers=None):
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/v1/wallet"):
            CALLS["flaky"] += 1
            if CALLS["flaky"] == 1:
                return self._send(
                    500, {"code": "internal", "message": "x", "error": {"code": "internal", "retryable": True}}
                )
            return self._send(200, {"wallet": {"currency": "TZS", "available_minor": 5}, "rate_minor_per_part": 1})
        if self.path.startswith("/v1/messages/redirect"):
            return self._send(301, None, {"Location": "https://elsewhere.test/"})
        self._send(404, {"code": "not_found", "message": "no", "error": {"code": "not_found", "reason": "no"}})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.headers.get("Authorization") != "Bearer ghala_test_smoke_key":
            return self._send(401, {"code": "unauthorized", "message": "bad key", "error": {"code": "unauthorized"}})
        key = self.headers.get("Idempotency-Key")
        if key in SEEN:
            if SEEN[key] != body:
                return self._send(
                    409, {"code": "idempotency_key_reused", "message": "x", "error": {"code": "idempotency_key_reused"}}
                )
            return self._send(201, {"job_id": "job_1"}, {"Idempotency-Replayed": "true"})
        SEEN[key] = body
        self._send(
            201,
            {"job_id": "job_1", "status": "queued", "messages": [{"id": "m1", "test": True}]},
            {"X-Request-Id": "req_1"},
        )


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        sys.exit(1)


server = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}"

with ghala.Ghala("ghala_test_smoke_key", base_url=url, sleep=lambda s: None) as g:
    first = g.messages.send(channel="sms", from_="GhalaTest", to="255700000001", text="Hi", idempotency_key="k-1")
    check("a send answers with a job id", first.job_id == "job_1" and first.messages[0].test is True)
    again = g.messages.send(channel="sms", from_="GhalaTest", to="255700000001", text="Hi", idempotency_key="k-1")
    check("a replay on the same key is marked replayed", again.meta.replayed is True)
    try:
        g.messages.send(channel="sms", from_="GhalaTest", to="255700000001", text="Other", idempotency_key="k-1")
        check("a reused key with another body is refused", False)
    except ghala.GhalaError as e:
        check("a reused key with another body is refused", e.error_code == "idempotency_key_reused" and not e.retryable)
    check("a read is retried after a 500", g.wallet.balance().available_minor == 5 and CALLS["flaky"] == 2)
    try:
        g.messages.get("redirect")
        check("a redirect is an error", False)
    except ghala.GhalaError as e:
        check("a redirect is an error", e.error_code == "unexpected_redirect")

with ghala.Ghala("ghala_test_wrong_key", base_url=url) as bad:
    try:
        bad.messages.send(channel="sms", to="255700000001", text="Hi")
        check("a wrong key is an authentication error", False)
    except ghala.GhalaAuthenticationError as e:
        check("a wrong key is an authentication error", e.status == 401 and "wrong_key" not in str(e))

secret, ts, body = "whsec_smoke", str(int(time.time())), '{"event":"message.delivered","data":{"id":"m1"}}'
sig = "sha256=" + hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
event = ghala.verify_webhook(
    body, {"X-Ghala-Timestamp": ts, "X-Ghala-Signature": sig, "X-Ghala-Event": "message.delivered"}, secret
)
check("a signed webhook verifies", event.type == "message.delivered" and event.id == "m1")
print("smoke ok, ghala", ghala.__version__)
