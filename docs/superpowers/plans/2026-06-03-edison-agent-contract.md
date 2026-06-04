# Edison Agent Contract Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the Edison literature & precedent skills a machine-readable agent contract — async `--submit`/`--poll` with structured `--json` output and distinct exit codes — so an AI agent can submit a minutes-long query, get a `task_id` immediately, and poll it back.

**Architecture:** A new shared core `skills/_common/edison_contract.py` (status enum, `classify`, JSON builders, `submit`/`poll`, exit-code map) consumed by `literature_search.py`, `precedent_search.py`, and `async_batch.py`. Blocking stays the default (no caller breaks); async is explicit opt-in. A new `skills/_common/env_loader.py` removes the duplicated `.env` walk-up.

**Tech Stack:** Python 3.11+, `edison-client`, `pytest` (repo-root `tests/`, `FakeEdisonClient` fixtures in `tests/conftest.py`), `uv run` + the persistent `.venv`.

**Source spec:** `docs/superpowers/specs/2026-06-03-edison-agent-contract-design.md`

---

## File Structure

| File | Responsibility | New/Modify |
|---|---|---|
| `skills/_common/edison_contract.py` | Status enum, `classify`, JSON builders, `submit`/`poll`, `EXIT_CODES`, `emit_and_exit` | Create |
| `skills/_common/env_loader.py` | The `.env` walk-up, extracted once | Create |
| `tests/conftest.py` | Add `create_task`/`get_task` to fakes; `job_name` on `FakeResponse` | Modify |
| `tests/test_edison_contract.py` | Unit tests for the contract core | Create |
| `skills/edison-literature/scripts/literature_search.py` | `--submit`/`--poll`/`--json`; blocking default; use `_common` | Modify |
| `skills/edison-precedent/scripts/precedent_search.py` | same + fix `Yes.`-dedup + add `--verbose` | Modify |
| `skills/edison-async/scripts/async_batch.py` | adopt contract JSON; add `--json` | Modify |
| `skills/edison-evaluation/scripts/evaluate_skills.py` | latency benchmark mode | Modify |
| `skills/edison-literature/SKILL.md`, `skills/edison-precedent/SKILL.md`, `CLAUDE.md` | Agent Contract docs | Modify |

---

## Task 0: Spike — verify in-flight poll + sync task API (GATING, manual)

This is investigation, not TDD. It must complete before Task 3, because the `running`
status and the sync `submit`/`poll` signatures depend on facts we have not verified
(recall `get_tasks([id])` raised). Spend ~1 credit.

**Files:** none (throwaway probe in system temp).

- [ ] **Step 1: Submit a query and poll it WHILE running.** Run a precedent query in one
  shell; in another, immediately poll its `task_id` with `aget_task` before it finishes.

```python
# /tmp/edison_spike.py  (run with .venv/Scripts/python.exe)
import asyncio, os
from dotenv import load_dotenv
load_dotenv(r"<repo>/.env")
from edison_client import EdisonClient
c = EdisonClient(api_key=os.getenv("EDISON_PLATFORM_API_KEY"))

async def main():
    tid = await c.acreate_task({"name": __import__("edison_client").JobNames.PRECEDENT,
                                "query": "Has anyone X?", "runtime_config": {"max_steps": 50}})
    print("submitted:", tid)
    for _ in range(3):
        r = await c.aget_task(tid)          # poll a STILL-RUNNING task
        print("inflight status:", repr(getattr(r, "status", "<none>")))
        await asyncio.sleep(20)
asyncio.run(main())
```

- [ ] **Step 2: Record findings in the spec.** Note (a) the exact in-flight status string,
  (b) whether `aget_task(running_id)` raises. Also confirm the SYNC names: run
  `python -c "from edison_client import EdisonClient; c=EdisonClient(api_key='x'); print('create_task', hasattr(c,'create_task'), 'get_task', hasattr(c,'get_task'))"`.
  We verified `get_task`/`aget_task` work on COMPLETED tasks; this confirms the running case
  and the sync submit name.

