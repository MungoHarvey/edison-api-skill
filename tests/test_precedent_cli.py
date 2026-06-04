"""Unit tests for precedent_search.py contract helpers + dedup. No platform access."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]
                      / "skills" / "edison-precedent" / "scripts"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "skills" / "_common"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import precedent_search as pre
from conftest import FakeEdisonClient, FakeResponse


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
