# Phase 1 — Ralph Loops (Edison Agent Contract)

Source phase plan: `.advanced-plans/phases/phase-1/plan.md`
Source impl plan: `docs/superpowers/plans/2026-06-03-edison-agent-contract.md`

Execution order (waves): **W1** [001 ∥ 003] → **W2** [002] → **W3** [004 ∥ 005 ∥ 006] → **W4** [007] → **W5** [008]

---

```yaml
---
name: "ralph-loop-001"
task_name: "API spike — verify in-flight poll + sync task API"
wave: 1
max_iterations: 2
on_max_iterations: checkpoint
status: completed

handoff_summary:
  done: "Verified: get_task(running_id) does NOT raise; in-flight statuses are 'queued' then 'in progress' (terminal 'success'); create_task(TaskRequest) returns a str task_id; get_task(id) returns the response. Recorded in spec Risks section."
  failed: ""
  needed: "Loop 002 contract core: submit() = client.create_task(TaskRequest) -> str; poll() = client.get_task(id); classify maps queued/in progress -> running (non-terminal rule), success -> done/no_answer, failed/error -> error. running/exit-3 path is GO."

todos:
  - id: "loop-001-1"
    content: "Write a throwaway probe (.venv python) that submits a PRECEDENT query and calls aget_task on its task_id WHILE it is still running"
    skill: "NA"
    agent: "NA"
    outcome: "Probe prints the in-flight status string at least twice before completion (or the exception aget_task raises on a running task)"
    status: completed
    priority: high
  - id: "loop-001-2"
    content: "Confirm sync EdisonClient.create_task and get_task exist and their return shapes (task_id str; response object)"
    skill: "NA"
    agent: "NA"
    outcome: "hasattr check prints create_task=True get_task=True; one get_task(completed_id) returns a response with .status"
    status: completed
    priority: high
  - id: "loop-001-3"
    content: "Record findings in the spec and this loop's handoff: exact in-flight status string + whether aget_task raises on a running task (go/no-go for the running/exit-3 path)"
    skill: "NA"
    agent: "NA"
    outcome: "Spec 'Spike Results' section updated; handoff.done states the in-flight string and the running-path decision"
    status: completed
    priority: high

prompt: |
  ## Context from prior loop
  Done: [inject prior.handoff_summary.done]
  Failed: [inject prior.handoff_summary.failed]
  Needed: [inject prior.handoff_summary.needed]

  ## Objective
  Verify the two unverified facts the async contract depends on: the in-flight poll status string and the sync create_task/get_task API. Spends ~1 credit.

  ## Git checkpoint (run first)
  git add -A && git commit -m "checkpoint: before ralph-loop-001"

  ## Success criteria
  - [ ] In-flight status string observed and recorded (or "aget_task raises on running task" recorded)
  - [ ] Sync create_task/get_task existence + return shapes confirmed
  - [ ] Spec 'Spike Results' updated; running-path go/no-go decided

  ## Required skills
  - `NA`: live-API investigation + judgment; run in the main session (credits, no agent)

  ## Inputs
  - `.env` with EDISON_PLATFORM_API_KEY (repo root)
  - Persistent `.venv` with edison-client installed (use `.venv/Scripts/python.exe`)
  - Known completed task id: b57fb3c2-006d-470a-9071-d9af1bbf0015

  ## Expected outputs
  - Findings recorded in `docs/superpowers/specs/2026-06-03-edison-agent-contract-design.md` (Spike Results)
  - handoff.needed = the running-path decision Loop 002's submit/poll work must honor

  ## Constraints
  - Throwaway probe goes in system temp, not the repo. Spend at most ~1 credit.

  ## On completion
  1. git add -A && git commit -m "complete: ralph-loop-001 — spike findings recorded"
  2. Update handoff_summary
  3. Mark all todos completed

  Begin. Mark todos in_progress before starting each task. One in_progress at a time.
---
```

---

