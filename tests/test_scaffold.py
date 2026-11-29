"""STEP 2 smoke tests: layout exists, deps import, data files carry the illustrative note."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_PATHS = [
    "server.py",
    "client.py",
    "data/orchards.json",
    "data/pest_traps.json",
    "data/weather.json",
    "skills/olive-fly-treatment/SKILL.md",
    "skills/regional-treatment-calendar/SKILL.md",
    "skills/regional-treatment-calendar/calendar-table.md",
    "eval",
    "tests",
    "docs",
    "demo",
    "delegation",
    "report",
    "README.md",
    "requirements.txt",
    "AGENTS.md",
    "CLAUDE.md",
    ".gitignore",
    ".env.example",
]


@pytest.mark.parametrize("rel", REQUIRED_PATHS)
def test_path_exists(rel: str) -> None:
    assert (ROOT / rel).exists(), rel


def test_claude_md_points_to_agents() -> None:
    assert (ROOT / "CLAUDE.md").read_text(encoding="utf-8").strip() == "See AGENTS.md"


def test_gitignore_covers_secrets_and_venv() -> None:
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for entry in (".env", ".venv/", "__pycache__/"):
        assert entry in lines


def test_env_example_has_placeholder_only() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "GEMINI_API_KEY=\n" in text or text.rstrip().endswith("GEMINI_API_KEY=")


@pytest.mark.parametrize("name", ["orchards", "pest_traps", "weather"])
def test_data_files_have_note(name: str) -> None:
    doc = json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))
    assert doc["_note"] == "Illustrative mock data, not official guidance"


def test_server_imports() -> None:
    import server

    assert server.SERVER_NAME == "olive-advisory"
