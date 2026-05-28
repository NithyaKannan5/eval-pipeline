"""Tests for cache.evict_cache."""
import time
from pathlib import Path

import pytest

from eval_pipeline.cache import evict_cache, write_cache


def test_evict_cache_noop_when_dir_missing(tmp_path):
    missing = tmp_path / "no_such_dir"
    assert evict_cache(missing) == 0

def test_evict_cache_noop_when_under_limit(tmp_path):
    for i in range(5):
        write_cache(tmp_path, f"key{i}", f"out{i}", None)
    deleted = evict_cache(tmp_path, max_entries=10)
    assert deleted == 0
    assert len(list(tmp_path.glob("*.json"))) == 5

def test_evict_cache_deletes_excess(tmp_path):
    for i in range(10):
        write_cache(tmp_path, f"key{i:02d}", f"out{i}", None)
        time.sleep(0.01)  # ensure distinct mtimes
    deleted = evict_cache(tmp_path, max_entries=6)
    assert deleted == 4
    assert len(list(tmp_path.glob("*.json"))) == 6

def test_evict_cache_deletes_oldest(tmp_path):
    for i in range(5):
        write_cache(tmp_path, f"key{i:02d}", f"out{i}", None)
        time.sleep(0.01)
    evict_cache(tmp_path, max_entries=2)
    remaining = {p.stem for p in tmp_path.glob("*.json")}
    # key03 and key04 are newest — should survive
    assert "key03" in remaining
    assert "key04" in remaining

def test_evict_cache_returns_count(tmp_path):
    for i in range(8):
        write_cache(tmp_path, f"k{i}", f"out{i}", None)
    n = evict_cache(tmp_path, max_entries=3)
    assert n == 5