```yaml
---
name: "ralph-loop-003"
task_name: "Shared env_loader (resolves .env DRY TODO)"
wave: 1
max_iterations: 3
on_max_iterations: escalate
status: completed

handoff_summary:
  done: "env_loader.py created (find_env_file + load_env). 3 find_env_file tests pass; full suite 92 green, 90% cov."
  failed: ""
  needed: "Wiring loops call env_loader.load_env(__file__) to replace the inline .env walk-up. Import: sys.path.insert(0, parents[2]/'_common'); from env_loader import load_env."

todos:
  - id: "loop-003-1"
    content: "Write failing tests/test_env_loader.py covering .env.edison>.env precedence and .git-root stop"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "pytest tests/test_env_loader.py fails with ModuleNotFoundError: env_loader"
    status: pending
    priority: high
  - id: "loop-003-2"
    content: "Implement skills/_common/env_loader.py with find_env_file() and load_env()"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "pytest tests/test_env_loader.py passes (3 tests)"
    status: pending
    priority: high

prompt: |
  ## Context from prior loop
  Done: [inject prior.handoff_summary.done]
  Failed: [inject prior.handoff_summary.failed]
  Needed: [inject prior.handoff_summary.needed]

  ## Objective
  Extract the duplicated .env walk-up into skills/_common/env_loader.py, test-first. Independent of all other loops (own files only).

  ## Git checkpoint (run first)
  git add -A && git commit -m "checkpoint: before ralph-loop-003"

  ## Success criteria
  - [ ] tests/test_env_loader.py written and passing
  - [ ] env_loader.find_env_file + load_env implemented per impl plan Task 4

  ## Required skills
  - `test-driven-development`: failing test → minimal impl → green

  ## Inputs
  - Impl plan Task 4 (full code provided): `docs/superpowers/plans/2026-06-03-edison-agent-contract.md`
  - Existing reference: `tests/test_env_walkup.py`

  ## Expected outputs
  - `skills/_common/env_loader.py`, `tests/test_env_loader.py`

  ## Constraints
  - Pure Python, no API. Follow the sibling sys.path import convention.

  ## On completion
  1. git add -A && git commit -m "complete: ralph-loop-003 — shared env_loader"
  2. Update handoff_summary (note: env_loader.load_env(__file__) is the call wiring loops will use)
  3. Mark all todos completed

  Begin. Mark todos in_progress before starting each task. One in_progress at a time.
---
```

---

```yaml
---
name: "ralph-loop-002"
task_name: "Contract core — status, classify, JSON, submit/poll"
wave: 2
max_iterations: 3
on_max_iterations: escalate
status: completed

handoff_summary:
  done: "edison_contract.py built (Status enum, classify verified vs spike, to_json/submitted_json/error_json curated 13-field schema, submit/poll/emit_and_exit, EXPECTED/MAX seed constants). conftest fakes extended (job_name, create_task, get_task). 89 tests pass; edison_contract 100% cov, total 98.67%."
  failed: ""
  needed: "Wiring loops import from edison_contract: submit/poll/to_json/submitted_json/emit_and_exit + EXPECTED_SECONDS/MAX_SECONDS. Still need env_loader (003) for the .env swap. Run tests scoped: 'pytest tests/'."

todos:
  - id: "loop-002-1"
    content: "TDD: Status enum + EXIT_CODES + classify() (all six statuses, ordering: error>truncated>running>no_answer>done)"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "tests/test_edison_contract.py classify + exit-code tests pass"
    status: pending
    priority: high
  - id: "loop-002-2"
    content: "TDD: to_json/submitted_json/error_json (curated 13-field schema, no model_dump noise); add job_name to FakeResponse"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "json-shape tests pass; CONTRACT_KEYS exact-match; no user/project_id leakage"
    status: pending
    priority: high
  - id: "loop-002-3"
    content: "TDD: submit/poll/emit_and_exit; add create_task/get_task to FakeEdisonClient. Honor Loop 001 running-path decision"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "submit/poll/emit tests pass; emit_and_exit exits with the status's code"
    status: pending
    priority: high
  - id: "loop-002-4"
    content: "Add EXPECTED_SECONDS/MAX_SECONDS seed constants (literature 180, precedent 800; max 1500) to edison_contract.py"
    skill: "NA"
    agent: "analysis-worker"
    outcome: "constants importable from edison_contract; unblocks parallel wiring loops"
    status: pending
    priority: high
  - id: "loop-002-5"
    content: "Run full contract test module green and commit"
    skill: "verification-before-completion"
    agent: "analysis-worker"
    outcome: "uv run pytest tests/test_edison_contract.py is green"
    status: pending
    priority: high

prompt: |
  ## Context from prior loop
  Done: [inject prior.handoff_summary.done]   # 001 spike running-path decision + 003 env_loader call signature
  Failed: [inject prior.handoff_summary.failed]
  Needed: [inject prior.handoff_summary.needed]

  ## Objective
  Build the single shared contract module skills/_common/edison_contract.py, test-first. ONE file, ONE agent — do not split across workers (merge-conflict risk).

  ## Git checkpoint (run first)
  git add -A && git commit -m "checkpoint: before ralph-loop-002"

  ## Success criteria
  - [ ] Status enum + EXIT_CODES + classify (impl plan Task 1)
  - [ ] to_json/submitted_json/error_json (impl plan Task 2) + FakeResponse.job_name
  - [ ] submit/poll/emit_and_exit (impl plan Task 3) + FakeEdisonClient.create_task/get_task
  - [ ] EXPECTED_SECONDS/MAX_SECONDS seed constants present
  - [ ] tests/test_edison_contract.py fully green

  ## Required skills
  - `test-driven-development`: failing test → minimal impl → green, per task

  ## Inputs
  - Impl plan Tasks 1, 2, 3 (full code provided)
  - Loop 001 handoff: the in-flight status string + whether the running/exit-3 path stands
  - `tests/conftest.py` (FakeResponse, FakeEdisonClient)

  ## Expected outputs
  - `skills/_common/edison_contract.py`, modified `tests/conftest.py`, `tests/test_edison_contract.py`

  ## Constraints
  - If Loop 001 found aget_task raises on a running task: drop the running-path test and note "poll after completion only".
  - Curated JSON only — never `model_dump()` into the contract.

  ## On completion
  1. git add -A && git commit -m "complete: ralph-loop-002 — contract core"
  2. Update handoff_summary (note: the contract import line + EXPECTED/MAX keys for wiring loops)
  3. Mark all todos completed

  Begin. Mark todos in_progress before starting each task. One in_progress at a time.
---
```

