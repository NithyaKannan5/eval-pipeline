import json
from pathlib import Path

from rich.console import Console


def _icon(result: dict) -> str:
    if result["regression"]:
        return "⚠️  REGR"
    if result["status"] == "error":
        return "💥 ERR "
    if result["status"] == "pass":
        return "✅ PASS"
    return "❌ FAIL"


def print_result(result: dict, console: Console) -> None:
    icon = _icon(result)
    rid = result["id"]
    ms = result["latency_ms"]
    cost = result["cost_usd"]

    if result["regression"]:
        d = result["regression_detail"]
        pct = int(d["drop"] * 100)
        console.print(f"{icon}   {rid} — accuracy dropped {pct}% vs baseline")
    elif result["status"] == "fail":
        exp = result["expected"]
        got = result["got"][:60].replace("\n", " ")
        console.print(f'{icon}   {rid} — {ms}ms  ${cost:.4f}  expected: "{exp}" | got: "{got}"')
    elif result["status"] == "error":
        console.print(f"{icon}   {rid} — {result.get('error', 'unknown error')[:80]}")
    else:
        console.print(f"{icon}   {rid} — {ms}ms  ${cost:.4f}")


def compute_summary(results: list[dict]) -> dict:
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "pass" and not r["regression"])
    failed = sum(1 for r in results if r["status"] in ("fail", "error") and not r["regression"])
    regressions = sum(1 for r in results if r["regression"])
    total_cost = sum(r["cost_usd"] for r in results)
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "regressions": regressions,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "total_cost_usd": round(total_cost, 6),
    }


def print_summary(summary: dict, wall_time_s: float, console: Console) -> None:
    total = summary["total"]
    passed = summary["passed"]
    console.print()
    console.rule()
    console.print(f"Pass Rate    : {passed}/{total} ({summary['pass_rate']:.0%})")
    console.print(f"Regressions  : {summary['regressions']}")
    console.print(f"Total Cost   : ${summary['total_cost_usd']:.4f}")
    console.print(f"Total Time   : {wall_time_s:.1f}s")
    console.rule()


def save_json(results: list[dict], summary: dict, output_dir: Path, timestamp: str) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"run_{timestamp}.json"
    payload = {
        "timestamp": timestamp,
        "summary": summary,
        "results": results,
    }
    path.write_text(json.dumps(payload, indent=2))
    return path


def _md_cell(s: str, limit: int = 0) -> str:
    """Escape pipe chars and optionally truncate for a markdown table cell."""
    s = s.replace("|", "\\|").replace("\n", " ")
    return s[:limit] if limit else s


def save_markdown(results: list[dict], summary: dict, output_dir: Path, timestamp: str) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"report_{timestamp}.md"

    rows = "\n".join(
        f"| {r['id']} | {_icon(r)} | {r['score']:.1f} | {r['latency_ms']}ms "
        f"| ${r['cost_usd']:.4f} | {_md_cell(r.get('expected', ''))} | {_md_cell(r.get('got', ''), 60)} |"
        for r in results
    )

    content = f"""# Eval Report — {timestamp}

## Summary

| Metric | Value |
|---|---|
| Pass Rate | {summary['passed']}/{summary['total']} ({summary['pass_rate']:.0%}) |
| Regressions | {summary['regressions']} |
| Failed | {summary['failed']} |
| Total Cost | ${summary['total_cost_usd']:.4f} |

## Results

| ID | Status | Score | Latency | Cost | Expected | Got |
|---|---|---|---|---|---|---|
{rows}
"""
    path.write_text(content)
    return path
