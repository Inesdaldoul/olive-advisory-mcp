"""Docs checks: every relative link in README.md and docs/*.md resolves; the justification covers the plan's points."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")), ROOT / "eval" / "results.md"]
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
