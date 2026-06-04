"""Unit tests for skills/_common/env_loader.py. No platform access."""
import sys
import pathlib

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
