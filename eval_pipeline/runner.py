import asyncio
import time
from pathlib import Path
from typing import Any, Callable

from eval_pipeline.cache import cache_key, evict_cache, read_cache, write_cache
from eval_pipeline.scorer import score_result
from eval_pipeline.utils import with_backoff

# Approximate token pricing for claude-sonnet-4 ($/token)
_INPUT_PRICE = 3.0 / 1_000_000
_OUTPUT_PRICE = 15.0 / 1_000_000

# Haiku 4.5 pricing for LLM judge calls ($/token)
_HAIKU_INPUT_PRICE = 0.80 / 1_000_000
_HAIKU_OUTPUT_PRICE = 0.80 / 1_000_000


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


async def run_case(
    case: dict,
    agent: Callable,
    semaphore: asyncio.Semaphore,
    baseline: dict[str, dict] | None,
    threshold: float,
    cache_dir: Path | None = None,
    agent_path: str = "",
    agent_mtime: float = 0.0,
) -> dict:
    async with semaphore:
        start = time.monotonic()

        # Cache check — skip agent call on hit
        raw: Any = None
        cache_hit = False
        key: str | None = None
        if cache_dir is not None:
            key = cache_key(agent_path, agent_mtime, case["input"])
            entry = read_cache(cache_dir, key)
            if entry is not None:
                raw = (entry["output"], entry["meta"]) if entry["meta"] else entry["output"]
                cache_hit = True

        if not cache_hit:
            try:
                raw = await with_backoff(agent, case["input"])
            except Exception as exc:
                elapsed = int((time.monotonic() - start) * 1000)
                return {
                    "id": case["id"],
                    "status": "error",
                    "input": case["input"],
                    "expected": case.get("expected_output", ""),
                    "got": "",
                    "error": str(exc),
                    "score": 0.0,
                    "latency_ms": elapsed,
                    "cost_usd": 0.0,
                    "tags": case.get("tags", []),
                    "regression": False,
                    "regression_detail": None,
                }

    elapsed = int((time.monotonic() - start) * 1000)

    # Agent may return (str, {"input_tokens": int, "output_tokens": int}) for accurate cost
    if isinstance(raw, tuple) and len(raw) == 2:
        output, meta = raw
        input_tok = meta.get("input_tokens", _estimate_tokens(case["input"])) if meta else _estimate_tokens(case["input"])
        output_tok = meta.get("output_tokens", _estimate_tokens(str(output))) if meta else _estimate_tokens(str(output))
    else:
        output = str(raw)
        meta = None
        input_tok = _estimate_tokens(case["input"])
        output_tok = _estimate_tokens(output)

    # Write to cache after a live agent call
    if key is not None and not cache_hit:
        write_cache(cache_dir, key, output, meta if isinstance(meta, dict) else None)
        evict_cache(cache_dir)

    cost = input_tok * _INPUT_PRICE + output_tok * _OUTPUT_PRICE
    expected = case.get("expected_output", "")
    scorer_type = case.get("scorer", "contains")
    try:
        score = await score_result(output, expected, scorer_type)
    except Exception as exc:
        return {
            "id": case["id"],
            "status": "error",
            "input": case["input"],
            "expected": expected,
            "got": output,
            "error": f"Scorer error: {exc}",
            "score": 0.0,
            "latency_ms": elapsed,
            "cost_usd": round(cost, 6),
            "tags": case.get("tags", []),
            "regression": False,
            "regression_detail": None,
        }

    if scorer_type == "llm":
        # Estimate judge prompt: output + expected + ~80 chars overhead
        judge_input_tok = _estimate_tokens(output + expected) + 80
        cost += judge_input_tok * _HAIKU_INPUT_PRICE + 1 * _HAIKU_OUTPUT_PRICE

    cost = round(cost, 6)
    # Pass threshold is fixed at 0.7; --threshold controls regression detection only.
    status = "pass" if score >= 0.7 else "fail"

    regression = False
    regression_detail: dict | None = None
    if baseline and case["id"] in baseline:
        baseline_score = baseline[case["id"]].get("score", 0.0)
        drop = baseline_score - score
        if drop > threshold:
            regression = True
            regression_detail = {
                "baseline_score": baseline_score,
                "current_score": score,
                "drop": round(drop, 4),
            }

    return {
        "id": case["id"],
        "status": status,
        "input": case["input"],
        "expected": expected,
        "got": output,
        "score": score,
        "latency_ms": elapsed,
        "cost_usd": cost,
        "tags": case.get("tags", []),
        "regression": regression,
        "regression_detail": regression_detail,
    }


async def run_suite(
    cases: list[dict],
    agent: Callable,
    concurrency: int,
    baseline: dict[str, dict] | None,
    threshold: float,
    progress_callback: Callable[[dict], None] | None = None,
    cache_dir: Path | None = None,
    agent_path: str = "",
    agent_mtime: float = 0.0,
) -> list[dict]:
    """Run all cases concurrently (bounded by semaphore), call progress_callback per result."""
    semaphore = asyncio.Semaphore(concurrency)
    id_order = {c["id"]: i for i, c in enumerate(cases)}

    async def _run_and_notify(case: dict) -> dict:
        result = await run_case(
            case, agent, semaphore, baseline, threshold,
            cache_dir=cache_dir, agent_path=agent_path, agent_mtime=agent_mtime,
        )
        if progress_callback:
            progress_callback(result)
        return result

    tasks = [asyncio.create_task(_run_and_notify(c)) for c in cases]
    results = await asyncio.gather(*tasks)
    return sorted(results, key=lambda r: id_order.get(r["id"], 9999))
