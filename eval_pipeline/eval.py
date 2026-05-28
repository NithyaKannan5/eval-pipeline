import argparse
import asyncio
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from rich.console import Console

from eval_pipeline.reporter import (
    compute_summary,
    print_result,
    print_summary,
    save_json,
    save_markdown,
)
from eval_pipeline.runner import run_suite
from eval_pipeline.utils import load_agent, load_baseline, load_suite


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="eval-pipeline",
        description="Evaluate any LLM agent against a test suite.",
    )
    p.add_argument("--agent", metavar="PATH", help="Path to agent.py")
    p.add_argument("--suite", metavar="PATH", help="Path to suite.json")
    p.add_argument("--baseline", metavar="PATH", help="Baseline results JSON for regression detection")
    p.add_argument("--threshold", type=float, default=0.10, metavar="N",
                   help="Regression sensitivity — score drop threshold (default 0.10)")
    p.add_argument("--output", default="./results", metavar="DIR",
                   help="Output directory (default ./results)")
    p.add_argument("--concurrency", type=int, default=5, metavar="N",
                   help="Max parallel agent calls (default 5)")
    # Stretch goals
    p.add_argument("--watch", action="store_true",
                   help="Re-run eval whenever agent file changes")
    p.add_argument("--format", choices=["rich", "json"], default="rich", dest="fmt",
                   help="Output format: rich (default) or json (machine-readable for CI)")
    p.add_argument("--tags", nargs="+", metavar="TAG",
                   help="Filter test cases by tag (OR logic)")
    p.add_argument("--filter-id", nargs="*", metavar="ID", dest="filter_ids",
                   help="Run only test cases with these IDs")
    p.add_argument("--no-cache", action="store_true", dest="no_cache",
                   help="Disable response cache — always call the agent (default: cache enabled)")
    p.add_argument("--clear-cache", action="store_true", dest="clear_cache",
                   help="Delete all cached responses and exit")
    return p


async def _run_once(
    agent: Callable,
    cases: list[dict],
    baseline: dict[str, dict] | None,
    args: argparse.Namespace,
    console: Console,
    output_dir: Path,
    agent_path: str = "",
    agent_mtime: float = 0.0,
) -> int:
    n = len(cases)
    if args.fmt == "rich":
        console.print(f"\nRunning {n} test cases (async, concurrency={args.concurrency})...\n")

    wall_start = time.monotonic()

    def on_result(result: dict) -> None:
        if args.fmt == "json":
            print(json.dumps(result), flush=True)
        else:
            print_result(result, console)

    cache_dir: Path | None = None
    if not args.no_cache:
        cache_dir = Path.home() / ".eval_pipeline" / "cache"

    results = await run_suite(
        cases=cases,
        agent=agent,
        concurrency=args.concurrency,
        baseline=baseline,
        threshold=args.threshold,
        progress_callback=on_result,
        cache_dir=cache_dir,
        agent_path=agent_path,
        agent_mtime=agent_mtime,
    )

    wall_time = time.monotonic() - wall_start
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    summary = compute_summary(results)

    if args.fmt == "rich":
        print_summary(summary, wall_time, console)

    json_path = save_json(results, summary, output_dir, timestamp)
    md_path = save_markdown(results, summary, output_dir, timestamp)

    if args.fmt == "rich":
        console.print(f"\nReport saved → {json_path}")
        console.print(f"           → {md_path}\n")
    else:
        print(json.dumps({
            "timestamp": timestamp,
            "summary": summary,
            "json_path": str(json_path),
            "md_path": str(md_path),
        }), flush=True)

    has_regression = summary["regressions"] > 0
    fail_rate = 1.0 - summary["pass_rate"]
    if has_regression or fail_rate > args.threshold:
        return 1
    return 0


def _watch_loop(
    args: argparse.Namespace,
    cases: list[dict],
    baseline: dict[str, dict] | None,
    console: Console,
    output_dir: Path,
) -> None:
    agent_path = Path(args.agent)
    console.print("[yellow]Watch mode active — waiting for agent changes (Ctrl-C to stop)...[/yellow]\n")

    last_mtime: float | None = None
    first = True

    while True:
        try:
            mtime = agent_path.stat().st_mtime
        except OSError:
            time.sleep(1)
            continue

        if mtime != last_mtime:
            last_mtime = mtime
            if not first:
                console.print("\n[yellow]Agent changed — re-running...[/yellow]\n")
            first = False
            try:
                agent = load_agent(args.agent)
                try:
                    current_mtime = agent_path.stat().st_mtime
                except OSError:
                    current_mtime = 0.0
                asyncio.run(_run_once(
                    agent, cases, baseline, args, console, output_dir,
                    agent_path=str(agent_path.resolve()), agent_mtime=current_mtime,
                ))
            except Exception as exc:
                console.print(f"[red]Error: {exc}[/red]")

        time.sleep(1)


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    console = Console()

    if args.clear_cache:
        cache_dir = Path.home() / ".eval_pipeline" / "cache"
        files = list(cache_dir.glob("*.json")) if cache_dir.exists() else []
        for f in files:
            f.unlink(missing_ok=True)
        print(f"Cache cleared ({len(files)} files removed).")
        sys.exit(0)

    if not args.agent or not args.suite:
        parser.error("--agent and --suite are required")

    output_dir = Path(args.output)

    try:
        cases = load_suite(args.suite)
        baseline = load_baseline(args.baseline) if args.baseline else None
    except Exception as exc:
        console.print(f"[red]Error loading inputs: {exc}[/red]")
        sys.exit(1)

    if args.tags:
        cases = [c for c in cases if any(t in c.get("tags", []) for t in args.tags)]
        if not cases:
            console.print("[yellow]No test cases match the specified tags.[/yellow]")
            sys.exit(0)

    if args.filter_ids:
        cases = [c for c in cases if c["id"] in args.filter_ids]
        if not cases:
            console.print("[yellow]No test cases match the specified IDs.[/yellow]")
            sys.exit(0)

    if args.watch:
        try:
            _watch_loop(args, cases, baseline, console, output_dir)
        except KeyboardInterrupt:
            console.print("\n[yellow]Watch mode stopped.[/yellow]")
        sys.exit(0)

    try:
        agent = load_agent(args.agent)
    except Exception as exc:
        console.print(f"[red]Error loading agent: {exc}[/red]")
        sys.exit(1)

    agent_path_str = str(Path(args.agent).resolve())
    try:
        agent_mtime = Path(args.agent).stat().st_mtime
    except OSError:
        agent_mtime = 0.0

    exit_code = asyncio.run(_run_once(
        agent, cases, baseline, args, console, output_dir,
        agent_path=agent_path_str, agent_mtime=agent_mtime,
    ))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