---

```yaml
---
name: "ralph-loop-004"
task_name: "Wire literature_search.py (async + json, blocking default)"
wave: 3
max_iterations: 3
on_max_iterations: escalate
status: completed

handoff_summary:
  done: "literature_search.py wired: --submit/--poll/--json; blocking default preserved; .env block swapped for env_loader.load_env; edison_contract imports; run_submit/run_poll helpers. 95 tests pass (3 new)."
  failed: ""
  needed: "Loop 005 (precedent) mirrors this with SKILL='precedent' + dedupe_verdict + --verbose. Loop 006 (async_batch) adds results_to_json + --json."

todos:
  - id: "loop-004-1"
    content: "TDD: write failing tests/test_literature_cli.py for run_submit/run_poll"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "test fails: module has no attribute run_submit"
    status: pending
    priority: high
  - id: "loop-004-2"
    content: "Swap inline .env block for env_loader.load_env; import contract helpers; add SKILL + run_submit/run_poll"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "tests/test_literature_cli.py passes"
    status: pending
    priority: high
  - id: "loop-004-3"
    content: "Add --submit/--poll/--json args and dispatch in main() (blocking remains default; --json emits to_json)"
    skill: "NA"
    agent: "analysis-worker"
    outcome: "--submit/--poll/--json wired; blocking path unchanged"
    status: pending
    priority: high
  - id: "loop-004-4"
    content: "Run full suite (regression: bare --query still blocks/prints Markdown) and commit"
    skill: "verification-before-completion"
    agent: "analysis-worker"
    outcome: "uv run pytest is green; no existing test broke"
    status: pending
    priority: high

prompt: |
  ## Context from prior loop
  Done: [inject prior.handoff_summary.done]   # 002 contract import line + EXPECTED/MAX keys; 003 env_loader call
  Failed: [inject prior.handoff_summary.failed]
  Needed: [inject prior.handoff_summary.needed]

  ## Objective
  Add the agent contract to literature_search.py. Touches ONLY this script + its test file — runs in parallel with loops 005 and 006.

  ## Git checkpoint (run first)
  git add -A && git commit -m "checkpoint: before ralph-loop-004"

  ## Success criteria
  - [ ] tests/test_literature_cli.py written and passing
  - [ ] run_submit/run_poll added; --submit/--poll/--json wired; blocking default preserved
  - [ ] full suite green (regression intact)

  ## Required skills
  - `test-driven-development`: per impl plan Task 5

  ## Inputs
  - Impl plan Task 5 (full code)
  - `skills/_common/edison_contract.py` (from Loop 002), `env_loader.py` (from Loop 003)

  ## Expected outputs
  - Modified `skills/edison-literature/scripts/literature_search.py`, `tests/test_literature_cli.py`

  ## Constraints
  - Do NOT touch edison_contract.py or conftest.py (owned by Loop 002) — avoids cross-lane conflict.
  - SKILL = "literature".

  ## On completion
  1. git add -A && git commit -m "complete: ralph-loop-004 — literature agent contract"
  2. Update handoff_summary
  3. Mark all todos completed

  Begin. Mark todos in_progress before starting each task. One in_progress at a time.
---
```

