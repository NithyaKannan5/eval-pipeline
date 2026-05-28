"""Tests for runner.py — run_case result structure, regression detection, cost, error handling."""
import asyncio

import pytest

from eval_pipeline.runner import run_case, run_suite


def _sem(n=1):
    return asyncio.Semaphore(n)


async def _agent_ok(input_text: str) -> str:
    return "the answer is 42"


async def _agent_with_meta(input_text: str) -> tuple:
    return "the answer is 42", {"input_tokens": 100, "output_tokens": 20}


async def _agent_error(input_text: str) -> str:
    raise RuntimeError("agent exploded")


# ---------- result structure ----------

def test_run_case_result_has_required_keys():
    case = {"id": "t1", "input": "question", "expected_output": "42"}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=None, threshold=0.1))
    for key in ("id", "status", "input", "expected", "got", "score", "latency_ms", "cost_usd", "tags", "regression", "regression_detail"):
        assert key in result, f"missing key: {key}"

def test_run_case_pass_status():
    case = {"id": "t1", "input": "q", "expected_output": "42"}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=None, threshold=0.1))
    assert result["status"] == "pass"
    assert result["score"] >= 0.7

def test_run_case_fail_status():
    case = {"id": "t1", "input": "q", "expected_output": "xyz_not_in_output"}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=None, threshold=0.1))
    assert result["status"] == "fail"
    assert result["score"] == 0.0

def test_run_case_error_status():
    case = {"id": "t1", "input": "q", "expected_output": "42"}
    result = asyncio.run(run_case(case, _agent_error, _sem(), baseline=None, threshold=0.1))
    assert result["status"] == "error"
    assert result["score"] == 0.0
    assert "agent exploded" in result["error"]

def test_run_case_id_preserved():
    case = {"id": "my-test-42", "input": "q", "expected_output": ""}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=None, threshold=0.1))
    assert result["id"] == "my-test-42"

def test_run_case_tags_preserved():
    case = {"id": "t1", "input": "q", "expected_output": "", "tags": ["smoke", "fast"]}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=None, threshold=0.1))
    assert result["tags"] == ["smoke", "fast"]

def test_run_case_latency_ms_is_non_negative():
    case = {"id": "t1", "input": "q", "expected_output": ""}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=None, threshold=0.1))
    assert result["latency_ms"] >= 0

def test_run_case_cost_is_positive():
    case = {"id": "t1", "input": "question text", "expected_output": ""}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=None, threshold=0.1))
    assert result["cost_usd"] > 0


# ---------- cost with meta ----------

def test_run_case_uses_exact_tokens_from_meta():
    case = {"id": "t1", "input": "q", "expected_output": ""}
    result = asyncio.run(run_case(case, _agent_with_meta, _sem(), baseline=None, threshold=0.1))
    # 100 input @ $3/1M + 20 output @ $15/1M = $0.0003 + $0.0003 = $0.0006
    expected_cost = round(100 * 3e-6 + 20 * 15e-6, 6)
    assert abs(result["cost_usd"] - expected_cost) < 1e-7


# ---------- regression detection ----------

def test_run_case_no_regression_when_score_improves():
    case = {"id": "t1", "input": "q", "expected_output": "the answer is 42"}
    baseline = {"t1": {"score": 0.5}}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=baseline, threshold=0.1))
    assert result["regression"] is False

def test_run_case_regression_detected_on_score_drop():
    case = {"id": "t1", "input": "q", "expected_output": "xyz_not_in_output"}
    baseline = {"t1": {"score": 1.0}}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=baseline, threshold=0.1))
    assert result["regression"] is True
    assert result["regression_detail"]["drop"] > 0.1

def test_run_case_no_regression_within_threshold():
    case = {"id": "t1", "input": "q", "expected_output": "xyz_not_in_output"}
    baseline = {"t1": {"score": 0.05}}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=baseline, threshold=0.1))
    assert result["regression"] is False

def test_run_case_regression_detail_keys():
    case = {"id": "t1", "input": "q", "expected_output": "xyz_not_in_output"}
    baseline = {"t1": {"score": 1.0}}
    result = asyncio.run(run_case(case, _agent_ok, _sem(), baseline=baseline, threshold=0.1))
    assert result["regression"] is True
    detail = result["regression_detail"]
    assert "baseline_score" in detail
    assert "current_score" in detail
    assert "drop" in detail


# ---------- run_suite ----------

def test_run_suite_returns_all_results():
    cases = [
        {"id": "t1", "input": "q1", "expected_output": "42"},
        {"id": "t2", "input": "q2", "expected_output": "42"},
    ]
    results = asyncio.run(run_suite(cases, _agent_ok, concurrency=2, baseline=None, threshold=0.1))
    assert len(results) == 2

def test_run_suite_preserves_order():
    cases = [{"id": f"t{i}", "input": "q", "expected_output": ""} for i in range(5)]
    results = asyncio.run(run_suite(cases, _agent_ok, concurrency=3, baseline=None, threshold=0.1))
    assert [r["id"] for r in results] == [f"t{i}" for i in range(5)]

def test_run_suite_calls_progress_callback():
    cases = [{"id": "t1", "input": "q", "expected_output": ""}]
    seen = []
    def cb(r): seen.append(r["id"])
    asyncio.run(run_suite(cases, _agent_ok, concurrency=1, baseline=None, threshold=0.1, progress_callback=cb))
    assert seen == ["t1"]
