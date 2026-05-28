"""
Example agent using the Anthropic SDK.

Exposes: async def agent(input: str) -> str

Run with:
    eval-pipeline --agent examples/my_agent.py --suite tests/suite.json
"""
import anthropic


async def agent(input: str) -> str:
    async with anthropic.AsyncAnthropic() as client:
        response = await client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=200,
        system=(
            "You are an intent classifier. Given a user request, respond with ONLY "
            "the intent label (e.g. 'book flight', 'check weather', 'send email'). "
            "No explanation, no punctuation — just the label."
        ),
            messages=[{"role": "user", "content": input}],
        )
    return response.content[0].text.strip()
