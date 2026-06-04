"""Unit tests for skills/_common/edison_contract.py. No platform access."""
import json as _json
import sys
import pathlib
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "_common"))
from edison_contract import (
    Status, EXIT_CODES, classify,
    to_json, submitted_json, error_json, SCHEMA_VERSION,
    submit, poll, emit_and_exit,
    EXPECTED_SECONDS, MAX_SECONDS,
)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from conftest import FakeResponse, FakeEdisonClient


# ── classify ──────────────────────────────────────────────────────────────────

def test_classify_done():
    assert classify(FakeResponse(status="success", has_successful_answer=True)) is Status.DONE

def test_classify_no_answer_even_when_success():
    assert classify(FakeResponse(status="success", has_successful_answer=False)) is Status.NO_ANSWER

def test_classify_truncated():
    assert classify(FakeResponse(body="Task Truncated (Max Steps Reached)")) is Status.TRUNCATED

def test_classify_error_on_failed_status():
    assert classify(FakeResponse(status="failed")) is Status.ERROR

@pytest.mark.parametrize("inflight", ["queued", "in progress", "in_progress", "pending"])
def test_classify_running_on_nonterminal_status(inflight):
    assert classify(FakeResponse(status=inflight, answer="")) is Status.RUNNING

def test_exit_codes_complete():
    for s in Status:
        assert s in EXIT_CODES
    assert EXIT_CODES[Status.DONE] == 0
    assert EXIT_CODES[Status.SUBMITTED] == 0
    assert EXIT_CODES[Status.NO_ANSWER] == 2
    assert EXIT_CODES[Status.RUNNING] == 3
    assert EXIT_CODES[Status.TRUNCATED] == 4
    assert EXIT_CODES[Status.ERROR] == 1


# ── JSON builders ─────────────────────────────────────────────────────────────

CONTRACT_KEYS = {
    "schema_version", "skill", "status", "query", "task_id", "answer",
    "formatted_answer", "has_successful_answer", "elapsed_seconds",
    "expected_seconds", "max_seconds", "job_name", "error",
}

def test_to_json_shape_and_serializable():
    d = to_json(FakeResponse(answer="hi"), skill="precedent",
                elapsed_seconds=790.4, expected_seconds=800, max_seconds=1500)
    assert set(d.keys()) == CONTRACT_KEYS
    assert d["schema_version"] == SCHEMA_VERSION
    assert d["skill"] == "precedent"
    assert d["status"] == "done"
    assert d["answer"] == "hi"
    assert d["job_name"] == "job-test"
    assert _json.dumps(d)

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


# ── submit / poll / emit_and_exit ─────────────────────────────────────────────

def test_submit_returns_task_id():
    client = FakeEdisonClient([])
    tid = submit(client, {"name": "PRECEDENT", "query": "q"})
    assert tid == "sync-task-1"
    assert client.calls == [{"name": "PRECEDENT", "query": "q"}]

def test_poll_done():
    client = FakeEdisonClient([FakeResponse(status="success", answer="a")])
    assert classify(poll(client, "sync-task-1")) is Status.DONE

def test_poll_running():
    client = FakeEdisonClient([FakeResponse(status="in progress", answer="")])
    assert classify(poll(client, "sync-task-1")) is Status.RUNNING

def test_emit_and_exit_uses_status_exit_code(capsys):
    with pytest.raises(SystemExit) as exc:
        emit_and_exit({"status": "no_answer", "skill": "precedent"})
    assert exc.value.code == EXIT_CODES[Status.NO_ANSWER]
    assert '"status": "no_answer"' in capsys.readouterr().out


# ── seed constants ────────────────────────────────────────────────────────────

def test_seed_constants_present():
    assert EXPECTED_SECONDS["precedent"] == 800
    assert EXPECTED_SECONDS["literature"] == 500
    assert MAX_SECONDS["precedent"] == 1200
    assert MAX_SECONDS["literature"] == 1000