- [ ] **Step 3: Decide.** If `aget_task(running_id)` raises → the `running`/exit-3 path is
  cut; the agent must submit-then-poll-after-completion only. Update Task 3 accordingly
  before building. If it returns a status string → record it; `classify`'s "non-terminal →
  running" rule already covers it (no enumeration needed).

> **NOTE for the worker:** Tasks 1, 2, 4 do NOT depend on the spike and can proceed in
> parallel. Only Task 3 (`submit`/`poll`) is gated on it.

---

## Task 1: Status enum, EXIT_CODES, classify

**Files:**
- Create: `skills/_common/edison_contract.py`
- Test: `tests/test_edison_contract.py`

- [ ] **Step 1: Write the failing test.**

```python
# tests/test_edison_contract.py
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "_common"))
from edison_contract import Status, EXIT_CODES, classify
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from conftest import FakeResponse


def test_classify_done():
    assert classify(FakeResponse(status="success", has_successful_answer=True)) is Status.DONE

def test_classify_no_answer_even_when_success():
    # success status but no answer found → no_answer (ordering matters)
    assert classify(FakeResponse(status="success", has_successful_answer=False)) is Status.NO_ANSWER

def test_classify_truncated():
    assert classify(FakeResponse(body="Task Truncated (Max Steps Reached)")) is Status.TRUNCATED

def test_classify_error_on_failed_status():
    assert classify(FakeResponse(status="failed")) is Status.ERROR

def test_classify_running_on_nonterminal_status():
    assert classify(FakeResponse(status="in_progress", answer="")) is Status.RUNNING

def test_exit_codes_complete():
    for s in Status:
        assert s in EXIT_CODES
    assert EXIT_CODES[Status.DONE] == 0
    assert EXIT_CODES[Status.SUBMITTED] == 0
    assert EXIT_CODES[Status.NO_ANSWER] == 2
    assert EXIT_CODES[Status.RUNNING] == 3
    assert EXIT_CODES[Status.TRUNCATED] == 4
    assert EXIT_CODES[Status.ERROR] == 1
```

- [ ] **Step 2: Run to verify it fails.**
Run: `uv run pytest tests/test_edison_contract.py -v`
Expected: FAIL with `ModuleNotFoundError: edison_contract`.

- [ ] **Step 3: Write the implementation.**

```python
# skills/_common/edison_contract.py
"""Agent contract for Edison skill scripts: status classification, JSON
output schema, exit codes, and sync submit/poll wrappers.

Imported via the same sys.path sibling pattern as edison_retry:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "_common"))
    from edison_contract import Status, classify, to_json, submit, poll, emit_and_exit
"""
import json
import pathlib
import sys
from enum import Enum

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from edison_retry import is_truncated  # noqa: E402

SCHEMA_VERSION = "1.0"


class Status(str, Enum):
    SUBMITTED = "submitted"   # task created, task_id returned
    RUNNING = "running"       # poll: not yet terminal
    DONE = "done"             # success + has answer
    NO_ANSWER = "no_answer"   # terminal, has_successful_answer False
    TRUNCATED = "truncated"   # hit step limit
    ERROR = "error"           # auth/network/hard failure


EXIT_CODES = {
    Status.SUBMITTED: 0,
    Status.DONE: 0,
    Status.NO_ANSWER: 2,
    Status.RUNNING: 3,
    Status.TRUNCATED: 4,
    Status.ERROR: 1,
}

_TERMINAL_SUCCESS = {"success"}
_TERMINAL_FAIL = {"failed", "error"}


def classify(response) -> Status:
    """Map an Edison response object to a contract Status.

    Ordering is deliberate:
      error (failed/error status) > truncated > running (non-terminal) >
      no_answer (success but no answer) > done.
    """
    status_str = (getattr(response, "status", "") or "").lower()
    if status_str in _TERMINAL_FAIL:
        return Status.ERROR
    if is_truncated(response):
        return Status.TRUNCATED
    if status_str and status_str not in _TERMINAL_SUCCESS:
        return Status.RUNNING
    if getattr(response, "has_successful_answer", None) is False:
        return Status.NO_ANSWER
    return Status.DONE
```

