#!/usr/bin/env python3
"""
skills/edison-evaluation/scripts/benchmark_latency.py

Measure real submit-time and completion-time for literature + precedent, to seed
the agent contract's EXPECTED_SECONDS / MAX_SECONDS (edison_contract.py).

Submits all queries concurrently (async) so wall-clock ~= the slowest query.
Records {skill, query, submit_s, complete_s, status, task_id} to JSONL and prints
a Markdown table. n is small (1-2 per skill) — high variance; treat as order-of-magnitude.

Usage:
    .venv/Scripts/python.exe skills/edison-evaluation/scripts/benchmark_latency.py \
        --output results/skill_latency.md
"""
# /// script
# requires-python = ">=3.11"
# dependencies = ["edison-client", "python-dotenv"]
# ///
import argparse
import asyncio
import json
import os
import sys
import time
import pathlib
from datetime import datetime
from statistics import median

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "_common"))
from env_loader import load_env
load_env(__file__)

try:
    from edison_client import EdisonClient, JobNames
except ImportError:
    print("edison-client not installed", file=sys.stderr)
    sys.exit(1)

POLL_INTERVAL = 15
WALLCLOCK_CEILING = 1500  # 25 min

QUERIES = [
    ("literature", JobNames.LITERATURE,
     "What are the main mechanisms of action of SGLT2 inhibitors in heart failure?"),
    ("precedent", JobNames.PRECEDENT,
     "Has anyone used machine learning to predict protein melting temperature?"),
]


async def bench_one(client, skill, job, query, max_steps):
    t0 = time.monotonic()
    task = {"name": job, "query": query, "runtime_config": {"max_steps": max_steps}}
    tid = await client.acreate_task(task)
    submit_s = time.monotonic() - t0
    print(f"  [{skill}] submitted in {submit_s:.2f}s -> {tid}", file=sys.stderr)
    status = "unknown"
    while True:
        await asyncio.sleep(POLL_INTERVAL)
        r = await client.aget_task(tid)
        status = (getattr(r, "status", "") or "").lower()
        if status in ("success", "failed", "error"):
            break
        if time.monotonic() - t0 > WALLCLOCK_CEILING:
            status = "ceiling"
            break
    complete_s = time.monotonic() - t0
    print(f"  [{skill}] {status} in {complete_s:.0f}s", file=sys.stderr)
    return {"skill": skill, "query": query, "task_id": tid,
            "submit_s": round(submit_s, 2), "complete_s": round(complete_s, 1),
            "status": status, "max_steps": max_steps}


async def run(args):
    api_key = os.getenv("EDISON_PLATFORM_API_KEY") or os.getenv("EDISON_API_KEY")
    client = EdisonClient(api_key=api_key)
    print(f"Submitting {len(QUERIES)} queries concurrently (max_steps={args.max_steps}) ...",
          file=sys.stderr)
    results = await asyncio.gather(*[
        bench_one(client, s, j, q, args.max_steps) for s, j, q in QUERIES
    ])

    out = pathlib.Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    jsonl = out.with_suffix(".jsonl")
    with jsonl.open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")

    lines = [
        "# Edison Skill Latency Benchmark",
        f"*Generated: {datetime.now():%Y-%m-%d %H:%M}  |  n={len(results)} (1 per skill) — high variance*",
        "",
        "| Skill | Submit (s) | Complete (s) | Status | max_steps |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['skill']} | {r['submit_s']} | {r['complete_s']} | "
                     f"{r['status']} | {r['max_steps']} |")
    lines += ["", "## Suggested contract seeds (round up for max)"]
    by_skill = {}
    for r in results:
        by_skill.setdefault(r["skill"], []).append(r["complete_s"])
    for skill, vals in by_skill.items():
        med = median(vals)
        lines.append(f"- **{skill}**: expected ~{int(med)}s, max ~{int(max(vals) * 1.5)}s")
    text = "\n".join(lines)
    out.write_text(text, encoding="utf-8")
    print(f"\n{text}")
    print(f"\nSaved: {out} and {jsonl}", file=sys.stderr)


def main():
    p = argparse.ArgumentParser(description="Edison latency benchmark")
    p.add_argument("--output", default="results/skill_latency.md")
    p.add_argument("--max-steps", type=int, default=60)
    args = p.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
