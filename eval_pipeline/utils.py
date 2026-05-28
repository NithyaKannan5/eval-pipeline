import asyncio
import importlib.util
import json
import random
from pathlib import Path
from typing import Any, Callable


def _is_rate_limit(exc: Exception) -> bool:
    s = str(exc).lower()
    return "429" in s or "rate limit" in s or "ratelimit" in s or "too many requests" in s


async def with_backoff(fn: Callable, *args: Any, max_retries: int = 3, **kwargs: Any) -> Any:
    """Call async fn(*args) with exponential backoff on rate-limit errors."""
    for attempt in range(max_retries + 1):
        try:
            return await fn(*args, **kwargs)
        except Exception as exc:
            if _is_rate_limit(exc) and attempt < max_retries:
                await asyncio.sleep(2 ** attempt + random.uniform(0, 1))
                continue
            raise


def load_agent(agent_path: str) -> Callable:
    """Dynamically import `agent` callable from a Python file via importlib."""
    path = Path(agent_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Agent file not found: {path}")
    spec = importlib.util.spec_from_file_location("_agent_module", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "agent") or not callable(module.agent):
        raise AttributeError(f"{agent_path} must expose a callable named `agent`")
    return module.agent


def load_suite(suite_path: str) -> list[dict]:
    with open(suite_path) as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("suite.json must be a JSON array")
    VALID_SCORERS = {"exact", "contains", "semantic", "llm"}
    for i, case in enumerate(data):
        if "id" not in case:
            raise ValueError(f"Test case at index {i} is missing required field 'id'")
        if "input" not in case:
            raise ValueError(f"Test case {case['id']!r} is missing required field 'input'")
        scorer = case.get("scorer")
        if scorer is not None and scorer not in VALID_SCORERS:
            raise ValueError(f"Test case {case['id']!r} has invalid scorer {scorer!r}. Valid: {sorted(VALID_SCORERS)}")
    return data


def load_baseline(baseline_path: str) -> dict[str, dict]:
    with open(baseline_path) as f:
        data = json.load(f)
    # Support full report format {"results": [...]} or raw list
    cases = data.get("results", data) if isinstance(data, dict) else data
    return {c["id"]: c for c in cases}