- [ ] **Step 4: Run to verify it passes.**
Run: `uv run pytest tests/test_edison_contract.py -v`
Expected: PASS (6 tests).

- [ ] **Step 5: Commit.**

```bash
git add skills/_common/edison_contract.py tests/test_edison_contract.py
git commit -m "feat(contract): status enum, exit codes, and classify()"
```

---

## Task 2: JSON builders (to_json / submitted_json / error_json)

**Files:**
- Modify: `skills/_common/edison_contract.py`
- Modify: `tests/conftest.py` (add `job_name` to `FakeResponse`)
- Test: `tests/test_edison_contract.py`

- [ ] **Step 1: Add `job_name` to FakeResponse.** In `tests/conftest.py`, in
`FakeResponse.__init__`, add a `job_name` parameter and attribute:

```python
    def __init__(
        self,
        *,
        answer: str = "Test answer",
        status: str = "success",
        truncated: bool = False,
        body: str | None = None,
        task_id: str = "fake-task-123",
        has_successful_answer: bool = True,
        job_name: str = "job-test",
    ):
        ...
        self.job_name = job_name
        self.query = "fake query"
```
(Add the two new attribute lines at the end of `__init__`.)

- [ ] **Step 2: Write the failing test.**

```python
# append to tests/test_edison_contract.py
from edison_contract import to_json, submitted_json, error_json, SCHEMA_VERSION
import json as _json

CONTRACT_KEYS = {
    "schema_version", "skill", "status", "query", "task_id", "answer",
    "formatted_answer", "has_successful_answer", "elapsed_seconds",
    "expected_seconds", "max_seconds", "job_name", "error",
}

def test_to_json_shape_and_serializable():
    d = to_json(FakeResponse(answer="hi"), skill="precedent",
                elapsed_seconds=790.4, expected_seconds=800, max_seconds=1500)
    assert set(d.keys()) == CONTRACT_KEYS          # curated schema, no model_dump noise
    assert d["schema_version"] == SCHEMA_VERSION
    assert d["skill"] == "precedent"
    assert d["status"] == "done"
    assert d["answer"] == "hi"
    assert d["job_name"] == "job-test"
    assert _json.dumps(d)                           # serializable

def test_to_json_no_internal_noise():
    d = to_json(FakeResponse(), skill="literature")
    for noisy in ("user", "project_id", "permitted_accessors", "total_cost"):
        assert noisy not in d

def test_submitted_json():
    d = submitted_json("task-abc", skill="precedent", expected_seconds=800, max_seconds=1500)
    assert d["status"] == "submitted"
    assert d["task_id"] == "task-abc"
    assert d["expected_seconds"] == 800

def test_error_json():
    d = error_json("boom", skill="literature", task_id=None)
    assert d["status"] == "error"
    assert d["error"] == "boom"
```

- [ ] **Step 3: Run to verify it fails.**
Run: `uv run pytest tests/test_edison_contract.py -k json -v`
Expected: FAIL with `ImportError: cannot import name 'to_json'`.

- [ ] **Step 4: Implement the builders.** Append to `skills/_common/edison_contract.py`:

