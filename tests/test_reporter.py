"""Tests for reporter.py — compute_summary, save_json, save_markdown, _icon."""
import json
from pathlib import Path

import pytest

from eval_pipeline.reporter import compute_summary, save_json, save_markdown


def _result(id="t1", status="pass", score=1.0, regression=False, cost=0.001, latency=50, tags=None):
    return {
        "id": id,
        "status": status,
        "input": "input text",
        "expected": "expected",
        "got": "got text",
        "score": score,
        "latency_ms": latency,
        "cost_usd": cost,
        "tags": tags or [],
        "regression": regression,
        "regression_detail": {"baseline_score": 1.0, "current_score": score, "drop": 1.0 - score} if regression else None,
    }


# ---------- compute_summary ----------

def test_compute_summary_all_pass():
    results = [_result("t1", "pass"), _result("t2", "pass")]
    s = compute_summary(results)
    assert s["total"] == 2
    assert s["passed"] == 2
    assert s["failed"] == 0
    assert s["pass_rate"] == 1.0

def test_compute_summary_mixed():
    results = [_result("t1", "pass"), _result("t2", "fail", score=0.0), _result("t3", "error", score=0.0)]
    s = compute_summary(results)
    assert s["total"] == 3
    assert s["passed"] == 1
    assert s["failed"] == 2

def test_compute_summary_with_regression():
    results = [_result("t1", "pass", regression=True, score=0.5)]
    s = compute_summary(results)
    assert s["regressions"] == 1
    assert s["passed"] == 0  # regression disqualifies from passed count

def test_compute_summary_empty():
    s = compute_summary([])
    assert s["total"] == 0
    assert s["pass_rate"] == 0.0

def test_compute_summary_total_cost():
    results = [_result(cost=0.001), _result(cost=0.002)]
    s = compute_summary(results)
    assert abs(s["total_cost_usd"] - 0.003) < 1e-9


# ---------- save_json ----------

def test_save_json_creates_file(tmp_path):
    results = [_result()]
    path = save_json(results, compute_summary(results), tmp_path, "20240101_120000")
    assert path.exists()
    assert path.name == "run_20240101_120000.json"

def test_save_json_content_is_valid(tmp_path):
    results = [_result("t1", "pass")]
    path = save_json(results, compute_summary(results), tmp_path, "ts")
    data = json.loads(path.read_text())
    assert "summary" in data
    assert "results" in data
    assert data["results"][0]["id"] == "t1"

def test_save_json_creates_output_dir(tmp_path):
    results = [_result()]
    nested = tmp_path / "out" / "nested"
    save_json(results, compute_summary(results), nested, "ts")
    assert nested.exists()


# ---------- save_markdown ----------

def test_save_markdown_creates_file(tmp_path):
    results = [_result()]
    path = save_markdown(results, compute_summary(results), tmp_path, "20240101_120000")
    assert path.exists()
    assert path.name == "report_20240101_120000.md"

def test_save_markdown_contains_summary_table(tmp_path):
    results = [_result("t1", "pass")]
    path = save_markdown(results, compute_summary(results), tmp_path, "ts")
    content = path.read_text()
    assert "Pass Rate" in content
    assert "t1" in content

def test_save_markdown_contains_timestamp(tmp_path):
    results = [_result()]
    path = save_markdown(results, compute_summary(results), tmp_path, "20991231_235959")
    assert "20991231_235959" in path.read_text()
