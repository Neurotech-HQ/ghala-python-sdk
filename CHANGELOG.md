# Changelog

This project follows [semantic versioning](https://semver.org).

## 0.1.0

- A base URL that is not https is refused, except for localhost.
- A key with a space, a newline or another character that could break a header is refused.
- An answer larger than 10 MB is refused with `response_too_large`.
- A webhook timestamp with non-ASCII digits fails verification cleanly instead of raising.
First release. It replaces the earlier private code in this repository.

- Sync `Ghala` and async `AsyncGhala` clients on httpx.
- Typed answers (`SendResult`, `Message`, `Contact`, ...) with `raw` and `meta` for request id, replay flag and rate limit.
- Messages: send on any channel, get, list and walk every page, list templates.
- One-time codes: send, resend, verify.
- Contacts: create or merge, import, get, list, update, delete.
- Wallet: balance and ledger.
- Webhook signature check.
- Spec snapshot, a drift check against the monorepo's `openapi.yaml`, and an offline contract test.
- Sandbox tests for sends, replays, errors, contacts, OTP and the wallet.
- Idempotency key on every send, reused on retry.
- Errors by `error_code` and `retryable`, retries only when safe.
