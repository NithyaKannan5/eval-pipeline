"""Tests for utils.py — load_suite, load_baseline, load_agent, with_backoff."""
import asyncio
import json
import textwrap
from pathlib import Path

import pytest

from eval_pipeline.utils import load_agent, load_baseline, load_suite, with_backoff


# ---------- load_suite ----------

def _write_suite(tmp_path: Path, data) -> str:
    p = tmp_path / "suite.json"
    p.write_text(json.dumps(data))
    return str(p)

def test_load_suite_returns_list(tmp_path):
    path = _write_suite(tmp_path, [{"id": "t1", "input": "hi"}])
    result = load_suite(path)
    assert isinstance(result, list)
    assert result[0]["id"] == "t1"

def test_load_suite_rejects_non_array(tmp_path):
    path = _write_suite(tmp_path, {"id": "t1"})
    with pytest.raises(ValueError, match="JSON array"):
        load_suite(path)

def test_load_suite_rejects_invalid_scorer(tmp_path):
    path = _write_suite(tmp_path, [{"id": "t1", "input": "hi", "scorer": "fuzzy"}])
    with pytest.raises(ValueError, match="invalid scorer"):
        load_suite(path)

def test_load_suite_accepts_valid_scorers(tmp_path):
    cases = [
        {"id": "t1", "input": "hi", "scorer": "exact"},
        {"id": "t2", "input": "hi", "scorer": "contains"},
        {"id": "t3", "input": "hi", "scorer": "semantic"},
        {"id": "t4", "input": "hi", "scorer": "llm"},
    ]
    path = _write_suite(tmp_path, cases)
    result = load_suite(path)
    assert len(result) == 4

def test_load_suite_rejects_missing_id(tmp_path):
    path = _write_suite(tmp_path, [{"input": "hi"}])
    with pytest.raises(ValueError, match="missing required field 'id'"):
        load_suite(path)

def test_load_suite_rejects_missing_input(tmp_path):
    path = _write_suite(tmp_path, [{"id": "t1"}])
    with pytest.raises(ValueError, match="missing required field 'input'"):
        load_suite(path)

def test_load_suite_error_includes_case_id(tmp_path):
    path = _write_suite(tmp_path, [{"id": "bad-case", "input": "hi", "scorer": "nope"}])
    with pytest.raises(ValueError, match="bad-case"):
        load_suite(path)


# ---------- load_baseline ----------

def _write_baseline(tmp_path: Path, data) -> str:
    p = tmp_path / "baseline.json"
    p.write_text(json.dumps(data))
    return str(p)

def test_load_baseline_from_raw_list(tmp_path):
    path = _write_baseline(tmp_path, [{"id": "t1", "score": 0.9}])
    result = load_baseline(path)
    assert "t1" in result
    assert result["t1"]["score"] == 0.9

def test_load_baseline_from_report_format(tmp_path):
    path = _write_baseline(tmp_path, {"timestamp": "x", "results": [{"id": "t1", "score": 0.7}]})
    result = load_baseline(path)
    assert "t1" in result

def test_load_baseline_keyed_by_id(tmp_path):
    path = _write_baseline(tmp_path, [{"id": "a", "score": 1.0}, {"id": "b", "score": 0.5}])
    result = load_baseline(path)
    assert set(result.keys()) == {"a", "b"}


# ---------- load_agent ----------

def test_load_agent_returns_callable(tmp_path):
    agent_file = tmp_path / "my_agent.py"
    agent_file.write_text("async def agent(input: str) -> str:\n    return 'hi'\n")
    fn = load_agent(str(agent_file))
    assert callable(fn)

def test_load_agent_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_agent(str(tmp_path / "missing.py"))

def test_load_agent_no_agent_callable(tmp_path):
    agent_file = tmp_path / "bad_agent.py"
    agent_file.write_text("def not_agent(x): return x\n")
    with pytest.raises(AttributeError, match="callable named `agent`"):
        load_agent(str(agent_file))


# ---------- with_backoff ----------

def test_with_backoff_succeeds_on_first_try():
    calls = []
    async def fn(x):
        calls.append(x)
        return x * 2
    result = asyncio.run(with_backoff(fn, 3))
    assert result == 6
    assert len(calls) == 1

def test_with_backoff_retries_on_rate_limit():
    attempts = []
    async def flaky(x):
        attempts.append(x)
        if len(attempts) < 3:
            raise Exception("429 Too Many Requests")
        return "ok"
    result = asyncio.run(with_backoff(flaky, "input", max_retries=3))
    assert result == "ok"
    assert len(attempts) == 3

def test_with_backoff_raises_non_rate_limit_immediately():
    async def bad(x):
        raise ValueError("something else")
    with pytest.raises(ValueError, match="something else"):
        asyncio.run(with_backoff(bad, "x", max_retries=3))

def test_with_backoff_exhausts_retries_and_raises():
    async def always_rate_limit(x):
        raise Exception("rate limit exceeded")
    with pytest.raises(Exception, match="rate limit"):
        asyncio.run(with_backoff(always_rate_limit, "x", max_retries=2))
