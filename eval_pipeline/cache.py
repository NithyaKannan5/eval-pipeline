"""Response cache for the eval pipeline.

Cache entries are stored as JSON files in cache_dir/<key>.json.
The key is a SHA-256 hex digest of agent_path + agent_mtime + input,
so any change to the agent file (new mtime) automatically invalidates
all of its cache entries.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


def cache_key(agent_path: str, agent_mtime: float, input_text: str) -> str:
    """Return a SHA-256 hex digest that uniquely identifies this (agent, input) pair."""
    raw = f"{agent_path}:{agent_mtime}:{input_text}"
    return hashlib.sha256(raw.encode()).hexdigest()


def read_cache(cache_dir: Path, key: str) -> dict | None:
    """Return cached entry dict or None on miss.

    Entry format: {"output": str, "meta": dict | None}
    """
    path = cache_dir / f"{key}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def write_cache(cache_dir: Path, key: str, output: str, meta: dict | None) -> None:
    """Persist an agent response to the cache."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{key}.json"
    path.write_text(json.dumps({"output": output, "meta": meta}))


def evict_cache(cache_dir: Path, max_entries: int = 1000) -> int:
    """Delete oldest .json files when count exceeds max_entries. Returns number deleted."""
    if not cache_dir.exists():
        return 0
    def _mtime(p: Path) -> float:
        try:
            return p.stat().st_mtime
        except OSError:
            return 0.0

    files = sorted(cache_dir.glob("*.json"), key=_mtime)
    excess = len(files) - max_entries
    if excess <= 0:
        return 0
    for f in files[:excess]:
        f.unlink(missing_ok=True)
    return excess
