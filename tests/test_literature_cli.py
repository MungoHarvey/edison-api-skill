"""Unit tests for literature_search.py contract dispatch helpers. No platform access."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]
                      / "skills" / "edison-literature" / "scripts"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "_common"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import literature_search as lit
from conftest import FakeEdisonClient, FakeResponse


def test_run_submit_emits_submitted_json():
    payload = lit.run_submit(FakeEdisonClient([]), "what is X?")
    assert payload["status"] == "submitted"
    assert payload["task_id"] == "sync-task-1"
    assert payload["skill"] == "literature"
    assert payload["expected_seconds"] == 500


def test_run_poll_emits_contract_json():
    client = FakeEdisonClient([FakeResponse(status="success", answer="A", job_name="job-lit")])
    payload = lit.run_poll(client, "sync-task-1")
    assert payload["status"] == "done"
    assert payload["answer"] == "A"
    assert payload["skill"] == "literature"


def test_run_poll_running_status():
    client = FakeEdisonClient([FakeResponse(status="in progress", answer="")])
    payload = lit.run_poll(client, "sync-task-1")
    assert payload["status"] == "running"