```python
def to_json(response, *, skill, status=None, elapsed_seconds=None,
            expected_seconds=None, max_seconds=None, error=None) -> dict:
    """Curated, stable JSON contract built explicitly (NOT model_dump, which leaks
    internal fields like user/project_id/permitted_accessors)."""
    st = status or classify(response)
    return {
        "schema_version": SCHEMA_VERSION,
        "skill": skill,
        "status": st.value,
        "query": getattr(response, "query", None),
        "task_id": getattr(response, "task_id", None) or getattr(response, "id", None),
        "answer": getattr(response, "answer", None),
        "formatted_answer": getattr(response, "formatted_answer", None),
        "has_successful_answer": getattr(response, "has_successful_answer", None),
        "elapsed_seconds": elapsed_seconds,
        "expected_seconds": expected_seconds,
        "max_seconds": max_seconds,
        "job_name": getattr(response, "job_name", None),
        "error": error,
    }


def submitted_json(task_id, *, skill, expected_seconds, max_seconds) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "skill": skill,
        "status": Status.SUBMITTED.value,
        "query": None,
        "task_id": task_id,
        "answer": None,
        "formatted_answer": None,
        "has_successful_answer": None,
        "elapsed_seconds": None,
        "expected_seconds": expected_seconds,
        "max_seconds": max_seconds,
        "job_name": None,
        "error": None,
    }


def error_json(message, *, skill, task_id=None) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "skill": skill,
        "status": Status.ERROR.value,
        "query": None,
        "task_id": task_id,
        "answer": None,
        "formatted_answer": None,
        "has_successful_answer": None,
        "elapsed_seconds": None,
        "expected_seconds": None,
        "max_seconds": None,
        "job_name": None,
        "error": str(message),
    }
```

- [ ] **Step 5: Run to verify it passes.**
Run: `uv run pytest tests/test_edison_contract.py -v`
Expected: PASS (all contract tests).

- [ ] **Step 6: Commit.**

```bash
git add skills/_common/edison_contract.py tests/conftest.py tests/test_edison_contract.py
git commit -m "feat(contract): curated to_json/submitted_json/error_json builders"
```

---

## Task 3: submit / poll / emit_and_exit (GATED on Task 0)

**Files:**
- Modify: `skills/_common/edison_contract.py`
- Modify: `tests/conftest.py` (add `create_task`/`get_task` to `FakeEdisonClient`)
- Test: `tests/test_edison_contract.py`

> If Task 0 found that `aget_task` raises on a running task, drop the `running`-path test
> below and document "poll only after completion" in the SKILL.md (Task 9).

- [ ] **Step 1: Extend the fake client.** In `tests/conftest.py`, add to `FakeEdisonClient`:

```python
    def create_task(self, task) -> str:
        self.calls.append(task)
        return "sync-task-1"

    def get_task(self, task_id: str):
        if not self._queue:
            raise RuntimeError("FakeEdisonClient: no more responses in queue")
        return self._queue.pop(0)
```

- [ ] **Step 2: Write the failing test.**

```python
# append to tests/test_edison_contract.py
from edison_contract import submit, poll, emit_and_exit, EXIT_CODES, Status
from conftest import FakeEdisonClient
import pytest

def test_submit_returns_task_id():
    client = FakeEdisonClient([])
    tid = submit(client, {"name": "PRECEDENT", "query": "q"})
    assert tid == "sync-task-1"
    assert client.calls == [{"name": "PRECEDENT", "query": "q"}]

def test_poll_done():
    client = FakeEdisonClient([FakeResponse(status="success", answer="a")])
    resp = poll(client, "sync-task-1")
    assert classify(resp) is Status.DONE

def test_poll_running():
    client = FakeEdisonClient([FakeResponse(status="in_progress", answer="")])
    resp = poll(client, "sync-task-1")
    assert classify(resp) is Status.RUNNING

def test_emit_and_exit_uses_status_exit_code(capsys):
    with pytest.raises(SystemExit) as exc:
        emit_and_exit({"status": "no_answer", "skill": "precedent"})
    assert exc.value.code == EXIT_CODES[Status.NO_ANSWER]
    out = capsys.readouterr().out
    assert '"status": "no_answer"' in out
```

- [ ] **Step 3: Run to verify it fails.**
Run: `uv run pytest tests/test_edison_contract.py -k "submit or poll or emit" -v`
Expected: FAIL (`cannot import name 'submit'`).

- [ ] **Step 4: Implement.** Append to `skills/_common/edison_contract.py`:

