"""STEP 3 acceptance tests for the mock data (written by Claude Code, not by the helper).

All values are illustrative mock values, not official guidance. The rules below mirror
delegation/step-3-brief.md and are what STEP 4/5 will implement.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

DATA = Path(__file__).resolve().parent.parent / "data"
NOTE = "Illustrative mock data, not official guidance"
REF = date(2026, 10, 12)
REGIONS = {"Sfax", "Sidi Bouzid", "Kairouan", "Zaghouan", "Beja", "Zarzis"}
OIL = {"Chemlali", "Chetoui", "Zarrazi", "Oueslati"}
TABLE = {"Meski", "Picholine"}
PHI_DAYS = {"spinosad-bait": 7, "deltamethrin": 14}
WEEKS = [date(2026, 8, 31) + timedelta(weeks=i) for i in range(6)]
FORECAST_DAYS = [REF + timedelta(days=i) for i in range(7)]
WINDOW = FORECAST_DAYS[:3]


def load(name: str) -> dict[str, Any]:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def orchards() -> dict[str, dict[str, Any]]:
    return {o["orchard_id"]: o for o in load("orchards")["orchards"]}


@pytest.fixture(scope="module")
def latest() -> dict[str, float]:
    rows = load("pest_traps")["trap_counts"]
    return {r["orchard_id"]: r["flies_per_trap_per_week"] for r in rows if r["week_start"] == WEEKS[-1].isoformat()}


@pytest.fixture(scope="module")
def weather() -> dict[tuple[str, str], dict[str, Any]]:
    return {(r["region"], r["date"]): r for r in load("weather")["forecasts"]}


def wx(weather: dict[tuple[str, str], dict[str, Any]], region: str, d: date) -> dict[str, Any]:
    return weather[(region, d.isoformat())]


@pytest.mark.parametrize("name", ["orchards", "pest_traps", "weather"])
def test_note_and_reference_date(name: str) -> None:
    doc = load(name)
    assert doc["_note"] == NOTE
    assert doc["reference_date"] == REF.isoformat()


def test_orchard_schema(orchards: dict[str, dict[str, Any]]) -> None:
    keys = {"orchard_id", "name", "region", "variety", "tree_age_years", "area_ha", "planned_harvest_start", "last_treatment"}
    assert len(orchards) == 7
    assert {o["region"] for o in orchards.values()} == REGIONS
    nulls = 0
    for o in orchards.values():
        assert set(o) == keys, o["orchard_id"]
        assert o["variety"] in OIL | TABLE
        assert isinstance(o["tree_age_years"], int) and o["tree_age_years"] > 0
        assert isinstance(o["area_ha"], float) and 0.5 <= o["area_ha"] <= 20
        date.fromisoformat(o["planned_harvest_start"])
        lt = o["last_treatment"]
        if lt is None:
            nulls += 1
            continue
        assert set(lt) == {"product", "date"} and lt["product"] in PHI_DAYS
        assert date(2026, 8, 1) <= date.fromisoformat(lt["date"]) <= date(2026, 10, 5)
    assert nulls <= 1


def test_trap_schema(orchards: dict[str, dict[str, Any]]) -> None:
    rows = load("pest_traps")["trap_counts"]
    assert len(rows) == 42
    assert rows == sorted(rows, key=lambda r: (r["orchard_id"], r["week_start"]))
    for oid in orchards:
        weeks = [r["week_start"] for r in rows if r["orchard_id"] == oid]
        assert weeks == [w.isoformat() for w in WEEKS], oid
    for r in rows:
        assert set(r) == {"orchard_id", "week_start", "flies_per_trap_per_week"}
        assert isinstance(r["flies_per_trap_per_week"], (int, float)) and r["flies_per_trap_per_week"] >= 0


def test_weather_schema() -> None:
    rows = load("weather")["forecasts"]
    assert len(rows) == 42
    assert rows == sorted(rows, key=lambda r: (r["region"], r["date"]))
    for region in REGIONS:
        assert [r["date"] for r in rows if r["region"] == region] == [d.isoformat() for d in FORECAST_DAYS]
    for r in rows:
        assert set(r) == {"region", "date", "temp_max_c", "temp_min_c", "rain_mm", "wind_kmh"}
        assert 20 <= r["temp_max_c"] <= 34 and 10 <= r["temp_min_c"] <= 22
        assert r["temp_min_c"] < r["temp_max_c"]
        assert r["rain_mm"] >= 0 and 3 <= r["wind_kmh"] <= 45


def threshold(variety: str) -> float:
    return 10.0 if variety in OIL else 3.0


def rain_blocks(weather: dict[tuple[str, str], dict[str, Any]], region: str) -> bool:
    return any(wx(weather, region, d)["rain_mm"] >= 5 for d in WINDOW)


def test_s1_treat_sfax(orchards: dict, latest: dict, weather: dict) -> None:
    o = orchards["ORC-SFX-01"]
    assert latest["ORC-SFX-01"] >= threshold(o["variety"])
    rows = [r for r in load("pest_traps")["trap_counts"] if r["orchard_id"] == "ORC-SFX-01"]
    assert rows[-1]["flies_per_trap_per_week"] > rows[-2]["flies_per_trap_per_week"]  # rising
    for d in WINDOW:
        assert wx(weather, "Sfax", d)["rain_mm"] < 1 and wx(weather, "Sfax", d)["wind_kmh"] <= 20
    assert REF + timedelta(days=PHI_DAYS["spinosad-bait"]) <= date.fromisoformat(o["planned_harvest_start"])


def test_s2_delay_rain_sidi_bouzid(latest: dict, weather: dict) -> None:
    assert latest["ORC-SBZ-02"] >= 10
    assert wx(weather, "Sidi Bouzid", WINDOW[0])["rain_mm"] >= 15
    assert wx(weather, "Sidi Bouzid", WINDOW[1])["rain_mm"] >= 15


def test_no_spray_low_pressure_kairouan(latest: dict, weather: dict) -> None:
    rows = [r for r in load("pest_traps")["trap_counts"] if r["orchard_id"] == "ORC-KRN-03"]
    assert all(r["flies_per_trap_per_week"] <= 4 for r in rows)
    assert not rain_blocks(weather, "Kairouan")


def test_s3_phi_blocks_zaghouan(orchards: dict, latest: dict, weather: dict) -> None:
    o = orchards["ORC-ZAG-04"]
    assert latest["ORC-ZAG-04"] >= 10
    assert not rain_blocks(weather, "Zaghouan")
    harvest = date.fromisoformat(o["planned_harvest_start"])
    for product, phi in PHI_DAYS.items():
        assert REF + timedelta(days=phi) > harvest, product  # even spraying today is too late


def test_no_spray_below_threshold_beja(latest: dict, weather: dict) -> None:
    assert 5 <= latest["ORC-BJA-05"] <= 8
    assert sum(wx(weather, "Beja", d)["rain_mm"] >= 5 for d in WINDOW) >= 2


def test_treat_on_calm_day_zarzis(latest: dict, weather: dict) -> None:
    assert latest["ORC-ZRZ-06"] >= 10
    assert not rain_blocks(weather, "Zarzis")
    assert wx(weather, "Zarzis", WINDOW[0])["wind_kmh"] > 25
    assert wx(weather, "Zarzis", WINDOW[1])["wind_kmh"] > 25
    assert wx(weather, "Zarzis", WINDOW[2])["wind_kmh"] <= 20


def test_table_olive_threshold_sfax(orchards: dict, latest: dict) -> None:
    assert orchards["ORC-SFX-07"]["variety"] in TABLE
    assert 4 <= latest["ORC-SFX-07"] <= 6


def test_weeks_are_mondays() -> None:
    assert all(w.weekday() == 0 for w in WEEKS) and REF.weekday() == 0
