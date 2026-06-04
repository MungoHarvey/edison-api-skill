"""Unit tests for precedent_search.py contract helpers + dedup. No platform access."""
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
                      / "skills" / "edison-precedent" / "scripts"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "_common"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import precedent_search as pre  # noqa: E402
from conftest import FakeEdisonClient, FakeResponse  # noqa: E402


def test_run_submit_skill_is_precedent():
    payload = pre.run_submit(FakeEdisonClient([]), "Has anyone X?")
    assert payload["skill"] == "precedent"
    assert payload["status"] == "submitted"
    assert payload["expected_seconds"] == 800


def test_run_poll_running():
    client = FakeEdisonClient([FakeResponse(status="queued", answer="")])
    assert pre.run_poll(client, "t")["status"] == "running"


def test_render_dedupes_yes_prefix():
    body = "Yes. ## Answer\n\nYes. Multiple studies ..."
    out = pre.dedupe_verdict(body)
    assert out.count("Yes.") == 1
    assert "## Answer" in out


def test_dedupe_noop_without_pattern():
    body = "No clear precedent found."
    assert pre.dedupe_verdict(body) == body


def test_run_poll_handles_error():
    payload = pre.run_poll(FakeEdisonClient([]), "bad-id")
    assert payload["status"] == "error"
    assert payload["task_id"] == "bad-id"