---

```yaml
---
name: "ralph-loop-005"
task_name: "Wire precedent_search.py (async + json + Yes-dedup + --verbose)"
wave: 3
max_iterations: 3
on_max_iterations: escalate
status: completed

handoff_summary:
  done: "precedent_search.py wired (--submit/--poll/--json/--verbose; env_loader; contract helpers; group made non-required so --poll works alone). dedupe_verdict added + applied in render_result. 99 tests pass (4 new)."
  failed: ""
  needed: "Loop 006 (async_batch): add results_to_json + --json, swap .env for env_loader."

todos:
  - id: "loop-005-1"
    content: "TDD: write failing tests/test_precedent_cli.py for run_submit and dedupe_verdict"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "test fails: no attribute run_submit / dedupe_verdict"
    status: pending
    priority: high
  - id: "loop-005-2"
    content: "env_loader swap + contract import + SKILL='precedent' + run_submit/run_poll + add --verbose parity"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "cli tests pass; --verbose accepted"
    status: pending
    priority: high
  - id: "loop-005-3"
    content: "Add dedupe_verdict() and call it in render_result; wire --submit/--poll/--json"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "dedupe test passes; doubled 'Yes.' collapsed"
    status: pending
    priority: high
  - id: "loop-005-4"
    content: "Run full suite and commit"
    skill: "verification-before-completion"
    agent: "analysis-worker"
    outcome: "uv run pytest green"
    status: pending
    priority: high

prompt: |
  ## Context from prior loop
  Done: [inject prior.handoff_summary.done]
  Failed: [inject prior.handoff_summary.failed]
  Needed: [inject prior.handoff_summary.needed]

  ## Objective
  Add the agent contract to precedent_search.py, fix the doubled 'Yes.' render, add --verbose parity. Touches ONLY this script + its test file — parallel with 004 and 006.

  ## Git checkpoint (run first)
  git add -A && git commit -m "checkpoint: before ralph-loop-005"

  ## Success criteria
  - [ ] tests/test_precedent_cli.py written and passing
  - [ ] run_submit/run_poll + --submit/--poll/--json wired; blocking default preserved
  - [ ] dedupe_verdict collapses the doubled verdict; --verbose added
  - [ ] full suite green

  ## Required skills
  - `test-driven-development`: per impl plan Task 6

  ## Inputs
  - Impl plan Task 6 (full code incl. dedupe_verdict regex)
  - `edison_contract.py` (Loop 002), `env_loader.py` (Loop 003)

  ## Expected outputs
  - Modified `skills/edison-precedent/scripts/precedent_search.py`, `tests/test_precedent_cli.py`

  ## Constraints
  - Do NOT touch edison_contract.py or conftest.py (owned by Loop 002).
  - SKILL = "precedent".

  ## On completion
  1. git add -A && git commit -m "complete: ralph-loop-005 — precedent agent contract + fixes"
  2. Update handoff_summary
  3. Mark all todos completed

  Begin. Mark todos in_progress before starting each task. One in_progress at a time.
---
```

---

