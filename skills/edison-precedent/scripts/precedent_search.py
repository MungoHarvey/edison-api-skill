#!/usr/bin/env python3
"""
skills/edison-precedent/scripts/precedent_search.py

Submit Precedent ("HasAnyone") queries to the Edison platform.
Supports single queries, chained follow-ups, and batch mode.

Usage:
    python precedent_search.py --query "Has anyone done X in Y?"
    python precedent_search.py --batch queries.txt --output results/out.md
    python precedent_search.py --query "..." --continued-from <task_id>
"""
# /// script
# requires-python = ">=3.11"
# dependencies = ["edison-client", "python-dotenv"]
# ///

import argparse
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "_common"))
from edison_retry import (
    add_retry_args, load_api_key, submit_with_retry, truncation_prefix,
    DEFAULT_MAX_STEPS,
)
from edison_contract import (
    submit, poll, to_json, submitted_json, error_json, emit_and_exit,
    EXPECTED_SECONDS, MAX_SECONDS,
)
import json
import re
from pathlib import Path
from datetime import datetime

# ── Environment setup (shared loader) ─────────────────────────────────────────
from env_loader import load_env
load_env(__file__)

try:
    from edison_client import EdisonClient, JobNames
    from edison_client.models.app import TaskRequest
except ImportError:
    print("✗ edison-client not installed. Run setup_venv.sh first.", file=sys.stderr)
    sys.exit(1)


def run_precedent_query(
    client: EdisonClient,
    query: str,
    continued_from: str | None = None,
    max_steps: int = DEFAULT_MAX_STEPS,
    max_retries: int = 3,
) -> dict:
    """Run a single precedent query and return a result dict."""
    def _build_task(budget: int) -> TaskRequest:
        runtime_config: dict = {"max_steps": budget}
        if continued_from:
            runtime_config["continued_job_id"] = continued_from
        return TaskRequest(
            name=JobNames.PRECEDENT,
            query=query,
            runtime_config=runtime_config,
        )

    print(f"  Querying: {query!r}", file=sys.stderr)
    response, was_truncated = submit_with_retry(client, _build_task, max_steps, max_retries)

    task_id = getattr(response, "task_id", getattr(response, "id", "unknown"))

    answer = getattr(response, "answer", "No answer returned.")
    formatted = getattr(response, "formatted_answer", None)
    if was_truncated:
        prefix = truncation_prefix(max_retries + 1, max_steps)
        answer = prefix + answer
        if formatted:
            formatted = prefix + formatted

    return {
        "query": query,
        "answer": answer,
        "formatted_answer": formatted,
        "has_successful_answer": getattr(response, "has_successful_answer", None),
        "task_id": task_id,
        "was_truncated": was_truncated,
    }


def render_result(result: dict, index: int = 1) -> str:
    """Render a single result as a Markdown section."""
    success_label = {True: "✓ Yes / Found", False: "✗ Not found / Ambiguous", None: "Unknown"}.get(
        result["has_successful_answer"]
    )

    lines = [
        f"## Query {index}: {result['query']}",
        "",
        f"**Result:** {success_label}",
        "",
        dedupe_verdict(result["formatted_answer"] or result["answer"]),
        "",
        f"*Task ID: `{result['task_id']}`*",
        "",
        "---",
        "",
    ]
    return "\n".join(lines)


SKILL = "precedent"


def run_submit(client, query, continued_from=None, max_steps=DEFAULT_MAX_STEPS) -> dict:
    """Submit async; return the {task_id, status:submitted, expected/max} contract object."""
    def _build(budget):
        rt = {"max_steps": budget}
        if continued_from:
            rt["continued_job_id"] = continued_from
        return TaskRequest(name=JobNames.PRECEDENT, query=query, runtime_config=rt)
    task_id = submit(client, _build(max_steps))
    return submitted_json(task_id, skill=SKILL,
                          expected_seconds=EXPECTED_SECONDS[SKILL],
                          max_seconds=MAX_SECONDS[SKILL])


def run_poll(client, task_id) -> dict:
    """Poll a submitted task; return the contract JSON for its current status."""
    try:
        resp = poll(client, task_id)
    except Exception as e:
        return error_json(f"poll failed: {e}", skill=SKILL, task_id=task_id)
    if resp is None:
        return error_json("task not found", skill=SKILL, task_id=task_id)
    return to_json(resp, skill=SKILL,
                   expected_seconds=EXPECTED_SECONDS[SKILL],
                   max_seconds=MAX_SECONDS[SKILL])


