"""Unit tests for literature_search.py contract dispatch helpers. No platform access."""
import sys
import types
import pathlib

# Stub heavy SDK imports so the script imports without edison-client installed
# (mirrors tests/test_async_batch_helpers.py — keeps the suite SDK-free).
_stub_client = types.ModuleType("edison_client")


class _JobNames:
    LITERATURE = "LITERATURE"
    PRECEDENT = "PRECEDENT"
    MOLECULES = "MOLECULES"
    ANALYSIS = "ANALYSIS"
    DUMMY = "DUMMY"


_stub_client.EdisonClient = object
_stub_client.JobNames = _JobNames
_stub_models = types.ModuleType("edison_client.models")
_stub_models_app = types.ModuleType("edison_client.models.app")
_stub_models_app.TaskRequest = dict
_stub_client.models = _stub_models
sys.modules.setdefault("edison_client", _stub_client)
sys.modules.setdefault("edison_client.models", _stub_models)
sys.modules.setdefault("edison_client.models.app", _stub_models_app)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]
                      / "skills" / "edison-literature" / "scripts"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "_common"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import literature_search as lit  # noqa: E402
from conftest import FakeEdisonClient, FakeResponse  # noqa: E402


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


def test_run_poll_handles_error():
    # empty-queue FakeEdisonClient.get_task raises -> clean error contract, not a traceback
    payload = lit.run_poll(FakeEdisonClient([]), "bad-id")
    assert payload["status"] == "error"
    assert payload["task_id"] == "bad-id"
