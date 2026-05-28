"""Tests for eval.py CLI — argument parsing, --clear-cache, --filter-id, --tags."""
import json
import subprocess
import sys
from pathlib import Path

import pytest


_PYTHON = sys.executable
_EVAL_BIN = str(Path(_PYTHON).parent / "eval-pipeline")
_SUITE = Path(__file__).parent / "suite.json"
_MOCK_AGENT = Path(__file__).parent.parent / "examples" / "mock_agent.py"


def _run(*args) -> subprocess.CompletedProcess:
    return subprocess.run([_EVAL_BIN] + list(args), capture_output=True, text=True)


# ---------- required args ----------

def test_missing_agent_and_suite_exits_nonzero():
    r = _run()
    assert r.returncode != 0

def test_missing_agent_exits_nonzero():
    r = _run("--suite", str(_SUITE))
    assert r.returncode != 0

def test_missing_suite_exits_nonzero():
    r = _run("--agent", str(_MOCK_AGENT))
    assert r.returncode != 0


# ---------- --clear-cache ----------

def test_clear_cache_exits_zero_without_agent_suite(tmp_path):
    # should work without --agent / --suite
    r = _run("--clear-cache")
    assert r.returncode == 0

def test_clear_cache_prints_message(tmp_path):
    r = _run("--clear-cache")
    assert "Cache cleared" in r.stdout + r.stderr

def test_clear_cache_removes_files(tmp_path):
    cache_dir = Path.home() / ".eval_pipeline" / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    sentinel = cache_dir / "_test_sentinel_file.json"
    sentinel.write_text("{}")
    r = _run("--clear-cache")
    assert r.returncode == 0
    assert not sentinel.exists()


# ---------- --tags filtering ----------

def test_tags_filter_exits_zero_with_match(tmp_path):
    r = _run("--agent", str(_MOCK_AGENT), "--suite", str(_SUITE),
             "--tags", "smoke", "--output", str(tmp_path))
    assert r.returncode == 0

def test_tags_filter_no_match_exits_zero(tmp_path):
    r = _run("--agent", str(_MOCK_AGENT), "--suite", str(_SUITE),
             "--tags", "nonexistent_tag_xyz", "--output", str(tmp_path))
    assert r.returncode == 0
    assert "No test cases match" in r.stdout + r.stderr


# ---------- --filter-id ----------

def test_filter_id_runs_only_specified_case(tmp_path):
    suite = json.loads(_SUITE.read_text())
    first_id = suite[0]["id"]
    r = _run("--agent", str(_MOCK_AGENT), "--suite", str(_SUITE),
             "--filter-id", first_id, "--output", str(tmp_path), "--format", "json")
    assert r.returncode == 0
    # Only one result line should appear (newline-delimited JSON, first line is the result)
    result_lines = [l for l in r.stdout.strip().splitlines() if l.startswith("{")]
    case_results = [json.loads(l) for l in result_lines if "id" in json.loads(l) and "summary" not in json.loads(l)]
    assert all(r["id"] == first_id for r in case_results)

def test_filter_id_no_match_exits_zero(tmp_path):
    r = _run("--agent", str(_MOCK_AGENT), "--suite", str(_SUITE),
             "--filter-id", "id_that_does_not_exist", "--output", str(tmp_path))
    assert r.returncode == 0
    assert "No test cases match" in r.stdout + r.stderr


# ---------- --format json ----------

def test_format_json_output_is_valid_ndjson(tmp_path):
    r = _run("--agent", str(_MOCK_AGENT), "--suite", str(_SUITE),
             "--format", "json", "--output", str(tmp_path))
    # returncode may be 1 if some cases fail/error — we just verify output is valid NDJSON
    lines = [l for l in r.stdout.strip().splitlines() if l.strip()]
    assert len(lines) > 0, "expected at least one JSON line"
    for line in lines:
        json.loads(line)  # should not raise
