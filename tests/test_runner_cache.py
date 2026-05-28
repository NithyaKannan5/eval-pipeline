"""Tests for cache integration in runner.py"""
import asyncio
from pathlib import Path

import pytest

from eval_pipeline.runner import run_case


def _make_semaphore() -> asyncio.Semaphore:
    return asyncio.Semaphore(1)


async def _fake_agent(input_text: str) -> str:
    return "fake output"


def test_run_case_writes_to_cache(tmp_path):
    """First call should write result to cache."""
    case = {"id": "t1", "input": "hello", "expected_output": "fake output"}
    sem = _make_semaphore()
    asyncio.run(run_case(
        case, _fake_agent, sem,
        baseline=None, threshold=0.1,
        cache_dir=tmp_path, agent_path="/fake/agent.py", agent_mtime=1000.0,
    ))
    cache_files = list(tmp_path.glob("*.json"))
    assert len(cache_files) == 1


def test_run_case_reads_from_cache(tmp_path):
    """Second call with same inputs should hit cache, not call agent again."""
    case = {"id": "t1", "input": "hello", "expected_output": "fake output"}
    call_count = 0

    async def counting_agent(input_text: str) -> str:
        nonlocal call_count
        call_count += 1
        return "fake output"

    sem1 = _make_semaphore()
    asyncio.run(run_case(
        case, counting_agent, sem1,
        baseline=None, threshold=0.1,
        cache_dir=tmp_path, agent_path="/fake/agent.py", agent_mtime=1000.0,
    ))
    assert call_count == 1

    sem2 = _make_semaphore()
    asyncio.run(run_case(
        case, counting_agent, sem2,
        baseline=None, threshold=0.1,
        cache_dir=tmp_path, agent_path="/fake/agent.py", agent_mtime=1000.0,
    ))
    assert call_count == 1  # agent not called again


def test_run_case_no_cache_when_dir_is_none(tmp_path):
    """When cache_dir=None, no cache file is written."""
    case = {"id": "t1", "input": "hello", "expected_output": "fake output"}
    sem = _make_semaphore()
    asyncio.run(run_case(
        case, _fake_agent, sem,
        baseline=None, threshold=0.1,
        cache_dir=None, agent_path="/fake/agent.py", agent_mtime=1000.0,
    ))
    assert list(tmp_path.glob("*.json")) == []


def test_run_case_cache_miss_on_mtime_change(tmp_path):
    """Changing agent mtime should cause a cache miss."""
    case = {"id": "t1", "input": "hello", "expected_output": "fake output"}
    call_count = 0

    async def counting_agent(input_text: str) -> str:
        nonlocal call_count
        call_count += 1
        return "fake output"

    asyncio.run(run_case(
        case, counting_agent, _make_semaphore(),
        baseline=None, threshold=0.1,
        cache_dir=tmp_path, agent_path="/fake/agent.py", agent_mtime=1000.0,
    ))
    assert call_count == 1

    asyncio.run(run_case(
        case, counting_agent, _make_semaphore(),
        baseline=None, threshold=0.1,
        cache_dir=tmp_path, agent_path="/fake/agent.py", agent_mtime=2000.0,
    ))
    assert call_count == 2
