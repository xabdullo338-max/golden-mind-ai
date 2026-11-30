from __future__ import annotations

import asyncio

from .api import app, lifespan


async def main() -> None:
    # The API module keeps the trading runtime behind RUN_TRADING_WORKER.
    # This process is intended for a dedicated always-on worker/container,
    # not a serverless request handler.
    async with lifespan(app):
        await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
