# Edison Skills: Agent Contract (Async Submit/Poll + Structured Output)

**Date:** 2026-06-03
**Status:** Approved for implementation planning
**Scope:** `edison-literature`, `edison-precedent`, shared `skills/_common/`
**Origin:** `/office-hours` design → `/plan-eng-review` (live-tested) → `/brainstorming`.
Companion design doc: `~/.gstack/projects/MungoHarvey-edison-api-skill/mharvey2-main-design-20260603-162819.md`

## Problem

The Edison literature and precedent skills are consumed by an AI agent, not a human at a
terminal. When an agent shells out to these scripts it has no reliable contract: it cannot
predict how long a call takes, cannot recover the result without scraping `task_id` from
stderr, and cannot distinguish "no answer found" from "truncated" because both exit `2`.

Live testing on 2026-06-03 measured the reality that reshapes this work:

- **A single precedent query took 13 min 10 s** (success, excellent cited answer). Precedent
  is NOT a fast binary check; it runs a deep multi-paper search. Latency is minutes.
- **Answer quality is excellent** — not a problem to solve.
- A synchronous blocking call (`run_tasks_until_done`) holds the agent's tool call open for
  the full backend time. At 13 minutes that is unusable — the agent cannot tell its user
  "still working" mid-flight.
- **Polling by id works**: `get_task(id)`/`aget_task(id)` return a completed task's full
  result by id alone (verified against a task from 13 min earlier). Terminal status is the
  string `"success"`. The response is a Pydantic model (`PQATaskResponse`) → JSON is
  `model_dump_json()` for free.
- **Multi-task is supported**: submit N via `acreate_task` → collect ids → fan-in via
  concurrent `aget_task(id)`. (`get_tasks` plural is a paginated LIST/history call, not a
  fetch-by-ids batch.) `cancel_task` exists.
- Cold-start: `uv run` ≈ 15 s per call on Windows; persistent `.venv` ≈ 6 s (the
  `import edison_client` floor is ~5.6 s, IO-bound). Negligible vs a 13-min backend.

## Goals

1. Make the **agent the first-class consumer**: a machine-readable contract over time,
   status, and output format.
2. **Async submit/poll by default**: `submit` returns a `task_id` + expected/max time in
   <1 s (post-import); a separate `poll <task_id>` fetches status/answer. No agent call
   blocks for the full backend time unless `--wait` is explicitly passed.
3. **Structured `--json` output** with a stable schema and distinguishable status/exit codes.
4. **Multi-task fan-out/fan-in** as a first-class flow (submit many, poll back).
5. **One contract, one place**: unified core in `skills/_common/edison_contract.py`; both the
   per-skill scripts and `async_batch.py` use it (mirrors the `edison_retry.py` pattern).
6. **Honest measured times** in `SKILL.md` (minutes, with n + variance), replacing "30–120 s".
7. Fold in the existing **"DRY: extract shared .env preamble"** TODO via the shared bootstrap.

## Non-Goals

- MCP server / long-running worker transport. Deferred (it is the right fix for the ~6 s
  import floor, but only earns its operational cost once cold-start pain is felt).
- Query cache + two-tier fast/deep (Approach C from the design doc).
- `truncation_prefix` final-budget fix — touches 3 out-of-scope scripts; stays a separate TODO.
- `data_analysis.py` answer-extraction / upload fix — separate TODO, different skill.
- Surfacing `total_cost`/`total_queries` — both returned `None`; do not expose until a
  job/endpoint is confirmed to populate them.
- Speeding up the Edison backend (not ours to control).

## Design

### Call model

```
AGENT (opt-in async)                            DEFAULT (bare --query, unchanged)
  --submit ──► {task_id, status:"submitted",      --query ──► blocks until done,
               expected_seconds, max_seconds}                  prints Markdown (today's behaviour)
     │  (<1s after the ~6s import)
     │  agent tells user "running, ~N min"
     ▼
  --poll <task_id> ──► {status:"running"}   exit 3  → re-poll later
  --poll <task_id> ──► {status:"done", answer, ...} exit 0

MULTI-TASK:  --submit q1..qN → [id1..idN]  ──►  --poll each id (concurrent)  ──► collect
             (async_batch.py already implements this flow; it adopts the shared core)
```

