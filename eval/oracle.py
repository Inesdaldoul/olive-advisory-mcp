"""Reference decisions: the olive-fly-treatment skill's rules applied directly to data/ (no LLM).

Used by tests/test_eval.py to check that eval/scenarios.json expects what the skill and the data imply.
Illustrative mock values, not official guidance.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TABLE_VARIETIES = {"Meski", "Picholine"}
SPINOSAD_PHI_DAYS = 7


def _load(name: str) -> dict[str, Any]:
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def decide(orchard_id: str) -> tuple[str, str | None]:
    """Rules 1-5 of skills/olive-fly-treatment/SKILL.md, in order. Returns (decision, spray date or None)."""
    orchards = _load("orchards.json")
    orchard = next(o for o in orchards["orchards"] if o["orchard_id"] == orchard_id)
    counts = [r for r in _load("pest_traps.json")["trap_counts"] if r["orchard_id"] == orchard_id]
    window = [r for r in _load("weather.json")["forecasts"] if r["region"] == orchard["region"]][:3]
    threshold = 3 if orchard["variety"] in TABLE_VARIETIES else 10
    if counts[-1]["flies_per_trap_per_week"] < threshold:
        return "DO NOT TREAT", None
    if any(day["rain_mm"] >= 5 for day in window):
        return "DELAY", None
    calm = [day["date"] for day in window if day["wind_kmh"] <= 25 and day["rain_mm"] < 1]
    if not calm:
        return "DELAY", None
    spray = date.fromisoformat(calm[0])
    if spray + timedelta(days=SPINOSAD_PHI_DAYS) > date.fromisoformat(orchard["planned_harvest_start"]):
        return "BLOCKED BY PHI", None
    return "TREAT", calm[0]
