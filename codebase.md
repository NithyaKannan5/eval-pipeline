# eval_pipeline — Codebase Overview

## What It Does

A CLI tool for evaluating LLM agents against a test suite, similar in spirit to pytest but for AI agents. Point it at any Python agent file and a JSON test suite — it runs, scores, detects regressions, and generates reports.

---

## Architecture — 6 Modules

**`eval_pipeline/eval.py`** — CLI entrypoint  
Parses args, wires everything together. Two execution modes:
- **Normal mode**: load agent → run suite → save results → exit with code 0 or 1
- **Watch mode** (`--watch`): polls the agent file for `mtime` changes, re-runs on every save

Special early-exit mode: `--clear-cache` deletes all cached responses and exits immediately — `--agent` and `--suite` are not required when using this flag.

Also exposes `if __name__ == "__main__": main()` for direct script execution.

**`eval_pipeline/runner.py`** — Async execution engine  
Runs all test cases concurrently using `asyncio.Semaphore` to cap parallelism. Per case: calls the agent with backoff retry, measures latency, estimates (or reads exact) token counts, computes cost, scores the output, detects regressions vs baseline.

Pricing constants:
- Agent calls: `claude-sonnet-4` rates (`$3.00/$15.00` per million input/output tokens)
- LLM judge calls: `claude-haiku-4-5` rates (`$0.80/$0.80` per million input/output tokens) — added to `cost_usd` when `scorer == "llm"`

**`eval_pipeline/scorer.py`** — Scoring logic  
4 scoring strategies, selected per test case via the `"scorer"` field in suite.json:
- `exact` — 1.0 if strings match (case-sensitive), else 0.0
- `contains` — 1.0 exact, 0.7 substring, 0.0 miss (default)
- `semantic` — trigram cosine similarity, returns 0.0–1.0
- `llm` — Claude haiku judge (`claude-haiku-4-5-20251001`), returns 1.0 (PASS) / 0.5 (PARTIAL) / 0.0 (FAIL)

`score_result()` is async throughout (uniform interface; only `llm` makes network calls). A result is a "pass" if score ≥ 0.7.

**`eval_pipeline/reporter.py`** — Output generation  
Two output formats:
- `rich` — colored terminal output (✅ PASS, ❌ FAIL, ⚠️ REGR, 💥 ERR) + summary table
- `json` — newline-delimited JSON per result (CI-friendly)

Saves two artifacts per run: timestamped `.json` (machine-readable) and `.md` (human-readable report).

**`eval_pipeline/utils.py`** — Helpers  
- `load_agent`: dynamically imports any `.py` file and extracts its `agent` callable via `importlib`
- `load_suite`: JSON loader with validation — enforces that every case has `id` and `input` fields, and that `scorer` (if present) is one of `exact`, `contains`, `semantic`, or `llm`
- `load_baseline`: JSON loader; supports both full report format `{"results": [...]}` and raw list
- `with_backoff`: exponential backoff on rate limit errors (429s)

**`eval_pipeline/cache.py`** — Response cache  
Caches agent responses to skip redundant API calls. Key is a SHA-256 digest of `(agent_path, agent_mtime, input)` — any change to the agent file auto-invalidates its entries. Entries stored as JSON files under `~/.eval_pipeline/cache/`. Disabled via `--no-cache`.

Functions:
- `cache_key(agent_path, agent_mtime, input_text) -> str`
- `read_cache(cache_dir, key) -> dict | None` — entry format: `{"output": str, "meta": dict | None}`
- `write_cache(cache_dir, key, output, meta) -> None`
- `evict_cache(cache_dir, max_entries=1000) -> int` — deletes oldest `.json` files when count exceeds `max_entries`; returns number deleted

---

## Agent Interface

```python
async def agent(input: str) -> str: ...

# Optional — for accurate cost tracking:
async def agent(input: str) -> tuple[str, dict]:
    return output, {"input_tokens": 42, "output_tokens": 17}
```

---

## Test Suite Format

Flat JSON array in `tests/suite.json`:
```json
[{
  "id": "test_01",
  "input": "...",
  "expected_output": "...",
  "tags": [...],
  "scorer": "contains"
}]
```

- `id` and `input` are required. `expected_output`, `tags`, and `scorer` are optional.
- `scorer` must be one of `exact`, `contains`, `semantic`, `llm` (or absent; defaults to `contains`).
- Tags can be used to filter runs with `--tags`; IDs can be filtered with `--filter-id`.

---

## Regression Detection

Pass `--baseline results/run_<timestamp>.json` — diffs each test's score against the prior run. If score drops by more than `--threshold` (default 10%), flags as regression and exits with code 1. Designed to block CI.

---

## Example Agents

| File | Purpose |
|---|---|
| `examples/my_agent.py` | Real Claude API agent (intent classifier) |
| `examples/mock_agent.py` | Keyword-matching mock, no API key needed |
| `examples/degraded_agent.py` | Always wrong — used to test regression detection |

---

## Typical Usage

```bash
# Dev: iterate fast with mock + watch mode
eval-pipeline --agent examples/mock_agent.py --suite tests/suite.json --watch

# Save a baseline
eval-pipeline --agent examples/my_agent.py --suite tests/suite.json

# CI: detect regressions, fail build on regression
eval-pipeline --agent examples/my_agent.py --suite tests/suite.json \
  --baseline results/run_20260427_163120.json --format json

# Clear the response cache
eval-pipeline --clear-cache
```

## CLI Flags

| Flag | Default | Description |
|---|---|---|
| `--agent` | required* | Path to agent.py |
| `--suite` | required* | Path to suite.json |
| `--baseline` | — | Previous results JSON for regression comparison |
| `--threshold` | `0.10` | Score drop threshold to flag as regression |
| `--output` | `./results` | Output directory |
| `--concurrency` | `5` | Max parallel agent calls |
| `--watch` | off | Re-run eval on agent file change |
| `--format` | `rich` | `rich` (terminal) or `json` (CI stdout) |
| `--tags` | — | Filter test cases by tag (OR logic) |
| `--filter-id` | — | Run only test cases with these IDs (OR logic) |
| `--no-cache` | off | Disable response cache — always call the agent |
| `--clear-cache` | off | Delete all cached responses and exit (*`--agent`/`--suite` not required) |

---

## Tests

90 tests across 8 files in `tests/`, all passing:

| File | Covers |
|---|---|
| `test_cache.py` | `cache_key`, `read_cache`, `write_cache` |
| `test_evict_cache.py` | `evict_cache` LRU eviction |
| `test_scorer.py` | All 4 scoring strategies |
| `test_runner.py` | `run_case`, `run_suite` |
| `test_runner_cache.py` | Cache hit/miss in `run_case` |
| `test_reporter.py` | `compute_summary`, `print_result`, `save_json`, `save_markdown` |
| `test_utils.py` | `load_suite` validation, `load_baseline`, `load_agent`, `with_backoff` |
| `test_cli.py` | CLI flag parsing, `--clear-cache`, `--filter-id`, exit codes |
