# Ghala Python SDK

The official Python library for [Ghala](https://ghala.io): send SMS and WhatsApp messages, send and check one-time codes, manage contacts, read your wallet, and verify webhooks.

Sync and async clients. Typed. One dependency: `httpx`.

> **Keep your key on the server.** A Ghala key must never go to a browser, a mobile app or a public repository. Read it from `GHALA_KEY`. If it leaks, revoke it in the dashboard and make a new one. See [SECURITY.md](SECURITY.md).

## Install

```bash
pip install ghala
```

Needs Python 3.10 or newer. Use it on your server: a Ghala key must never reach a browser or an app.

## Your first message

Create an API key in the Ghala dashboard. Start with a **test key** (`ghala_test_...`): it costs nothing. Keep the key in your environment, never in code.

> **A test key can still reach a real phone.** When Ghala's real sandbox is on, SMS and WhatsApp sent with a test key are delivered, within the sandbox caps. Send only to a number you own.

```bash
export GHALA_KEY=ghala_test_...
```

```python
from ghala import Ghala

ghala = Ghala()  # reads GHALA_KEY

result = ghala.messages.send(
    channel="sms",
    from_="MYSHOP",
    to="255712345678",
    text="Your order 1042 is ready.",
    idempotency_key="order-1042-ready",
)
print(result.job_id)
```

`from_` must be a sender ID your workspace has approved. `MYSHOP` stands for yours: an unapproved sender is refused with `sender_id_not_approved`. `GhalaTest` works with a test key. `from_` is the API's `from`, spelled with a trailing underscore because `from` is a Python keyword. Swap in a `ghala_live_...` key when you are ready to send for real. Test keys and live keys use the same code.

## Sending

`messages.send()` is one call for every channel. `to` is one number or a list of up to 1,000. `type` is `text` when you give `text`, and `template` when you give `template`. Any other API field goes in as a keyword argument.

```python
# WhatsApp template
ghala.messages.send(
    channel="whatsapp",
    to=["255712345678", "255754000111"],
    template={"name": "order_update", "language": "en", "params": ["Customer name", "1042"]},
    idempotency_key="order-update-batch-7",
)
```

The answer is a `SendResult`: `job_id`, `status`, the `messages` created, `charged_minor`, and any number that was `invalid`, `suppressed` or a `duplicate`. Money is an integer in minor units, in fields that end `_minor`.

Read messages back:

```python
message = ghala.messages.get(id)
message.status  # queued, sent, delivered, read, failed ...

for message in ghala.messages.each(status="failed"):
    ...  # every match, across pages, one request per page
```

### Answers

Every call answers with a typed, frozen dataclass: `SendResult`, `Message`, `Contact`, `OtpSent`, `OtpVerified`, `WalletBalance`, `LedgerEntry`. Field names are the API's own. The sender of a `Message` is `message.sender`. Each also has two properties that stay out of `repr` and equality:

```python
result.raw  # everything the API sent, including fields this SDK has no attribute for yet
result.meta  # status, request_id, idempotency_key, replayed, rate_limit
```

`request_id` is what to quote to support. `replayed` is true when Ghala answered from an earlier call with the same key and sent nothing new. `rate_limit` holds `limit`, `remaining` and `resets_at`.

### Idempotency

Every send carries an `Idempotency-Key`. Pass one tied to what you are sending for, such as `order-1042-ready`, and a retry of the same request never sends twice, even from another process. Ghala keeps a key for 24 hours. If you pass none, the SDK makes one and reuses it on its own retries. A key is 1 to 255 visible ASCII characters.

A key reused with a different body fails with `idempotency_key_reused`.

## One-time codes

```python
sent = ghala.otp.send(identifier="255712345678", channels=["whatsapp", "sms"], purpose="login")

# Later, when the person types the code:
checked = ghala.otp.verify(otp_id=sent.otp_id, code="482913")
checked.verified  # True
```

A wrong, expired or used code raises a `GhalaError` with the code `invalid_code`. Five wrong codes end the request.

## Contacts and wallet

```python
contact = ghala.contacts.create(phone="255712345678", name="Customer name")  # creates or merges
contact.was_created  # False when it merged into an existing contact
ghala.contacts.get(id)
ghala.contacts.update(id, phone="255712345678", name="New name")
ghala.contacts.delete(id)
ghala.contacts.import_(contacts=[{"phone": "255712345678"}])

balance = ghala.wallet.balance()
balance.available_minor
```

Lists answer a `Page`. Iterate it to walk every page, or call `page.next_page()` yourself.

## Async

`AsyncGhala` has the same methods. Await each call, and use `async for` on pages:

```python
from ghala import AsyncGhala

async with AsyncGhala() as ghala:
    result = await ghala.messages.send(channel="sms", from_="MYSHOP", to="255712345678", text="Hi")
    async for message in ghala.messages.each(status="failed"):
        ...
```

## Errors

Every failure is a `GhalaError`. Branch on the code, not on the message.

```python
from ghala import GhalaError

try:
    ghala.messages.send(**params, idempotency_key=key)
except GhalaError as e:
    e.error_code  # "insufficient_funds", "rate_limited", "unknown_field", ...
    e.status  # HTTP status, 0 when nothing came back
    e.retryable  # True only when trying again can help
    e.field  # the field at fault, when there is one
    e.request_id  # quote this to support
    e.retry_after  # seconds, on a rate limit
    e.rate_limit  # limit, remaining and reset time, when Ghala sent them
```

`GhalaAuthenticationError` (401, 403) and `GhalaRateLimitError` (429) are subclasses. A network failure has the code `network_error` and a timeout `timeout`.

The SDK retries by itself, up to `max_retries` times (default 2), only when `retryable` is true, only when the call is safe to repeat (a read, or a write with an idempotency key), and waits for `Retry-After`. It never retries `provider_unavailable`: the provider may already have taken the message, so look it up with `messages.get()` or `messages.list()` before sending again.

## Webhooks

Ghala signs every delivery. Verify it before you trust it, using the exact bytes you received.

```python
from ghala import verify_webhook

event = verify_webhook(request.get_data(), request.headers, os.environ["GHALA_WEBHOOK_SECRET"])

if event.type == "message.delivered":
    ...  # event.id is the message id
```

A bad signature, or a delivery older than 5 minutes, raises `GhalaWebhookVerificationError`. Answer with a `2xx` fast. A delivery is retried, and `event.delivery_id` stays the same across retries, so dedupe on it.

Do not parse and re-encode the JSON before you verify: the bytes change and the signature fails. See `examples/webhook_flask.py`.

## Options

| Option | Default | |
|---|---|---|
| `api_key` | `GHALA_KEY` | A `ghala_test_` or `ghala_live_` key. |
| `base_url` | `https://api.ghala.io` | Or set `GHALA_API_URL`. Must be https, so the key never travels in clear text. `http://localhost` is allowed for local tests. |
| `timeout` | `30.0` | Seconds to wait for an answer. |
| `max_retries` | `2` | `0` turns retries off. |
| `http_client` | a new `httpx` client | Your own, for a proxy or tests. |

```python
ghala = Ghala("ghala_test_...", timeout=10, max_retries=1)
```

Use `with Ghala() as ghala:` to close the connection pool. The key is never logged, it is hidden from `repr`, and the client cannot be pickled.

## Tests

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy && pytest
```

The tests under `tests/` run offline against a fake transport. To also run `tests/test_sandbox.py` against the real API, set:

- `GHALA_TEST_KEY`: a `ghala_test_` key. A live key is refused.
- `GHALA_TEST_PHONE`: a number you own. With Ghala's real sandbox on, SMS and WhatsApp from a test key really go out, so never use a customer's number.
- `GHALA_TEST_FROM`: the sender ID, `GhalaTest` by default.

```bash
GHALA_TEST_KEY=ghala_test_... GHALA_TEST_PHONE=2557... pytest -m sandbox
```

Nothing is charged to you. A sandbox cap, a paused sandbox, or a key without the needed scope skips the test instead of failing it.

### Staying in step with the API

`spec/ghala.snapshot.json` records the operations and answer shapes this SDK was built against, taken from `openapi.yaml` in the monorepo. `tests/test_spec_contract.py` checks, offline, that every covered operation calls the method and path the spec gives, and that every field of a typed answer is either typed or listed as raw only in `spec/operations.json`.

To compare with the live spec (needs `pip install pyyaml`):

```bash
python3 scripts/sync-spec.py path/to/openapi.yaml            # reports drift, exits 1 when there is some
python3 scripts/sync-spec.py path/to/openapi.yaml --write    # refreshes the snapshot once the SDK follows
```

The `Spec drift` workflow runs this every Monday and on changes to the SDK.

The async resources in `src/ghala/aresources.py` are generated from `resources.py` by `python3 scripts/gen_async.py`, so the two never differ.

## Help

- Docs: https://docs.ghala.io
- Bugs and ideas: open an issue on this repository
- See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md)

## License

MIT. See [LICENSE](LICENSE).