```python
def submit(client, task) -> str:
    """Submit a task (sync) and return its task_id."""
    return client.create_task(task)


def poll(client, task_id):
    """Fetch a task by id (sync). Returns the response object."""
    return client.get_task(task_id)


def emit_and_exit(payload: dict):
    """Print the JSON contract object to stdout and exit with the status's code."""
    print(json.dumps(payload, default=str))
    sys.exit(EXIT_CODES[Status(payload["status"])])
```

- [ ] **Step 5: Run to verify it passes.**
Run: `uv run pytest tests/test_edison_contract.py -v`
Expected: PASS.

- [ ] **Step 6: Commit.**

```bash
git add skills/_common/edison_contract.py tests/conftest.py tests/test_edison_contract.py
git commit -m "feat(contract): sync submit/poll + emit_and_exit"
```

---

## Task 4: env_loader.py (folds in the DRY .env TODO)

**Files:**
- Create: `skills/_common/env_loader.py`
- Test: `tests/test_env_loader.py` (mirror existing `tests/test_env_walkup.py`)

- [ ] **Step 1: Write the failing test.**

```python
# tests/test_env_loader.py
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "_common"))
from env_loader import find_env_file

def test_prefers_env_edison_over_env(tmp_path):
    (tmp_path / ".env.edison").write_text("X=1")
    (tmp_path / ".env").write_text("X=2")
    assert find_env_file(tmp_path).name == ".env.edison"

def test_falls_back_to_env(tmp_path):
    (tmp_path / ".env").write_text("X=2")
    assert find_env_file(tmp_path).name == ".env"

def test_stops_at_git_root(tmp_path):
    (tmp_path / ".git").mkdir()
    assert find_env_file(tmp_path) is None
```

- [ ] **Step 2: Run to verify it fails.**
Run: `uv run pytest tests/test_env_loader.py -v`
Expected: FAIL (`ModuleNotFoundError: env_loader`).

- [ ] **Step 3: Implement.**

```python
# skills/_common/env_loader.py
"""Shared .env discovery + load for Edison skill scripts. Replaces the 12-line
walk-up duplicated across every script (TODOS.md: 'DRY: extract shared .env preamble').

Usage (each script, before reading os.getenv):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "_common"))
    from env_loader import load_env
    load_env(__file__)
"""
import os
import pathlib


def find_env_file(start: pathlib.Path, levels: int = 8):
    """Walk up from `start` looking for .env.edison then .env; stop at a .git root."""
    root = pathlib.Path(start)
    for _ in range(levels):
        if (root / ".env.edison").exists():
            return root / ".env.edison"
        if (root / ".env").exists():
            return root / ".env"
        if (root / ".git").is_dir():
            return None
        if root.parent == root:
            return None
        root = root.parent
    return None


def load_env(script_file: str) -> None:
    """Load the nearest .env into the environment. No-op if python-dotenv absent."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    explicit = os.environ.get("EDISON_ENV_FILE")
    if explicit:
        load_dotenv(explicit)
        return
    found = find_env_file(pathlib.Path(script_file).resolve().parent)
    if found:
        load_dotenv(found)
```

- [ ] **Step 4: Run to verify it passes.**
Run: `uv run pytest tests/test_env_loader.py -v`
Expected: PASS.

- [ ] **Step 5: Commit.**

```bash
git add skills/_common/env_loader.py tests/test_env_loader.py
git commit -m "feat(common): shared env_loader, resolves .env DRY TODO"
```

---

## Task 5: Wire literature_search.py (blocking default + --submit/--poll/--json)

**Files:**
- Modify: `skills/edison-literature/scripts/literature_search.py`
- Test: `tests/test_literature_cli.py`

**Design:** keep `main()`'s blocking path as the default (unchanged behaviour). Add
`--submit` (submit, print `submitted_json`, exit 0), `--poll TASK_ID` (poll, print
`to_json`, exit by status), and `--json` (emit `to_json` instead of Markdown for the
blocking path). Replace the inline `.env` block with `env_loader.load_env`.

`EXPECTED_SECONDS`/`MAX_SECONDS` live in `edison_contract` (seeded from the n=1 live test):

