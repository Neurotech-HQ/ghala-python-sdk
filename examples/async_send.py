"""GHALA_KEY=ghala_test_... python examples/async_send.py"""

import asyncio

from ghala import AsyncGhala


async def main() -> None:
    async with AsyncGhala() as ghala:
        result = await ghala.messages.send(
            channel="sms",
            from_="GhalaTest",
            to="255712345678",
            text="Your order 1042 is ready.",
            idempotency_key="order-1042-ready",
        )
        print(result.job_id)

        async for message in ghala.messages.each(status="failed"):
            print(message.id)


asyncio.run(main())
