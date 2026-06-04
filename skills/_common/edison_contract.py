"""Agent contract for Edison skill scripts: status classification, JSON output
schema, exit codes, and sync submit/poll wrappers.

Imported via the same sys.path sibling pattern as edison_retry:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "_common"))
    from edison_contract import (
        Status, classify, to_json, submitted_json, error_json,
        submit, poll, emit_and_exit, EXIT_CODES,
        EXPECTED_SECONDS, MAX_SECONDS,
    )

Status mapping verified against the live API (Loop 001, 2026-06-04):
    terminal success -> "success"
    in-flight        -> "queued", "in progress"   (any non-terminal string -> running)
    terminal failure -> "failed", "error"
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
    RUNNING = "running"       # poll: not yet terminal (queued / in progress)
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

# Measured 2026-06-04 (benchmark_latency.py, n=1/skill, high variance). Targets the
# DEFAULT max_steps=100 the agent submits at:
#   precedent  579s@60steps / 790s@100steps  -> expected 800, max 1200
#   literature 432s@60steps (100 extrapolated) -> expected 500, max 1000
EXPECTED_SECONDS = {"literature": 500, "precedent": 800}
MAX_SECONDS = {"literature": 1000, "precedent": 1200}

_TERMINAL_SUCCESS = {"success"}
_TERMINAL_FAIL = {"failed", "error"}


def classify(response) -> Status:
    """Map an Edison response object to a contract Status.

    Ordering is deliberate:
      error (failed/error status) > truncated > running (non-terminal) >
      no_answer (success but no answer) > done.
    Any non-terminal, non-failed status string (e.g. 'queued', 'in progress')
    classifies as running without enumeration.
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


def submit(client, task) -> str:
    """Submit a task (sync) and return its task_id.

    Verified (Loop 001): client.create_task(TaskRequest) returns a str task_id.
    """
    return client.create_task(task)


def poll(client, task_id):
    """Fetch a task by id (sync). Returns the response object.

    Verified (Loop 001): client.get_task(running_id) does NOT raise; returns a
    response whose .status is 'queued'/'in progress' while running, 'success' when done.
    """
    return client.get_task(task_id)


def emit_and_exit(payload: dict):
    """Print the JSON contract object to stdout and exit with the status's code."""
    print(json.dumps(payload, default=str))
    sys.exit(EXIT_CODES[Status(payload["status"])])
