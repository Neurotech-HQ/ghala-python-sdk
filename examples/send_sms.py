"""GHALA_KEY=ghala_test_... python examples/send_sms.py"""

from ghala import Ghala, GhalaError

ghala = Ghala()  # reads GHALA_KEY

try:
    result = ghala.messages.send(
        channel="sms",
        from_="GhalaTest",
        to="255712345678",
        text="Your order 1042 is ready.",
        idempotency_key="order-1042-ready",
    )
    print(result.job_id, result.status, result.meta.request_id)
except GhalaError as error:
    print(error.error_code, error.retryable, error.request_id)