- [ ] **Step 1: Add seed constants to the contract.** Append to
`skills/_common/edison_contract.py`:

```python
# Seeded from 2026-06-03 live test (precedent ~790s, n=1). Refine via the
# evaluate_skills.py benchmark (plan Task 8). literature unmeasured — conservative.
EXPECTED_SECONDS = {"literature": 180, "precedent": 800}
MAX_SECONDS = {"literature": 1500, "precedent": 1500}
```

- [ ] **Step 2: Write the failing test** (drives the dispatch helpers; keeps the script
testable without the platform by importing its functions).

```python
# tests/test_literature_cli.py
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]
                      / "skills" / "edison-literature" / "scripts"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "_common"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import literature_search as lit
from conftest import FakeEdisonClient, FakeResponse
from edison_contract import Status

def test_run_submit_emits_submitted_json(capsys):
    client = FakeEdisonClient([])
    payload = lit.run_submit(client, "what is X?")
    assert payload["status"] == "submitted"
    assert payload["task_id"] == "sync-task-1"
    assert payload["skill"] == "literature"
    assert payload["expected_seconds"] == 180

def test_run_poll_emits_contract_json():
    client = FakeEdisonClient([FakeResponse(status="success", answer="A", job_name="job-lit")])
    payload = lit.run_poll(client, "sync-task-1")
    assert payload["status"] == "done"
    assert payload["answer"] == "A"
    assert payload["skill"] == "literature"
```

- [ ] **Step 3: Run to verify it fails.**
Run: `uv run pytest tests/test_literature_cli.py -v`
Expected: FAIL (`module 'literature_search' has no attribute 'run_submit'`).

- [ ] **Step 4: Implement the dispatch helpers + imports.** In
`literature_search.py`:

(a) Replace the inline dotenv block (lines ~34-52) with:

```python
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "_common"))
from env_loader import load_env
load_env(__file__)
```

(b) Extend the `_common` import line to add the contract:

```python
from edison_contract import (
    submit, poll, to_json, submitted_json, error_json, emit_and_exit,
    EXPECTED_SECONDS, MAX_SECONDS,
)
```

(c) Add the helpers (above `main`):

```python
SKILL = "literature"

def run_submit(client, query, continued_from=None, max_steps=DEFAULT_MAX_STEPS) -> dict:
    task = build_task(query, False, continued_from, high=False, max_steps=max_steps)
    task_id = submit(client, task)
    return submitted_json(task_id, skill=SKILL,
                          expected_seconds=EXPECTED_SECONDS[SKILL],
                          max_seconds=MAX_SECONDS[SKILL])

def run_poll(client, task_id) -> dict:
    resp = poll(client, task_id)
    return to_json(resp, skill=SKILL,
                   expected_seconds=EXPECTED_SECONDS[SKILL],
                   max_seconds=MAX_SECONDS[SKILL])
```

(d) In `main()`, add args and branch BEFORE the existing blocking logic:

```python
    parser.add_argument("--submit", action="store_true",
                        help="Submit async; print {task_id, status:submitted} and exit")
    parser.add_argument("--poll", metavar="TASK_ID",
                        help="Poll a previously submitted task; print JSON and exit by status")
    parser.add_argument("--json", action="store_true",
                        help="Emit the JSON contract instead of Markdown")
    # ... after args parsed and client built:
    if args.poll:
        emit_and_exit(run_poll(client, args.poll))
    if args.submit:
        emit_and_exit(run_submit(client, args.query, args.continued_from, args.max_steps))
```

(e) In the blocking path, when `args.json`, emit `to_json(...)` via `emit_and_exit`
instead of Markdown (wrap the existing render).

- [ ] **Step 5: Run to verify it passes.**
Run: `uv run pytest tests/test_literature_cli.py -v`
Expected: PASS.

- [ ] **Step 6: Regression — blocking default unchanged.** Run the existing suite:
Run: `uv run pytest -v`
Expected: PASS (no existing test broke; bare `--query` still blocks/prints Markdown).

