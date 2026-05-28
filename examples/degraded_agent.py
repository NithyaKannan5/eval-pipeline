"""Intentionally degraded agent for regression testing."""
import asyncio


async def agent(input: str) -> str:
    await asyncio.sleep(0.05)
    return "search web"  # always wrong — triggers regressions
