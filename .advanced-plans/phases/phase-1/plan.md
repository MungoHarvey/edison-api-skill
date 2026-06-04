# Phase 1: Edison Agent Contract (Async Submit/Poll + Structured Output)

## Objective
Wrap the Edison literature & precedent skills in a machine-readable agent contract (async `--submit`/`--poll`, structured `--json`, distinct exit codes) so an AI agent can fire a minutes-long query, get a `task_id` immediately, and poll it back.

## Scope

### Included:
- `skills/_common/edison_contract.py` — status enum, `classify`, curated JSON builders, sync `submit`/`poll`, `EXIT_CODES`, `emit_and_exit`, seeded `EXPECTED_SECONDS`/`MAX_SECONDS`.
- `skills/_common/env_loader.py` — extracted `.env` walk-up (resolves the DRY TODO).
- `--submit`/`--poll`/`--json` on `literature_search.py` and `precedent_search.py`; blocking stays the default.
- `async_batch.py` emits the same contract JSON.
- Latency benchmark in `evaluate_skills.py`; measured numbers fed back into the contract.
- Agent-Contract docs in both SKILL.md + CLAUDE.md.
- Bug fixes: precedent `Yes.`-doubling dedup; precedent `--verbose` parity.

### Explicitly NOT included:
- MCP / long-running worker transport (deferred — the ~6s import floor is its trigger).
- Query cache + two-tier fast/deep.
- `truncation_prefix` final-budget fix (out-of-scope scripts) and `data_analysis.py` fix.
- Surfacing `total_cost` (returns null; separate TODO).

## Key Deliverables
| Deliverable | Format | Location |
|-------------|--------|----------|
| Contract core module | Python | `skills/_common/edison_contract.py` |
| Shared env loader | Python | `skills/_common/env_loader.py` |
| Contract unit tests | pytest | `tests/test_edison_contract.py`, `tests/test_env_loader.py` |
| CLI tests | pytest | `tests/test_literature_cli.py`, `tests/test_precedent_cli.py` |
| Wired scripts | Python | `literature_search.py`, `precedent_search.py`, `async_batch.py` |
| Latency report | Markdown + JSONL | `results/skill_latency.md` / `.jsonl` |
| Agent Contract docs | Markdown | both `SKILL.md`, `CLAUDE.md` |

## Success Criteria
- ✓ `uv run pytest` is fully green (new contract/CLI/env tests + the entire existing suite).
- ✓ `classify` returns the correct Status for all six states; exit-code map complete (0/1/2/3/4).
- ✓ Bare `--query` still blocks and prints Markdown (no existing caller breaks).
- ✓ `--submit` returns `{task_id, status:"submitted", expected/max}` in <1s post-import; `--poll <id>` returns `running` (exit 3) then `done` (exit 0).
- ✓ JSON output is the curated 13-field schema (no `user`/`project_id` leakage).
- ✓ Benchmark emits a JSONL distribution; `EXPECTED_SECONDS`/`MAX_SECONDS` reflect measured medians/maxes.
- ✓ Both SKILL.md carry an "Agent Contract" block; CLAUDE.md exit-code table updated.

## Dependencies

### Must Complete Before:
- Loop 001 (spike): before Loop 002's `submit`/`poll` work — confirms `aget_task` on a running task and the sync `create_task`/`get_task` names.

### Blocked By:
- Edison API access + credits (Loop 001 spike ~1 credit; Loop 007 benchmark = several minutes-long credits).

### Optional:
- Persistent `.venv` (already exists, `edison-client` installed): not blocking, but makes the benchmark ~15s→~6s per call.

## Skills Required (Broad Categories)
- `python-development` / `TDD`: pytest-first contract + CLI work.
- `edison-client` / API integration: submit/poll semantics, response shape.
- `technical-writing`: SKILL.md / CLAUDE.md agent-contract docs.

## Risk Assessment
| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|-----------|
| `aget_task` raises on a still-running task | Med | High | Loop 001 spike verifies FIRST; if it raises, drop the `running`/exit-3 path and document "poll after completion only" |
| Benchmark burns credits (minutes/query) | High | Med | ≤3 queries/skill, n=1–2, `--no-retry`, explicit "high variance" caveat |
| Default-mode regression | Low | High | Blocking stays the default; `--submit` is explicit; golden-file regression test |
| Weak truncation detector misses a new signal | Low | Med | Reuse `edison_retry.is_truncated`; already logs matched signal |