- [ ] **Step 7: Commit.**

```bash
git add skills/edison-literature/scripts/literature_search.py skills/_common/edison_contract.py tests/test_literature_cli.py
git commit -m "feat(literature): async --submit/--poll/--json over shared contract"
```

---

## Task 6: Wire precedent_search.py (+ fix Yes.-dedup + add --verbose)

**Files:**
- Modify: `skills/edison-precedent/scripts/precedent_search.py`
- Test: `tests/test_precedent_cli.py`

- [ ] **Step 1: Write the failing test** (covers the contract helpers AND the render dedup):

```python
# tests/test_precedent_cli.py
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]
                      / "skills" / "edison-precedent" / "scripts"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "_common"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import precedent_search as pre
from conftest import FakeEdisonClient, FakeResponse

def test_run_submit_skill_is_precedent():
    payload = pre.run_submit(FakeEdisonClient([]), "Has anyone X?")
    assert payload["skill"] == "precedent"
    assert payload["expected_seconds"] == 800

def test_render_dedupes_yes_prefix():
    # The precedent agent prepends "Yes." then the synthesis repeats it.
    body = "Yes. ## Answer\n\nYes. Multiple studies ..."
    out = pre.dedupe_verdict(body)
    assert out.count("Yes.") == 1 or out.startswith("Yes.\n")
    assert "## Answer" in out
```

- [ ] **Step 2: Run to verify it fails.**
Run: `uv run pytest tests/test_precedent_cli.py -v`
Expected: FAIL (`no attribute 'run_submit'` / `'dedupe_verdict'`).

- [ ] **Step 3: Implement.** Do the same import swap as Task 5 step 4(a)/(b)
(`env_loader.load_env`; import the contract helpers). Then add the skill constant and
dispatch helpers:

```python
SKILL = "precedent"

def run_submit(client, query, continued_from=None, max_steps=DEFAULT_MAX_STEPS) -> dict:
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
    resp = poll(client, task_id)
    return to_json(resp, skill=SKILL,
                   expected_seconds=EXPECTED_SECONDS[SKILL],
                   max_seconds=MAX_SECONDS[SKILL])
```

Wire `--submit`/`--poll`/`--json` in `main()` exactly as Task 5 step 4(d). Add the dedup
helper and call it in `render_result`:

```python
import re

def dedupe_verdict(text: str) -> str:
    """The precedent agent emits 'Yes. ## Answer\\n\\nYes. ...'. Collapse the
    doubled verdict prefix so the rendered answer reads cleanly."""
    return re.sub(r"^(Yes|No)\.\s*(##\s*Answer\s*)?\n+\1\.\s*", r"\1. ", text, count=1)
```

In `render_result`, wrap the answer body: `dedupe_verdict(result["formatted_answer"] or result["answer"])`.

Add `--verbose` to the parser (parity with literature; it can be a no-op pass-through that
includes the raw response fields in `--json`, or surfaces `answer_reasoning`).

- [ ] **Step 4: Run to verify it passes.**
Run: `uv run pytest tests/test_precedent_cli.py -v`
Expected: PASS.

- [ ] **Step 5: Commit.**

```bash
git add skills/edison-precedent/scripts/precedent_search.py tests/test_precedent_cli.py
git commit -m "feat(precedent): async contract, --verbose parity, fix Yes. dedup"
```

---

## Task 7: async_batch.py adopts the contract (--json)

**Files:**
- Modify: `skills/edison-async/scripts/async_batch.py`
- Test: `tests/test_async_batch_helpers.py` (extend existing)

- [ ] **Step 1: Write the failing test.**

```python
# extend tests/test_async_batch_helpers.py
def test_results_to_json_uses_contract():
    import async_batch as ab           # already importable via existing test's sys.path
    from conftest import FakeResponse
    results = [{"task_id": "t1", "query": {"name": "PRECEDENT", "query": "q"},
                "response": FakeResponse(status="success", answer="A"), "status": "success"}]
    payloads = ab.results_to_json(results)
    assert payloads[0]["status"] == "done"
    assert payloads[0]["task_id"] == "t1"
```

