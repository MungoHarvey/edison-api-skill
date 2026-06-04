---
name: edison-literature
description: >
  This skill should be used when the user asks a scientific literature question,
  wants cited evidence for a claim, asks "what does the literature say about X",
  wants a literature review or summary, needs references for a grant or paper,
  or asks an open-ended biological or clinical question requiring primary evidence.
  Use for synthesis questions like "what are the mechanisms of X" or "what evidence
  supports Y". Distinct from precedent search (binary yes/no) — this skill returns
  a synthesised, cited answer from published papers.
version: 0.1.0
---

# Edison Literature Search

## Purpose

Invoke `JobNames.LITERATURE` on the Edison platform — a PaperQA3-powered agent that
searches scientific databases, retrieves full papers, and synthesises a cited answer
to an open scientific question.

**Use for:**
- Open-ended scientific questions requiring evidence from published papers
- Literature-backed summaries for grant writing or research updates
- Formatted answers with references for biological or clinical questions
- Follow-up queries that build on a prior literature search

**Do NOT use for:**
- Binary "has anyone done X" questions — use `edison-precedent` instead
- Chemistry or synthesis questions — use `edison-molecules`
- Analysing your own datasets — use `edison-analysis`

---

## Prerequisites

- Edison environment configured (run `edison-setup` skill first if uncertain)
- `.env` file with `EDISON_PLATFORM_API_KEY` set at project root

---

## Usage

### Single query

```bash
uv run skills/edison-literature/scripts/literature_search.py \
    --query "What are the mechanisms by which TDP-43 aggregation impairs motor neuron function in ALS?"
```

### High-reasoning variant (LITERATURE_HIGH)

```bash
uv run skills/edison-literature/scripts/literature_search.py \
    --query "What are the mechanisms by which TDP-43 aggregation impairs motor neuron function in ALS?" \
    --high
```

Use `--high` when:
- The standard `LITERATURE` result lacks depth or cites insufficient papers
- The question requires state-of-the-art synthesis across a complex or contested field
- Credit budget allows for a slower, higher-quality run

`LITERATURE_HIGH` is slower than `LITERATURE` (allow 3–10 minutes) and uses more credits.
Verify it is supported by the installed package before use:

```bash
python -c "from edison_client import JobNames; print([j.name for j in JobNames])"
```

### With verbose output (includes full paper metadata)

```bash
uv run skills/edison-literature/scripts/literature_search.py \
    --query "..." \
    --verbose
```

### Follow-up / chained query

```bash
uv run skills/edison-literature/scripts/literature_search.py \
    --query "From the previous answer, which of those mechanisms are therapeutically tractable?" \
    --continued-from <task_id_from_prior_run>
```

### Output to file

```bash
uv run skills/edison-literature/scripts/literature_search.py \
    --query "..." \
    --output results/literature_output.md
```

---

## Agent Contract

Built for agent consumption. An agent should use the async path — do NOT block a tool
call for minutes.

**Call model**
- `--submit --query "..."` → returns `{task_id, status:"submitted", expected_seconds, max_seconds}` JSON in ~1.5s, exits 0. Tell the user "running, expect ~8 min" and move on.
- `--poll TASK_ID` → returns the JSON contract for the task's current status; exit code encodes status.
- Default (`--query "..."`, no flag) → blocks until done, prints Markdown (unchanged). Add `--json` for the structured object.

**Status + exit codes** (branch on the JSON `status` field; exit code is secondary — a `$?` of 2/3/4 is semantic, not a failure)

| status | meaning | exit |
|---|---|---|
| `submitted` | task created, `task_id` returned | 0 |
| `running` | poll: still working (`queued` / `in progress`) | 3 |
| `done` | completed with answer | 0 |
| `no_answer` | completed, no answer found | 2 |
| `truncated` | hit step limit | 4 |
| `error` | auth / network / hard failure | 1 |

**Measured response times** (`benchmark_latency.py`, n=1, high variance)
- submit: ~1.5s
- completion: ~430s (~7 min) at `max_steps=60`; **expected ~500s / max ~1000s at the default `max_steps=100`**. Scales with `max_steps`.

**JSON schema:** `{schema_version, skill, status, query, task_id, answer, formatted_answer, has_successful_answer, elapsed_seconds, expected_seconds, max_seconds, job_name, error}`. Citations are inline in `formatted_answer` (no structured citations field).

---

## Output Format

```
=== ANSWER ===
<synthesised answer text>

=== FORMATTED ANSWER (with references) ===
<answer with inline citations and reference list>

=== TASK ID ===
<uuid>  ← save this to run follow-up queries with --continued-from
```

With `--output`, the formatted answer is saved as Markdown.

---

## Key Response Fields

| Field | Description |
|---|---|
| `answer` | Plain text synthesised answer |
| `formatted_answer` | Answer with inline citations and reference list |
| `has_successful_answer` | `False` means insufficient literature found |

With `--verbose`, also available:
- `environment_frame` — full paper contexts, metadata, and raw retrieval data
- `agent_state` — step-by-step agent reasoning trace

---

## Retry on Truncation

If the agent hits the step limit before completing, the script automatically retries
with a larger budget (1.5× per attempt, up to 300 steps). The output will include a
truncation warning if all retries are exhausted.

```bash
# Increase starting budget for complex queries (default: 100)
uv run skills/edison-literature/scripts/literature_search.py \
    --query "..." --max-steps 150

# Allow more retries (default: 3)
uv run skills/edison-literature/scripts/literature_search.py \
    --query "..." --max-retries 5

# Disable retry (single attempt only)
uv run skills/edison-literature/scripts/literature_search.py \
    --query "..." --no-retry
```

Exit code `2` means the result was truncated after all retries, or `has_successful_answer` is False.

---

## Error Handling

| Error | Cause | Fix |
|---|---|---|
| `has_successful_answer = False` | Insufficient literature coverage | Rephrase query; broaden or narrow scope |
| `AuthenticationError` | Bad API key | Check `.env`; regenerate at platform |
| Timeout / long wait | Heavy search load | Use `edison-async` skill for non-blocking submission |
| Exit code 2 + truncation warning | Agent hit step limit on all retries | Increase `--max-steps` or `--max-retries` |

---

## Additional Resources

- **[`references/query-guide.md`](references/query-guide.md)** — how to write effective
  literature queries, iteration patterns with `--continued-from`, and common anti-patterns.