```yaml
---
name: "ralph-loop-006"
task_name: "async_batch.py adopts contract JSON"
wave: 3
max_iterations: 3
on_max_iterations: escalate
status: completed

handoff_summary:
  done: "async_batch.py: results_to_json (maps result dicts through to_json, uses per-row task_id; error_json for missing response) + --json flag; .env swapped for env_loader. 101 tests pass (2 new)."
  failed: ""
  needed: "Loop 007 (benchmark) — CREDITS: add --latency mode to evaluate_skills.py, run live, write measured EXPECTED/MAX back into edison_contract.py. Then Loop 008 docs."

todos:
  - id: "loop-006-1"
    content: "TDD: extend tests/test_async_batch_helpers.py with results_to_json contract test"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "new test fails: no attribute results_to_json"
    status: pending
    priority: high
  - id: "loop-006-2"
    content: "Implement results_to_json (maps result dicts through to_json) + add --json flag; swap .env for env_loader"
    skill: "test-driven-development"
    agent: "analysis-worker"
    outcome: "results_to_json test passes; --json prints contract objects"
    status: pending
    priority: medium
  - id: "loop-006-3"
    content: "Run full suite and commit"
    skill: "verification-before-completion"
    agent: "analysis-worker"
    outcome: "uv run pytest green"
    status: pending
    priority: medium

prompt: |
  ## Context from prior loop
  Done: [inject prior.handoff_summary.done]
  Failed: [inject prior.handoff_summary.failed]
  Needed: [inject prior.handoff_summary.needed]

  ## Objective
  Make the batch path emit the same contract JSON via the shared core. Touches ONLY async_batch.py + its test file — parallel with 004 and 005.

  ## Git checkpoint (run first)
  git add -A && git commit -m "checkpoint: before ralph-loop-006"

  ## Success criteria
  - [ ] results_to_json implemented + tested
  - [ ] --json flag prints contract objects; .env block replaced with env_loader
  - [ ] full suite green

  ## Required skills
  - `test-driven-development`: per impl plan Task 7

  ## Inputs
  - Impl plan Task 7
  - `edison_contract.py` (Loop 002), `env_loader.py` (Loop 003)

  ## Expected outputs
  - Modified `skills/edison-async/scripts/async_batch.py`, `tests/test_async_batch_helpers.py`

  ## Constraints
  - Do NOT touch edison_contract.py or conftest.py (owned by Loop 002).

  ## On completion
  1. git add -A && git commit -m "complete: ralph-loop-006 — async_batch contract JSON"
  2. Update handoff_summary
  3. Mark all todos completed

  Begin. Mark todos in_progress before starting each task. One in_progress at a time.
---
```

---

```yaml
---
name: "ralph-loop-007"
task_name: "Latency benchmark + seed real numbers"
wave: 4
max_iterations: 2
on_max_iterations: checkpoint
status: completed

handoff_summary:
  done: "benchmark_latency.py created + run live (concurrent submit+poll). Measured @max_steps=60: literature 432s, precedent 579s; submit ~1.5s both. (precedent 790s@100 from prior full run.) Constants updated: literature 500/1000, precedent 800/1200. results/skill_latency.{md,jsonl} written. 101 tests pass."
  failed: ""
  needed: "Loop 008 docs: write measured times into both SKILL.md Agent Contract blocks (submit ~1.5s; literature ~7min, precedent ~10-13min, scales with max_steps) + CLAUDE.md exit-code table 0/1/2/3/4 + async --submit/--poll usage + venv fast-path."

todos:
  - id: "loop-007-1"
    content: "Add --latency mode to evaluate_skills.py: fixed small query set, time.monotonic() around submit and completion, write JSONL + Markdown table"
    skill: "NA"
    agent: "NA"
    outcome: "--latency runs and writes results/skill_latency.{md,jsonl} with min/median/max"
    status: pending
    priority: high
  - id: "loop-007-2"
    content: "Run --latency live via .venv (spends real credits; <=3 queries/skill, --no-retry)"
    skill: "NA"
    agent: "NA"
    outcome: "results/skill_latency.* populated with measured submit + completion times"
    status: pending
    priority: high
  - id: "loop-007-3"
    content: "Update EXPECTED_SECONDS/MAX_SECONDS in edison_contract.py from measured medians/maxes; commit"
    skill: "NA"
    agent: "NA"
    outcome: "contract constants reflect measurements; committed"
    status: pending
    priority: medium

prompt: |
  ## Context from prior loop
  Done: [inject prior.handoff_summary.done]   # wiring loops complete; scripts emit contract
  Failed: [inject prior.handoff_summary.failed]
  Needed: [inject prior.handoff_summary.needed]

  ## Objective
  Measure real latency for literature + precedent and replace the seed constants with measured numbers. Run in the main session (credits + live API).

  ## Git checkpoint (run first)
  git add -A && git commit -m "checkpoint: before ralph-loop-007"

  ## Success criteria
  - [ ] --latency mode added to evaluate_skills.py
  - [ ] results/skill_latency.{md,jsonl} produced with an explicit "n<=3, high variance" caveat
  - [ ] EXPECTED_SECONDS/MAX_SECONDS updated from data

  ## Required skills
  - `NA`: live API + credit-spend judgment; main session, use persistent .venv

  ## Inputs
  - Impl plan Task 8
  - Wired scripts (Loops 004/005), `edison_contract.py`

  ## Expected outputs
  - Modified `skills/edison-evaluation/scripts/evaluate_skills.py`, `results/skill_latency.*`, updated `edison_contract.py`

  ## Constraints
  - <=3 queries/skill, --no-retry, measure submit-time and completion-time SEPARATELY.

  ## On completion
  1. git add -A && git commit -m "complete: ralph-loop-007 — latency benchmark + measured constants"
  2. Update handoff_summary (note the measured medians for the docs loop)
  3. Mark all todos completed

  Begin. Mark todos in_progress before starting each task. One in_progress at a time.
---
```