- [ ] **Step 2: Run to verify it fails.** `uv run pytest tests/test_async_batch_helpers.py -k json -v` → FAIL.

- [ ] **Step 3: Implement** `results_to_json` in `async_batch.py` that maps each result
dict through `to_json` (importing from `edison_contract`), and add a `--json` flag to
`main()` that prints `json.dumps(results_to_json(results))` instead of Markdown. Replace
the inline `.env` block with `env_loader.load_env(__file__)`.

- [ ] **Step 4: Run to verify it passes.** `uv run pytest tests/test_async_batch_helpers.py -v` → PASS.

- [ ] **Step 5: Commit.**

```bash
git add skills/edison-async/scripts/async_batch.py tests/test_async_batch_helpers.py
git commit -m "feat(async): emit contract JSON via shared core"
```

---

## Task 8: Latency benchmark (extend evaluate_skills.py)

**Files:**
- Modify: `skills/edison-evaluation/scripts/evaluate_skills.py`
- Output: `results/skill_latency.md` + `results/skill_latency.jsonl`

- [ ] **Step 1: Add a `--latency` mode** that, for a small fixed query set (≤3 literature +
≤3 precedent), submits with `--no-retry`, records `{skill, query, submit_seconds,
complete_seconds, status, task_id}` to JSONL using `time.monotonic()` around submit and
around completion, and computes min/median/max. **Run via the persistent `.venv`** to avoid
the ~11s `uv` cold-start per call.

- [ ] **Step 2: Run it (spends real credits, minutes each).**
Run: `.venv/Scripts/python.exe skills/edison-evaluation/scripts/evaluate_skills.py --latency --output results/skill_latency.md`
Expected: a JSONL + Markdown table with measured ranges and an explicit "n≤3, high variance" caveat.

- [ ] **Step 3: Feed numbers back.** Update `EXPECTED_SECONDS`/`MAX_SECONDS` in
`edison_contract.py` with the measured medians/maxes.

- [ ] **Step 4: Commit.**

```bash
git add skills/edison-evaluation/scripts/evaluate_skills.py skills/_common/edison_contract.py results/skill_latency.md results/skill_latency.jsonl
git commit -m "feat(eval): latency benchmark; seed contract expected/max from measurements"
```

---

## Task 9: Docs — Agent Contract block

**Files:**
- Modify: `skills/edison-literature/SKILL.md`, `skills/edison-precedent/SKILL.md`, `CLAUDE.md`

- [ ] **Step 1:** Add an "## Agent Contract" section to both SKILL.md files: the call model
(`--submit` → `task_id`; `--poll` → status), the status table + exit codes
(0/1/2/3/4), the measured `expected_seconds`/`max_seconds`, the JSON schema, and the rule
"branch on the JSON `status` field; exit code is a secondary convenience."

- [ ] **Step 2:** Update `CLAUDE.md`: the exit-code table (add 3=running, 4=truncated),
async `--submit`/`--poll` usage examples, the persistent-`.venv` fast-path note (~6s vs ~15s),
and the `_common` `env_loader`/`edison_contract` import pattern.

- [ ] **Step 3:** Mark the "DRY: extract shared .env preamble" item resolved in `TODOS.md`.

- [ ] **Step 4: Commit.**

```bash
git add skills/edison-literature/SKILL.md skills/edison-precedent/SKILL.md CLAUDE.md TODOS.md
git commit -m "docs: agent contract, exit codes, venv fast-path; resolve .env DRY TODO"
```

---

## Final verification

- [ ] **Full suite:** `uv run pytest -v` → all green (existing + new).
- [ ] **Blocking unchanged:** `.venv/Scripts/python.exe skills/edison-literature/scripts/literature_search.py --query "test" --no-retry` still prints Markdown.
- [ ] **Async round-trip (1 credit):** `--submit` returns a `task_id`; `--poll <id>` returns `running` then `done`.