def dedupe_verdict(text: str) -> str:
    """The precedent agent emits 'Yes. ## Answer\\n\\nYes. ...'. Drop the leading
    verdict prefix so the heading + body remain with a single verdict. No-op otherwise."""
    return re.sub(r"^(Yes|No)\.\s+(?=##\s*Answer\b)", "", text, count=1)


def main():
    parser = argparse.ArgumentParser(description="Edison Precedent Search")
    group = parser.add_mutually_exclusive_group(required=False)
    group.add_argument("--query", help="Single precedent question")
    group.add_argument("--batch", metavar="FILE", help="Text file with one question per line")

    parser.add_argument("--submit", action="store_true",
                        help="Submit async; print {task_id, status:submitted} JSON and exit")
    parser.add_argument("--poll", metavar="TASK_ID",
                        help="Poll a submitted task; print JSON and exit by status (0/2/3/4)")
    parser.add_argument("--json", action="store_true",
                        help="Emit JSON (per-result list) instead of Markdown")
    parser.add_argument("--verbose", action="store_true",
                        help="Verbose mode (parity with literature; includes raw fields in --json)")
    parser.add_argument("--continued-from", metavar="TASK_ID",
                        help="Chain this query as a follow-up (single-query mode only)")
    parser.add_argument("--output", metavar="PATH",
                        help="Save Markdown results to this file")
    add_retry_args(parser)
    args = parser.parse_args()

    max_retries = 0 if args.no_retry else args.max_retries
    api_key = load_api_key()
    client = EdisonClient(api_key=api_key)

    # ── Agent contract: async dispatch (blocking remains the default) ──────────
    if args.poll:
        emit_and_exit(run_poll(client, args.poll))
    if args.submit:
        if not args.query:
            parser.error("--submit requires --query")
        emit_and_exit(run_submit(client, args.query, args.continued_from, args.max_steps))
    if not args.query and not args.batch:
        parser.error("one of --query, --batch, or --poll is required")

    # ── Collect queries ───────────────────────────────────────────────────────
    if args.query:
        queries = [args.query]
    else:
        batch_path = Path(args.batch)
        if not batch_path.exists():
            print(f"✗ Batch file not found: {batch_path}", file=sys.stderr)
            sys.exit(1)
        queries = [
            line.strip()
            for line in batch_path.read_text().splitlines()
            if line.strip() and not line.startswith("#")
        ]
        print(f"Loaded {len(queries)} queries from {batch_path}", file=sys.stderr)

    # ── Run queries ───────────────────────────────────────────────────────────
    results = []
    for i, query in enumerate(queries, 1):
        print(f"\n[{i}/{len(queries)}] Running precedent search ...", file=sys.stderr)
        continued_from = args.continued_from if (i == 1 and args.query) else None
        result = run_precedent_query(
            client, query, continued_from,
            max_steps=args.max_steps, max_retries=max_retries,
        )
        results.append(result)

    if args.json:
        print(json.dumps(results, default=str))
        sys.exit(2 if any(r.get("was_truncated") or r.get("has_successful_answer") is False
                          for r in results) else 0)

    # ── Render output ─────────────────────────────────────────────────────────
    header = [
        "# Edison Precedent Search Results",
        f"*Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}*",
        f"*Queries run: {len(results)}*",
        "",
    ]
    body = "".join(render_result(r, i) for i, r in enumerate(results, 1))
    full_output = "\n".join(header) + "\n" + body

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(full_output, encoding="utf-8")
        print(f"\n✓ Results saved to: {out_path}", file=sys.stderr)
    else:
        print(full_output)

    # Print task IDs for chaining
    print("\n=== TASK IDs (for follow-up chaining) ===", file=sys.stderr)
    for r in results:
        print(f"  {r['task_id']}  ← {r['query'][:60]}...", file=sys.stderr)

    # Exit 2 if any result was truncated or has no successful answer
    any_bad = any(
        r.get("was_truncated") or r.get("has_successful_answer") is False
        for r in results
    )
    if any_bad:
        sys.exit(2)


if __name__ == "__main__":
    main()
