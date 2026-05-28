"""Tests for scorer.py — exact, contains, semantic, and llm scorer types."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import eval_pipeline.scorer as scorer_module
from eval_pipeline.scorer import score_result


@pytest.fixture(autouse=True)
def reset_async_client():
    scorer_module._async_client = None
    yield
    scorer_module._async_client = None


# ---------- exact ----------

def test_exact_match():
    assert asyncio.run(score_result("Hello World", "Hello World", "exact")) == 1.0

def test_exact_case_sensitive_no_match():
    assert asyncio.run(score_result("hello world", "Hello World", "exact")) == 0.0

def test_exact_empty_expected():
    assert asyncio.run(score_result("anything", "", "exact")) == 1.0


# ---------- contains ----------

def test_contains_full_match_scores_1():
    assert asyncio.run(score_result("shakespeare", "shakespeare", "contains")) == 1.0

def test_contains_substring_scores_07():
    assert asyncio.run(score_result("The answer is 4 here", "4", "contains")) == 0.7

def test_contains_miss_scores_0():
    assert asyncio.run(score_result("I don't know", "Shakespeare", "contains")) == 0.0

def test_contains_empty_expected():
    assert asyncio.run(score_result("anything", "", "contains")) == 1.0


# ---------- semantic ----------

def test_semantic_identical_strings():
    score = asyncio.run(score_result("check weather", "check weather", "semantic"))
    assert score == 1.0

def test_semantic_similar_strings_above_threshold():
    score = asyncio.run(score_result("book a flight to NYC", "flight booking NYC", "semantic"))
    assert score >= 0.4

def test_semantic_dissimilar_strings_below_threshold():
    score = asyncio.run(score_result("play jazz music loudly", "send an email now", "semantic"))
    assert score < 0.5

def test_semantic_empty_expected():
    score = asyncio.run(score_result("anything", "", "semantic"))
    assert score == 1.0


# ---------- llm ----------

def _mock_llm_client(verdict_text: str):
    mock_response = MagicMock()
    mock_response.content = [MagicMock(text=verdict_text)]
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.messages.create = AsyncMock(return_value=mock_response)
    return mock_client

def test_llm_pass_verdict():
    with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test"}), \
         patch("eval_pipeline.scorer.anthropic.AsyncAnthropic", return_value=_mock_llm_client("PASS")):
        score = asyncio.run(score_result("four", "4", "llm"))
    assert score == 1.0

def test_llm_fail_verdict():
    with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test"}), \
         patch("eval_pipeline.scorer.anthropic.AsyncAnthropic", return_value=_mock_llm_client("FAIL")):
        score = asyncio.run(score_result("I don't know", "Shakespeare", "llm"))
    assert score == 0.0

def test_llm_partial_verdict():
    with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test"}), \
         patch("eval_pipeline.scorer.anthropic.AsyncAnthropic", return_value=_mock_llm_client("PARTIAL — captures some intent")):
        score = asyncio.run(score_result("flight mentioned", "book flight", "llm"))
    assert score == 0.5

def test_llm_unknown_verdict_defaults_to_fail():
    with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test"}), \
         patch("eval_pipeline.scorer.anthropic.AsyncAnthropic", return_value=_mock_llm_client("UNKNOWN")):
        score = asyncio.run(score_result("output", "expected", "llm"))
    assert score == 0.0


# ---------- default and errors ----------

def test_default_scorer_behaves_like_contains():
    score = asyncio.run(score_result("The answer is 4 here", "4"))
    assert score == 0.7

def test_unknown_scorer_raises_value_error():
    with pytest.raises(ValueError, match="Unknown scorer"):
        asyncio.run(score_result("output", "expected", "bad_scorer"))
