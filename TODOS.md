# TODOS

## ✅ RESOLVED (2026-06-04, Loop 003) — DRY: extract shared .env preamble

Resolved by `skills/_common/env_loader.py` (`load_env(__file__)`), now used by
literature / precedent / async_batch. The PEP 723 `[tool.uv.sources]` blocker was avoided
via the `sys.path.insert(... / "_common")` sibling-import pattern (same as `edison_retry`).

**What:** Extract the 12-line `.env` walk-up preamble (EDISON_ENV_FILE check → .env.edison → .env → .git stop) into a shared helper `skills/common/env_loader.py`, imported as a local `uv` path dependency in each script's PEP 723 block.

**Why:** Currently all 8 scripts have identical preambles. If the walk-up logic changes (e.g., adding `.env.local` support), it requires editing 8 files.

**Pros:** Single source of truth for env loading logic. Easier to test.

**Cons:** Requires adding `"./skills/common"` as a path dep in every PEP 723 `[tool.uv.sources]` block, which complicates standalone script execution. Non-trivial for the PEP 723 self-contained model.

**Context:** Added after the 2026-04-17 setup overhaul (design-404-fix-setup-overhaul-20260417.md). Walk-up logic was just updated from 7 scripts to 8 — next change will be 8+ edits again. Deferred because tests come first.

**Depends on:** §8 (pytest setup) green. Local path deps in uv verified to work with `uv run`.

**Where to start:** `uv` docs on `[tool.uv.sources]` with path dependencies in PEP 723 scripts.

## Add GitHub Actions CI (pairs with Dependabot)

**What:** Add `.github/workflows/test.yml` running `uv run --group dev pytest tests/` on push + PR (Linux runner, Python 3.11).

**Why:** Dependabot already opens dependency-bump PRs but can't tell if a bump breaks us. CI auto-runs the 103-test suite against every bump — so a future `edison-client` release that changes `create_task`/`get_task`/status strings (the behavior the agent contract is built on) goes red on the Dependabot PR instead of failing in production. Also proves cross-platform: tests are authored on Windows but would run on Linux.

**Pros:** Automatic regression net on dependency bumps; branch protection (require green before merge); free at this scale. The canonical command is already green + SDK-free, so the workflow is ~15 lines.

**Cons:** None material. Needs `uv` set up in the runner (astral-sh/setup-uv action).

**Depends on:** Nothing. The suite already passes via `uv run --group dev pytest tests/`.

**Where to start:** `astral-sh/setup-uv@v3` + a single `run: uv run --group dev pytest tests/` step.

## gitignore .advanced-plans/state/

**What:** Add `.advanced-plans/state/` to `.gitignore`.

**Why:** `loop-complete.json` is ephemeral ralph runtime state (overwritten each loop). The phase plan / loops / index are worth keeping; the state bus is not.

**Pros:** Stops transient build state polluting commit history.

**Cons:** `/next-loop` resume-detection reads `state/` — keep it locally, just untracked.

**Depends on:** Nothing.

## truncation_prefix: report actual final budget not initial budget

**What:** `truncation_prefix(attempts, final_budget)` is called with `args.max_steps` (the *initial* budget) in all 5 callers (`literature_search.py`, `precedent_search.py`, `chemistry_task.py`, `data_analysis.py`, `async_batch.py`). After escalation, the true final budget could be 150, 225, or 300 — but the warning says "final budget: 100 steps."

**Why:** Misleading to the user if they see "final budget: 100 steps" when the retry actually ran at 300 steps.

**Fix:** Change `submit_with_retry` and `submit_with_retry_async` to return a 3-tuple `(response, was_truncated, final_budget)` and update all 5 callers to pass `final_budget` to `truncation_prefix`.

**Cons:** Touches 5 callers, minor API change to shared module.

**Context:** Identified in adversarial review of 2026-04-20 max-steps/retry PR. Deferred as cosmetic — not worth the scope increase in that PR.

**Depends on:** Nothing.

## Investigate where total_cost / total_queries get populated

**What:** The `PQATaskResponse` exposes `total_cost` and `total_queries` fields, but both
returned `None` for a completed PRECEDENT task (`job-futurehouse-paperqa3-precedent`,
2026-06-03 live test). Determine which job types/endpoints populate them, or whether a
separate billing/usage call is required.

**Why:** Per-query cost visibility is high-value for the agent contract — an agent (and its
user) should be able to see what a 13-minute query cost. The 2026-06-03 agent-contract spec
(`docs/superpowers/specs/2026-06-03-edison-agent-contract-design.md`) explicitly does NOT
surface cost until this is confirmed populated.

**Pros:** Unlocks a `cost` field in the JSON contract. Lets agents budget/warn on spend.

**Cons:** May require an extra API call per task (latency/quota). Field semantics undocumented.

**Context:** Found during the `/plan-eng-review` of the agent-contract spec. Both fields
present in `model_dump()` output but null. Possibly populated only after billing settles,
or only for certain job types (LITERATURE vs PRECEDENT vs ANALYSIS).

**Depends on:** Nothing. Best done alongside the Phase 1 contract spike (we're already
poking the API there).

**Where to start:** Poll a few completed tasks of different `job_name` types and inspect
`total_cost`/`total_queries`; check edison-client for a usage/billing endpoint.

## data_analysis.py answer extraction + proper data upload

**What:** Two bugs in `skills/edison-analysis/scripts/data_analysis.py`. (1) The script reads `response.answer`, but ANALYSIS tasks nest the real answer at `environment_frame["state"]["state"]["answer"]` — result is that successful runs look empty or mis-rendered. (2) Inline data is stitched into the query string, which is the wrong mechanism; the Edison SDK exposes `astore_file_content()` for data uploads, which avoids the 20k-char truncation and lets the agent reference data as a proper artifact.

**Why:** Users running `data_analysis.py` today either see blank answers, partial answers, or answers missing structured content. The inline-query approach also hits the `MAX_DATA_CHARS = 20_000` cap for any non-trivial dataset.

**Pros:** Makes the analysis skill actually usable. Removes the 20k-char ceiling. Brings the script in line with the other skills, which return useful output.

**Cons:** Requires understanding Edison's `environment_frame` schema (poorly documented). `astore_file_content()` changes the task submission shape (file_id vs inline), so error paths need a pass. Moderate-size change.

**Context:** Identified during the 2026-04-20 eng-review of the max_steps/retry design (`docs/superpowers/specs/2026-04-20-edison-max-steps-retry-design.md`) and explicitly held out of that spec's scope. The retry spec handles truncation across all skills uniformly; this data-analysis fix is orthogonal.

**Depends on:** Nothing — can land independently. Best landed after the retry spec so it inherits the retry wrapper automatically (one fewer merge to reconcile).

**Where to start:** (1) Read `environment_frame` in a verbose-mode sample response from ANALYSIS; confirm the answer path. (2) Read edison-client's `astore_file_content()` signature and an example in the SDK repo. (3) Refactor `build_query_with_data` into two branches: inline (small data, current behaviour) vs uploaded (large data, new path).