Default (no mode flag) = blocking, identical to today's behaviour — no existing caller
(docs, `evaluate_skills.py`, human ad-hoc runs) breaks. Async is explicit opt-in via
`--submit`/`--poll`; the agent passes them explicitly, so it loses nothing. (Eng-review
decision: backward-compat + reversibility over an async default that helps no one.)

### Status enum and exit codes (`skills/_common/edison_contract.py`)

| status | source signal | exit code |
|---|---|---|
| `submitted` | task created (submit call) | 0 |
| `running` | poll: not yet terminal | 3 (re-poll) |
| `done` | `status == "success"` and `has_successful_answer` True | 0 |
| `no_answer` | terminal, `has_successful_answer` False | 2 |
| `truncated` | `is_truncated()` true (reuse `edison_retry.is_truncated`) | 4 |
| `error` | auth/network/hard failure | 1 |

`timeout` is intentionally NOT a status — at minutes-long latencies, killing a working
query is wrong. "How long to wait" is the agent's poll-budget decision, never a server state.

The terminal status string from the API is `"success"` (verified). The in-flight string is
unverified — the Phase 1 spike captures it; until then, "anything not terminal" maps to
`running`.

### JSON schema (`--json`, single object to stdout)

```json
{
  "schema_version": "1.0",
  "skill": "precedent",
  "status": "done",
  "query": "...",
  "task_id": "uuid",
  "answer": "...",
  "formatted_answer": "...",
  "has_successful_answer": true,
  "elapsed_seconds": 790.4,
  "expected_seconds": 800,
  "max_seconds": 1500,
  "job_name": "job-futurehouse-paperqa3-precedent",
  "error": null
}
```

Built from `PQATaskResponse.model_dump()` plus injected meta (`schema_version`, `skill`,
`elapsed_seconds` computed at poll time from the response's `created_at`,
`expected_seconds`/`max_seconds`). The expected/max values are **seeded from the one live
data point** (precedent ≈ 790 s → expected 800 / max 1500) so the contract ships in Phase 3
before the benchmark exists; **Phase 5 refines them** with the measured distribution. No
structured `citations` field — citations live inline in `formatted_answer` text. No
`total_cost` (returned null).

### CLI surface (per-skill scripts: `literature_search.py`, `precedent_search.py`)

```
(default, no flag)  Blocking: wait until done, print Markdown (TODAY'S behaviour, unchanged)
--submit            Submit and return {task_id, status:submitted, expected/max} as JSON; exit 0
--poll TASK_ID      Fetch a task by id; emit JSON; exit by status (0/2/3/4)
--json              Structured JSON output (auto-on for --submit/--poll; opt-in for blocking)
--continued-from    (unchanged) follow-up chaining on a COMPLETED task
--max-steps/--max-retries/--no-retry  (unchanged, retained)
```

Blocking stays the default so no existing caller breaks; `--submit`/`--poll` are the
explicit async path the agent uses. Shared submit/poll/serialise logic lives in `_common`;
the scripts are thin arg-parsing + dispatch shells. Agents should branch on the JSON
`status` field as the primary signal, with the exit code as a secondary convenience (a
shell `$?` of 2/3/4 is semantic, not a failure).

### Shared core and bootstrap (`skills/_common/`)

- `edison_contract.py`: `classify(response) -> Status`, `to_json(response, meta) -> dict`,
  `EXIT_CODES`, `submit(client, build_task) -> task_id`, `poll(client, task_id) -> response`.
  Composes with `edison_retry.is_truncated` / `submit_with_retry_async`.
- `env_loader.py`: the `.env` walk-up (EDISON_ENV_FILE → .env.edison → .env → .git stop),
  extracted from all scripts. Imported via the existing `sys.path.insert(... / "_common")`
  pattern (same as `edison_retry`); no `[tool.uv.sources]` path dep needed. Resolves the
  long-standing DRY TODO and removes the 8-files-to-edit hazard.

### Bug fixes folded in

- Precedent output doubles `Yes. ## Answer ... Yes.` — `render_result` does not dedupe the
  agent's verdict prefix. Fix during the rewrite.
- `--verbose` exists on literature but not precedent — add to precedent for parity (or drop
  consistently; lean: add).

## Implementation phases

Dependency lanes (for parallel execution in `writing-plans`):

```
Lane A:  P1 ──► P3 ──► P4
              ╲
Lane A':  P2 ──╱  (P2 also feeds P3)
Lane B:  P5            (independent)
Converge: P6
```

