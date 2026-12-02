"""Docs checks: every relative link in README.md and docs/*.md resolves; the justification covers the plan's points."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md", ROOT / "AGENTS.md", *sorted((ROOT / "docs").glob("*.md")), ROOT / "eval" / "results.md",
        ROOT / "demo" / "video-script.md"]
LINK = re.compile(r"\]\(([^)\s]+)\)")


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_relative_links_resolve(doc: Path) -> None:
    broken = []
    for target in LINK.findall(doc.read_text(encoding="utf-8")):
        if re.match(r"^[a-z]+:", target) or target.startswith("#"):
            continue
        if not (doc.parent / target.split("#")[0]).exists():
            broken.append(target)
    assert broken == []


def test_justification_covers_plan_points() -> None:
    text = (ROOT / "docs" / "justification.md").read_text(encoding="utf-8")
    for needle in ("Plain MCP", "Local skills", "RAG", "| Capability | Tool or skill | Why |",
                   "regional olive advisory unit", "metadata.version", "One risk and its safeguard",
                   "digest", "frontmatter", "allowed-tools", "dose", "record_treatment_plan"):
        assert needle in text, needle


def test_readme_is_finished() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "TODO" not in text
    for section in ("## Overview", "## Team", "## AI tools used", "## Install", "## Run", "## skills/list output",
                    "## Version-bump demo", "## Evaluation", "## Security", "## Repo layout", "## Limitations"):
        assert section in text, section


def test_video_script_fits_three_minutes() -> None:
    text = (ROOT / "demo" / "video-script.md").read_text(encoding="utf-8")
    starts = ["0:00", "0:20", "0:50", "1:20", "2:10", "2:40"]
    assert all(f"| {t}-" in text for t in starts) and "-3:00 (20 s)" in text