## Assumptions
- `aget_task(task_id)` works on completed tasks: **verified** 2026-06-03 (pulled a 13-min-old task by id).
- Sync `create_task`/`get_task` exist and mirror the async ones: **validate in Loop 001**.
- Terminal status string is `"success"`: **verified**. In-flight string: **validate in Loop 001** (classify's "non-terminal → running" rule covers any value).

## Notes / Design Decisions
- **Blocking stays default** (eng-review): async helps only the agent, which passes flags explicitly anyway, so an async default would break docs/`evaluate_skills`/human runs for zero gain.
- **Curated JSON, not `model_dump()`**: the contract is an explicit 13-field schema; `model_dump()` leaks `user`/`project_id`/`permitted_accessors`.
- **Seed constants live in Loop 002** (moved from the writing-plans Task 5): this is what makes the two wiring loops parallel — without it they'd both edit `edison_contract.py`.
- Source: `docs/superpowers/specs/2026-06-03-edison-agent-contract-design.md` and `docs/superpowers/plans/2026-06-03-edison-agent-contract.md`.

## Ralph Loops (8)
| Loop | Name | Type | Plan tasks | Depends on | Wave | Key Outputs |
|------|------|------|-----------|-----------|------|-------------|
| 001 | API spike | Design/Investigation | Task 0 | — | 1 | In-flight status string; sync API confirmation; go/no-go on `running` path |
| 002 | Contract core | Implementation | Tasks 1,2,3 + seed consts | 001 (for submit/poll) | 2 | `edison_contract.py`, `conftest.py` fakes, `test_edison_contract.py` |
| 003 | env_loader | Implementation | Task 4 | — | 1 | `env_loader.py`, `test_env_loader.py` |
| 004 | Wire literature | Implementation | Task 5 | 002, 003 | 3 | `literature_search.py`, `test_literature_cli.py` |
| 005 | Wire precedent | Implementation | Task 6 | 002, 003 | 3 | `precedent_search.py`, `test_precedent_cli.py` |
| 006 | async_batch contract | Implementation | Task 7 | 002, 003 | 3 | `async_batch.py`, extended `test_async_batch_helpers.py` |
| 007 | Latency benchmark | Implementation/Measurement | Task 8 | 004, 005 | 4 | `results/skill_latency.*`, updated seed constants |
| 008 | Agent-contract docs | Documentation | Task 9 | 007 | 5 | both `SKILL.md`, `CLAUDE.md`, `TODOS.md` |

## Parallel Execution Plan

### Dependency table (module-level)
| Loop | Files touched | Depends on |
|------|---------------|-----------|
| 001 spike | none (throwaway probe) | — |
| 002 contract core | `skills/_common/edison_contract.py`, `tests/conftest.py`, `tests/test_edison_contract.py` | 001 |
| 003 env_loader | `skills/_common/env_loader.py`, `tests/test_env_loader.py` | — |
| 004 literature | `skills/edison-literature/scripts/literature_search.py`, `tests/test_literature_cli.py` | 002, 003 |
| 005 precedent | `skills/edison-precedent/scripts/precedent_search.py`, `tests/test_precedent_cli.py` | 002, 003 |
| 006 async_batch | `skills/edison-async/scripts/async_batch.py`, `tests/test_async_batch_helpers.py` | 002, 003 |
| 007 benchmark | `skills/edison-evaluation/scripts/evaluate_skills.py`, `edison_contract.py` (write-back), `results/` | 004, 005 |
| 008 docs | both `SKILL.md`, `CLAUDE.md`, `TODOS.md` | 007 |

### Waves (what runs in parallel)
```
WAVE 1  ┌─ 001 API spike (API, ~2 min) ─┐   2 lanes, fully parallel
        └─ 003 env_loader (no API)      ─┘   (no shared files)

WAVE 2  ── 002 Contract core ──              1 lane (single shared file; starts after spike)

WAVE 3  ┌─ 004 Wire literature ─┐
        ├─ 005 Wire precedent  ─┤            3 lanes, fully parallel
        └─ 006 async_batch     ─┘            (3 different scripts + 3 different test files)

WAVE 4  ── 007 Latency benchmark ──          1 lane (API credits; writes back contract)

WAVE 5  ── 008 Docs ──                        1 lane
```

### Where parallelism actually helps
- **Wave 1:** the spike (Edison API round-trip) overlaps with building `env_loader` (pure Python). The API wait is otherwise dead time.
- **Wave 3 is the real win:** 3 independent script-wiring loops, each with its own script and test file, zero shared files. Up to 3 worktrees in parallel. This is the widest point of the phase.

### Where parallelism does NOT help (sequential, by design)
- **Wave 2 (contract core)** is a single file (`edison_contract.py`) built across three sub-steps that append to it — one agent, one lane. Splitting it across agents would just create merge conflicts on the same file.
- **Wave 4 (benchmark)** must follow the wiring (it measures the wired scripts) and writes back into `edison_contract.py` — serialize it after Wave 3.
- **Wave 5 (docs)** needs the measured numbers from Wave 4.

### Conflict flags
- `skills/_common/edison_contract.py`: written by Loop 002 (Wave 2), edited again by Loop 007 (Wave 4). Different waves → no concurrent write. ✓
- `tests/conftest.py`: edited only by Loop 002. ✓ (Waves 3 loops add NEW test files, never touch conftest.)
- No two same-wave loops share a file. Wave 1 (001∥003) and Wave 3 (004∥005∥006) are conflict-free.

### Critical path
`001 → 002 → (004｜005｜006) → 007 → 008` = 5 waves. With single-threaded execution it's 8 loops; with worktree parallelism the wall-clock is **5 sequential waves**, Wave 3 collapsing three loops into one.
