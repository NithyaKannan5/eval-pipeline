"""Mock agent for testing — no API key required."""
import asyncio
import random

_INTENT_MAP = {
    "flight": "book flight",
    "weather": "check weather",
    "email": "send email",
    "restaurant": "search web",
    "timer": "set timer",
    "translate": "translate text",
    "2 + 2": "4",
    "romeo": "Shakespeare",
    "usd": "convert currency",
    "jazz": "play music",
}


async def agent(input: str) -> str:
    await asyncio.sleep(random.uniform(0.05, 0.3))  # simulate latency
    lower = input.lower()
    for keyword, intent in _INTENT_MAP.items():
        if keyword in lower:
            return intent
    return "unknown intent"
