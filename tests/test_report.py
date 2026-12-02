"""STEP 11 tests: report/report.pdf has 3-5 pages, every section the plan asks for, and the eval numbers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "report" / "report.pdf"
pdfium = pytest.importorskip("pypdfium2", reason="report deps not installed (requirements-report.txt)")


def pdf_text() -> tuple[int, str]:
    doc = pdfium.PdfDocument(str(PDF))
    try:
        return len(doc), "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
    finally:
        doc.close()


@pytest.mark.skipif(not PDF.exists(), reason="report not built yet")
def test_report_pages_sections_and_numbers() -> None:
    pages, text = pdf_text()
    assert 3 <= pages <= 5
    flat = " ".join(text.split())
    for section in ("1. Need", "2. Justification", "3. Pilot", "4. Evaluation", "5. Limitations",
                    "6. Team members", "7. AI tools used", "Figure 1", "Figure 2", "illustrative mock values"):
        assert section in flat, section
    for tool in ("Claude Code", "Codex", "Antigravity", "claude-sonnet-5-5"):
        assert tool in flat, tool
    summary = json.loads((ROOT / "eval" / "results" / "summary.json").read_text(encoding="utf-8"))
    for cond in summary["conditions"].values():
        assert f"{cond['pass_rate'] * 100:.0f}%" in flat
        assert f"{cond['mean_steps']:.1f}" in flat
