"""Tests for eval_pipeline/cache.py"""
import json
from pathlib import Path

import pytest

from eval_pipeline.cache import cache_key, read_cache, write_cache


def test_cache_key_is_deterministic():
    k1 = cache_key("/path/agent.py", 1234567890.0, "hello input")
    k2 = cache_key("/path/agent.py", 1234567890.0, "hello input")
    assert k1 == k2


def test_cache_key_differs_on_input():
    k1 = cache_key("/path/agent.py", 1234567890.0, "input A")
    k2 = cache_key("/path/agent.py", 1234567890.0, "input B")
    assert k1 != k2


def test_cache_key_differs_on_mtime():
    k1 = cache_key("/path/agent.py", 1000.0, "same input")
    k2 = cache_key("/path/agent.py", 2000.0, "same input")
    assert k1 != k2


def test_cache_key_differs_on_agent_path():
    k1 = cache_key("/agents/a.py", 1000.0, "same input")
    k2 = cache_key("/agents/b.py", 1000.0, "same input")
    assert k1 != k2


def test_read_cache_miss(tmp_path):
    result = read_cache(tmp_path, "nonexistentkey")
    assert result is None


def test_write_then_read_cache(tmp_path):
    write_cache(tmp_path, "mykey", "agent output", {"input_tokens": 10, "output_tokens": 5})
    result = read_cache(tmp_path, "mykey")
    assert result is not None
    assert result["output"] == "agent output"
    assert result["meta"] == {"input_tokens": 10, "output_tokens": 5}


def test_write_then_read_cache_no_meta(tmp_path):
    write_cache(tmp_path, "mykey2", "some output", None)
    result = read_cache(tmp_path, "mykey2")
    assert result is not None
    assert result["output"] == "some output"
    assert result["meta"] is None


def test_write_creates_cache_dir(tmp_path):
    nested = tmp_path / "a" / "b"
    write_cache(nested, "k", "out", None)
    assert (nested / "k.json").exists()


def test_cache_file_is_valid_json(tmp_path):
    write_cache(tmp_path, "jsonkey", "output text", {"x": 1})
    data = json.loads((tmp_path / "jsonkey.json").read_text())
    assert data["output"] == "output text"
    assert data["meta"] == {"x": 1}
