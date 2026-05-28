# eval-pipeline

Evaluate any LLM agent against a test suite, score outputs, detect regressions, and generate structured reports — all from a single terminal command.

## Install

```bash
pip install .
```

## Usage

```bash
eval-pipeline --agent examples/my_agent.py --suite tests/suite.json
```

### All flags

| Flag | Default | Description |
|---|---|---|
| `--agent` | required | Path to agent.py exposing `async def agent(input: str) -> str` |
| `--suite` | required | Path to suite.json test file |
| `--baseline` | — | Previous results JSON for regression comparison |
| `--threshold` | `0.10` | Score drop threshold to flag as regression |
| `--output` | `./results` | Output directory |
| `--concurrency` | `5` | Max parallel agent calls |
| `--watch` | off | Re-run eval on agent file change |
| `--format` | `rich` | `rich` (terminal) or `json` (CI-friendly stdout) |
| `--tags` | — | Filter test cases by tag (OR logic) |
| `--filter-id` | — | Run only test cases with these IDs |
| `--no-cache` | off | Disable response cache — always call the agent |
| `--clear-cache` | off | Delete all cached responses and exit |

### Example: regression detection

```bash
# First run — saves baseline
eval-pipeline --agent examples/my_agent.py --suite tests/suite.json

# Second run — compare against baseline
eval-pipeline --agent examples/my_agent.py --suite tests/suite.json \
  --baseline results/run_20260427_120000.json
```

### Example: CI usage

```bash
# Exits with code 1 on regression or fail rate > threshold
eval-pipeline --agent my_agent.py --suite tests/suite.json --format json
echo "Exit code: $?"
```

## Agent interface

Your agent file must expose:

```python
async def agent(input: str) -> str:
    ...
```

For accurate cost tracking, optionally return token counts:

```python
async def agent(input: str) -> tuple[str, dict]:
    ...
    return output, {"input_tokens": 42, "output_tokens": 17}
```

## Test suite format

```json
[
  {
    "id": "test_01",
    "input": "Book a flight to NYC next Friday",
    "expected_output": "book flight",
    "tags": ["tool_use", "intent"]
  }
]
```

## Scoring

| Result | Score |
|---|---|
| Exact match | 1.0 |
| Output contains expected | 0.7 |
| Miss | 0.0 |

## Output

```
Running 10 test cases (async, concurrency=5)...

✅ PASS   test_01 — 142ms  $0.0012
✅ PASS   test_02 — 310ms  $0.0031
⚠️  REGR   test_07 — accuracy dropped 14% vs baseline
❌ FAIL   test_12 — expected: "book flight" | got: "search web"

─────────────────────────────────────────────
Pass Rate    : 8/10 (80%)
Regressions  : 1
Total Cost   : $0.0210
Total Time   : 2.4s
─────────────────────────────────────────────

Report saved → results/run_20260427_120000.json
           → results/report_20260427_120000.md
```
