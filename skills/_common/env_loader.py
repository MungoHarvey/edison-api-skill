"""Shared .env discovery + load for Edison skill scripts. Replaces the 12-line
walk-up duplicated across every script (TODOS.md: 'DRY: extract shared .env preamble').

Usage (each script, before reading os.getenv):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "_common"))
    from env_loader import load_env
    load_env(__file__)
"""
import os
import pathlib


def find_env_file(start, levels: int = 8):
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