1. **Spike FIRST, then contract core.**
   **Spike (gating, do before writing `classify`):** submit one real query and `aget_task`
   it WHILE running to capture the in-flight status string AND confirm polling a running
   task does not raise (recall `get_tasks([id])` raised — `aget_task(id)` on a *running*
   task is unverified). If it raises, the `running`/exit-3 path is cut and poll only works
   after completion — adjust the contract before building it.
   Then `skills/_common/edison_contract.py`: status enum, `classify`, `to_json` (via
   `model_dump`), `EXIT_CODES`, `submit`/`poll`. Unit tests against `FakeEdisonClient` for
   all six statuses + exit map + JSON shape (no API).
2. **Shared bootstrap** — `skills/_common/env_loader.py`: extract the `.env` walk-up; both
   scripts import it. Mark the DRY TODO resolved. (Also lift the `import edison_client`
   fallback + stdout UTF-8 reconfigure if clean to share.)
3. **Wire literature + precedent** — add `--submit`/`--poll`/`--wait`/`--json`; default to
   async submit; thin the scripts to dispatch shells over the core. Fix the precedent
   `Yes.`-doubling; add precedent `--verbose`.
4. **`async_batch.py` reuse** — refactor to use the `_common` core for submit/poll/JSON so the
   batch path shares the identical contract; add `--json` output. Preserve the
   `Semaphore(8)` concurrency guard.
5. **Benchmark (rescoped)** — extend `evaluate_skills.py`: run 3–5 representative queries
   (mix literature + precedent), n=1–2, measure submit-time and completion-time SEPARATELY,
   run with `--no-retry` for clean backend numbers, output ranges with an explicit
   "n small, high variance" caveat. Run via the persistent `.venv` to avoid the `uv` tax.
   Feed `expected_seconds`/`max_seconds` back into the contract + SKILL.md.
6. **Docs** — both `SKILL.md`: add an "Agent Contract" block (call model, status table, exit
   codes, measured minutes) and async usage. `CLAUDE.md`: exit-code table (0/1/2/3/4),
   async submit/poll usage, persistent-venv fast-path note, `_common` bootstrap pattern.

## Testing strategy

Tests at `tests/` (single `uv run pytest` entrypoint), reusing `tests/conftest.py`'s
`FakeEdisonClient` scripted-response queue. Full matrix in the eng-review test-plan artifact
under `~/.gstack/projects/<slug>/`.

- **Unit (no platform):**
  - `classify`: parameterised over all six statuses, including `status=="success"` →
    `done`, `has_successful_answer False` → `no_answer`, truncation signals → `truncated`.
  - `to_json`: required keys present, JSON-serialisable, meta injected, no `citations`/
    `total_cost` keys faked.
  - `EXIT_CODES`: each status → expected code.
  - `submit`/`poll`: returns task_id on submit; poll of running → `running` (exit 3);
    poll of completed fake → `done` with answer.
  - `env_loader`: walk-up precedence (EDISON_ENV_FILE > .env.edison > .env), `.git` stop.
- **Regression (no platform):**
  - `--continued-from` still plumbs `continued_job_id` through `runtime_config`.
  - `--wait` Markdown output matches a golden file (incl. precedent `Yes.`-dedup).
  - `--json` shape matches a golden JSON fixture.
- **Integration (platform):** the Phase 1 spike (in-flight status) + Phase 5 benchmark.

## Risks

- **Cost.** The benchmark spends real minutes-long credits. Mitigated: tiny fixed query set,
  `--no-retry`, n=1–2.
- ~~In-flight status string unverified~~ — closed by Loop 001 (see RESOLVED note below).
- **In-flight poll — RESOLVED (Loop 001, 2026-06-04):** `get_task(running_id)` does NOT
  raise. In-flight statuses observed: `queued` then `in progress` (terminal: `success`).
  `create_task(TaskRequest)` returns a `str` task_id; `get_task(id)` returns the response.
  So `submit()` = `create_task(TaskRequest)->str`, `poll()` = `get_task(id)`. The
  `running`/exit-3 path is confirmed; classify's non-terminal-to-running rule covers both
  in-flight strings without enumeration.
- **Default mode flip.** Defaulting to async `--submit` changes behaviour for any existing
  human caller. Mitigated: `--wait` restores it; documented in CLAUDE.md; no external callers
  yet.
