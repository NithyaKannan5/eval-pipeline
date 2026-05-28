"""Scoring strategies for eval pipeline.

score_result() is async because llm scoring requires an API call.
Exact/contains/semantic are CPU-only but wrapped in async for a uniform interface.
"""
from __future__ import annotations

import os

import anthropic
import numpy as np


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


def _semantic_score(output: str, expected: str) -> float:
    """Cosine similarity over character trigrams. Returns 0.0–1.0."""
    if not expected:
        return 1.0
    out = output.strip().lower()
    exp = expected.strip().lower()
    if out == exp:
        return 1.0

    # Build shared trigram space
    def trigram_vec(text: str, keys: list[str]) -> np.ndarray:
        tg: dict[str, int] = {}
        for i in range(len(text) - 2):
            t = text[i:i+3]
            tg[t] = tg.get(t, 0) + 1
        return np.array([tg.get(k, 0) for k in keys], dtype=float)

    all_tg: set[str] = set()
    for i in range(len(out) - 2):
        all_tg.add(out[i:i+3])
    for i in range(len(exp) - 2):
        all_tg.add(exp[i:i+3])

    if not all_tg:
        return 1.0 if out == exp else 0.0

    keys = sorted(all_tg)
    va = trigram_vec(out, keys)
    vb = trigram_vec(exp, keys)
    return _cosine(va, vb)


async def _llm_score_async(output: str, expected: str) -> float:
    """Call Claude haiku to judge correctness. Returns 1.0 / 0.5 / 0.0."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise EnvironmentError(
            "ANTHROPIC_API_KEY is not set. The 'llm' scorer requires an Anthropic API key."
        )
    prompt = (
        f"You are an evaluation judge. Given an agent output and expected answer, "
        f"respond with exactly one word: PASS, PARTIAL, or FAIL.\n\n"
        f"Expected: {expected}\n"
        f"Agent output: {output}\n\n"
        f"PASS = fully correct or semantically equivalent\n"
        f"PARTIAL = partially correct, captures some intent\n"
        f"FAIL = wrong or irrelevant\n\n"
        f"Verdict:"
    )
    async with anthropic.AsyncAnthropic() as client:
        response = await client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=16,
            messages=[{"role": "user", "content": prompt}],
        )
    verdict = response.content[0].text.strip().upper()
    if verdict.startswith("PASS"):
        return 1.0
    if verdict.startswith("PARTIAL"):
        return 0.5
    return 0.0


async def score_result(
    output: str,
    expected: str,
    scorer: str = "contains",
) -> float:
    """Score output against expected using the specified strategy.

    Strategies:
      "exact"    — 1.0 if strings match (case-sensitive), else 0.0
      "contains" — 1.0 exact, 0.7 substring, 0.0 miss  (legacy default)
      "semantic" — cosine trigram similarity, threshold at 0.7
      "llm"      — Claude haiku judge, returns 1.0 / 0.5 / 0.0
    """
    if not expected:
        return 1.0

    if scorer == "exact":
        return 1.0 if output.strip() == expected.strip() else 0.0

    if scorer == "contains":
        out = output.strip().lower()
        exp = expected.strip().lower()
        if out == exp:
            return 1.0
        if exp in out:
            return 0.7
        return 0.0

    if scorer == "semantic":
        return _semantic_score(output, expected)

    if scorer == "llm":
        return await _llm_score_async(output, expected)

    raise ValueError(f"Unknown scorer {scorer!r}. Valid options: 'exact', 'contains', 'semantic', 'llm'")
