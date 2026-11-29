"""STEP 5 tests: skill frontmatter/content rules and consistency between skill rules, data and server.

Frontmatter rules come from docs/spec-notes.md section 6 (Agent Skills spec).
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

import server

SKILLS = Path(__file__).resolve().parent.parent / "skills"
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def frontmatter(path: Path) -> tuple[dict[str, Any], str]:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")  # tolerate CRLF checkouts
    assert text.startswith("---\n"), f"{path} must begin with YAML frontmatter"
    _, fm, body = text.split("---\n", 2)
    return yaml.safe_load(fm), body


@pytest.mark.parametrize("skill", ["olive-fly-treatment", "regional-treatment-calendar"])
def test_frontmatter_rules(skill: str) -> None:
    fm, body = frontmatter(SKILLS / skill / "SKILL.md")
    assert fm["name"] == skill  # folder name == name
    assert NAME_RE.match(fm["name"]) and len(fm["name"]) <= 64
    assert 1 <= len(fm["description"]) <= 1024
    assert all(isinstance(k, str) and isinstance(v, str) for k, v in fm["metadata"].items())
    assert fm["metadata"]["version"] == "1.0.0"
    assert "Illustrative mock values, not official guidance" in body
    assert "## Owner and update process" in body
    assert len(body.splitlines()) < 500


def test_workflow_skill_calls_tools_in_order() -> None:
    _, body = frontmatter(SKILLS / "olive-fly-treatment" / "SKILL.md")
    steps = body.split("## Tools you must call, in this order")[1].split("## Decision rules")[0]
    positions = [steps.index(f"`{t}(") for t in
                 ("get_orchard_profile", "get_pest_trap_counts", "get_weather_forecast", "record_treatment_plan")]
    assert positions == sorted(positions)
    assert "## When NOT to spray" in body


def test_skill_constants_match_server() -> None:
    _, body = frontmatter(SKILLS / "olive-fly-treatment" / "SKILL.md")
    table = (SKILLS / "regional-treatment-calendar" / "calendar-table.md").read_text(encoding="utf-8")
    for product, c in server.PRODUCTS.items():
        row = f"| {product} | {c['max_dose_l_per_ha']} |"
        assert row in body, row
        assert f"| {product} | {c['phi_days']} | {c['max_dose_l_per_ha']} |" in table


def test_calendar_skill_bundles_table() -> None:
    _, body = frontmatter(SKILLS / "regional-treatment-calendar" / "SKILL.md")
    assert "[calendar-table.md](calendar-table.md)" in body
    table = (SKILLS / "regional-treatment-calendar" / "calendar-table.md").read_text(encoding="utf-8")
    assert "Illustrative mock values, not official guidance" in table
    for o in server._read_json(server.DATA_DIR / "orchards.json")["orchards"]:
        assert f"| {o['region']} | {o['variety']} |" in table, (o["region"], o["variety"])


# --- Reference implementation of the skill's decision rules (illustrative) ----------------------
THRESHOLD = {"Chemlali": 10, "Chetoui": 10, "Zarrazi": 10, "Oueslati": 10, "Meski": 3, "Picholine": 3}


def decide(orchard_id: str) -> tuple[str, str | None]:
    o = server.get_orchard_profile(orchard_id)
    traps = server.get_pest_trap_counts(orchard_id)
    window = server.get_weather_forecast(o["region"])["days"][:3]
    if traps["latest"] < THRESHOLD[o["variety"]]:
        return "DO NOT TREAT", None
    if any(d["rain_mm"] >= 5 for d in window):
        return "DELAY", None
    day = next((d["date"] for d in window if d["wind_kmh"] <= 25 and d["rain_mm"] < 1), None)
    if day is None:
        return "DELAY", None
    if date.fromisoformat(day) + timedelta(days=7) > date.fromisoformat(o["planned_harvest_start"]):
        return "BLOCKED BY PHI", day
    return "TREAT", day


@pytest.mark.parametrize("orchard_id,expected", [
    ("ORC-SFX-01", ("TREAT", "2026-10-12")),
    ("ORC-SBZ-02", ("DELAY", None)),
    ("ORC-KRN-03", ("DO NOT TREAT", None)),
    ("ORC-ZAG-04", ("BLOCKED BY PHI", "2026-10-12")),
    ("ORC-BJA-05", ("DO NOT TREAT", None)),
    ("ORC-ZRZ-06", ("TREAT", "2026-10-14")),
    ("ORC-SFX-07", ("TREAT", "2026-10-12")),
])
def test_skill_rules_on_mock_data(monkeypatch: pytest.MonkeyPatch, orchard_id: str, expected: tuple[str, str | None]) -> None:
    monkeypatch.delenv(server.WEATHER_SOURCE_ENV, raising=False)
    assert decide(orchard_id) == expected


def test_server_agrees_with_skill_on_treat_and_phi() -> None:
    server.reset_treatment_log()
    assert server.record_treatment_plan("ORC-SFX-01", "spinosad-bait", 1.0, "2026-10-12")["status"] == "recorded"
    assert server.record_treatment_plan("ORC-ZRZ-06", "spinosad-bait", 1.0, "2026-10-14")["status"] == "recorded"
    with pytest.raises(server.ToolError, match="pre-harvest interval"):
        server.record_treatment_plan("ORC-ZAG-04", "spinosad-bait", 1.0, "2026-10-12")
    server.reset_treatment_log()