---

```yaml
---
name: "ralph-loop-008"
task_name: "Agent-contract docs"
wave: 5
max_iterations: 2
on_max_iterations: checkpoint
status: completed

handoff_summary:
  done: "Agent Contract block added to both SKILL.md (call model, status/exit table, measured times, JSON schema). CLAUDE.md updated (exit codes 0/1/2/3/4, async --submit/--poll usage, .venv fast-path, _common import pattern). .env DRY TODO marked resolved. Phase 1 complete."
  failed: ""
  needed: ""

todos:
  - id: "loop-008-1"
    content: "Add an '## Agent Contract' section to both SKILL.md (call model, status table, exit codes, measured times, JSON schema, 'branch on status field' rule)"
    skill: "NA"
    agent: "analysis-worker"
    outcome: "both SKILL.md carry the Agent Contract block with measured expected/max"
    status: pending
    priority: high
  - id: "loop-008-2"
    content: "Update CLAUDE.md: exit-code table (add 3=running, 4=truncated), --submit/--poll usage, persistent-.venv fast-path note, _common import pattern"
    skill: "NA"
    agent: "analysis-worker"
    outcome: "CLAUDE.md reflects the async contract + exit codes"
    status: pending
    priority: high
  - id: "loop-008-3"
    content: "Mark 'DRY: extract shared .env preamble' resolved in TODOS.md; commit"
    skill: "NA"
    agent: "analysis-worker"
    outcome: "TODOS.md updated; committed"
    status: pending
    priority: medium

prompt: |
  ## Context from prior loop
  Done: [inject prior.handoff_summary.done]   # measured medians from Loop 007
  Failed: [inject prior.handoff_summary.failed]
  Needed: [inject prior.handoff_summary.needed]

  ## Objective
  Document the agent contract with the measured numbers, so the SKILL.md stop lying with "30-120s".

  ## Git checkpoint (run first)
  git add -A && git commit -m "checkpoint: before ralph-loop-008"

  ## Success criteria
  - [ ] Agent Contract block in both SKILL.md (with measured expected/max)
  - [ ] CLAUDE.md exit-code table + async usage + venv note updated
  - [ ] .env DRY TODO marked resolved

  ## Required skills
  - `NA` (technical writing): per impl plan Task 9

  ## Inputs
  - Impl plan Task 9
  - Loop 007 measured medians; final contract behaviour from Loops 004/005/006

  ## Expected outputs
  - Modified both `SKILL.md`, `CLAUDE.md`, `TODOS.md`

  ## Constraints
  - Numbers in docs must match the measured benchmark, not the seed estimates.

  ## On completion
  1. git add -A && git commit -m "complete: ralph-loop-008 — agent contract docs"
  2. Update handoff_summary
  3. Mark all todos completed

  Begin. Mark todos in_progress before starting each task. One in_progress at a time.
---
```
