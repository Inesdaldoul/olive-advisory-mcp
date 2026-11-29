"""Olive-advisory MCP server (Skills over MCP, SEP-2640 pilot) and its illustrative mock-data tools.

Spec facts: see docs/spec-notes.md. All agronomic values are illustrative mock values, not official guidance.
"""

from __future__ import annotations

import json
import math
import os
from datetime import date as Date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

ROOT: Path = Path(__file__).resolve().parent
DATA_DIR: Path = ROOT / "data"
SKILLS_DIR: Path = ROOT / "skills"
SERVER_NAME: str = "olive-advisory"
mcp = MCPServer(SERVER_NAME)

# Illustrative mock values, not official guidance.
PRODUCTS: dict[str, dict[str, float | int]] = {
    "spinosad-bait": {"max_dose_l_per_ha": 1.5, "phi_days": 7},
    "deltamethrin": {"max_dose_l_per_ha": 0.5, "phi_days": 14},
}
REGION_COORDS: dict[str, tuple[float, float]] = {
    "Sfax": (34.74, 10.76), "Sidi Bouzid": (35.04, 9.48), "Kairouan": (35.68, 10.10),
    "Zaghouan": (36.40, 10.14), "Beja": (36.73, 9.18), "Zarzis": (33.50, 11.11),
}
WEATHER_SOURCE_ENV: str = "OLIVE_WEATHER_SOURCE"
OPEN_METEO_URL: str = "https://api.open-meteo.com/v1/forecast"
SNAPSHOT_PATH: Path = DATA_DIR / "weather_snapshot.json"
NOTE: str = "Illustrative mock values, not official guidance"
TREATMENT_LOG: list[dict[str, Any]] = []


def _read_json(path: Path) -> dict[str, Any]:
    """Read a JSON data file."""
    with path.open(encoding="utf-8") as handle:
        value: dict[str, Any] = json.load(handle)
    return value


def _orchard(orchard_id: str) -> tuple[dict[str, Any], str]:
    data = _read_json(DATA_DIR / "orchards.json")
    orchards = data["orchards"]
    for orchard in orchards:
        if orchard["orchard_id"] == orchard_id:
            return orchard, data["reference_date"]
    known = ", ".join(sorted(item["orchard_id"] for item in orchards))
    raise ToolError(f"Unknown orchard_id '{orchard_id}'. Known ids: {known}")


@mcp.tool()
def get_orchard_profile(orchard_id: str) -> dict[str, Any]:
    """Get an olive orchard's profile: name, region, variety, tree age, area (ha), planned harvest start
    and last treatment. Also returns reference_date, the mock world's 'today' (YYYY-MM-DD) for all date rules.
    orchard_id example: 'ORC-SFX-01'. Illustrative mock data."""
    orchard, reference_date = _orchard(orchard_id)
    return {**orchard, "reference_date": reference_date, "note": NOTE}


@mcp.tool()
def get_pest_trap_counts(orchard_id: str, weeks: int = 4) -> dict[str, Any]:
    """Get weekly olive fruit fly trap counts (flies per trap per week) for an orchard, oldest week first.
    weeks: how many recent weeks to return (1-6, default 4). Also returns 'latest' (newest week's count)
    and 'trend' (rising/falling/stable vs the previous week). Illustrative mock data."""
    if weeks < 1 or weeks > 6:
        raise ToolError("weeks must be in the range 1..6")
    _, reference_date = _orchard(orchard_id)
    data = _read_json(DATA_DIR / "pest_traps.json")
    rows = [row for row in data["trap_counts"] if row["orchard_id"] == orchard_id]
    if not rows:
        raise ToolError(f"Unknown orchard_id '{orchard_id}'. Known ids: " + ", ".join(
            sorted(item["orchard_id"] for item in _read_json(DATA_DIR / "orchards.json")["orchards"])
        ))
    difference = rows[-1]["flies_per_trap_per_week"] - rows[-2]["flies_per_trap_per_week"]
    trend = "rising" if difference > 0.5 else "falling" if difference < -0.5 else "stable"
    counts = [{"week_start": row["week_start"],
               "flies_per_trap_per_week": row["flies_per_trap_per_week"]} for row in rows[-weeks:]]
    return {"orchard_id": orchard_id, "reference_date": reference_date,
            "unit": "flies_per_trap_per_week", "counts": counts,
            "latest": float(rows[-1]["flies_per_trap_per_week"]), "trend": trend, "note": NOTE}


def fetch_open_meteo(region: str, days: int, timeout_s: float = 10.0) -> list[dict[str, Any]]:
    """Fetch and normalize a daily Open-Meteo forecast."""
    latitude, longitude = REGION_COORDS[region]
    params = {"latitude": latitude, "longitude": longitude,
              "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
              "timezone": "Africa/Tunis", "forecast_days": days}
    request_url = f"{OPEN_METEO_URL}?{urlencode(params)}"
    with urlopen(request_url, timeout=timeout_s) as response:
        payload = json.loads(response.read().decode("utf-8"))
    daily = payload["daily"]
    result: list[dict[str, Any]] = []
    for index, day in enumerate(daily["time"]):
        rain = daily["precipitation_sum"][index]
        values = (daily["temperature_2m_max"][index], daily["temperature_2m_min"][index], rain,
                  daily["wind_speed_10m_max"][index])
        normalized = [None if value is None else round(float(value), 1) for value in values]
        result.append({"date": day, "temp_max_c": normalized[0], "temp_min_c": normalized[1],
                       "rain_mm": 0.0 if rain is None else normalized[2], "wind_kmh": normalized[3]})
    return result


@mcp.tool()
def get_weather_forecast(region: str, days: int = 7) -> dict[str, Any]:
    """Get the daily weather forecast for a Tunisian olive region, starting today: max/min temperature (C),
    rain (mm) and max wind (km/h) per day. region: one of Sfax, Sidi Bouzid, Kairouan, Zaghouan, Beja, Zarzis.
    days: 1-7 (default 7). 'source' says where the data came from: mock (default), open-meteo (live, when
    OLIVE_WEATHER_SOURCE=live) or snapshot (saved fallback when the live API is unreachable)."""
    if days < 1 or days > 7:
        raise ToolError("days must be in the range 1..7")
    canonical = next((name for name in REGION_COORDS if name.casefold() == region.casefold()), None)
    if canonical is None:
        raise ToolError(f"Unknown region '{region}'. Known regions: " + ", ".join(sorted(REGION_COORDS)))
    source = os.getenv(WEATHER_SOURCE_ENV, "mock").casefold()
    if source == "live":
        try:
            forecast = fetch_open_meteo(canonical, days)
            return {"region": canonical, "source": "open-meteo", "days": forecast, "note": NOTE}
        except Exception as exc:
            try:
                snapshot = _read_json(SNAPSHOT_PATH)
                rows = [row for row in snapshot["forecasts"] if row["region"].casefold() == canonical.casefold()]
                if not rows:
                    raise KeyError(canonical)
            except Exception as snapshot_exc:
                raise ToolError(f"Live weather unavailable and no snapshot for {canonical}") from snapshot_exc
            return {"region": canonical, "source": "snapshot",
                    "days": [{key: row[key] for key in ("date", "temp_max_c", "temp_min_c", "rain_mm", "wind_kmh")}
                             for row in rows[:days]], "note": NOTE,
                    "fallback_reason": str(exc)[:200]}
    data = _read_json(DATA_DIR / "weather.json")
    rows = [row for row in data["forecasts"] if row["region"].casefold() == canonical.casefold()]
    return {"region": canonical, "source": "mock",
            "days": [{key: row[key] for key in ("date", "temp_max_c", "temp_min_c", "rain_mm", "wind_kmh")}
                     for row in rows[:days]], "note": NOTE}


def save_weather_snapshot(path: Path = SNAPSHOT_PATH) -> Path:
    """Fetch all regions and save a dated offline fallback snapshot."""
    forecasts: list[dict[str, Any]] = []
    for region in sorted(REGION_COORDS):
        forecasts.extend({"region": region, **row} for row in fetch_open_meteo(region, 7))
    forecasts.sort(key=lambda row: (row["region"], row["date"]))
    payload = {"_note": "Real Open-Meteo forecast saved as an offline fallback; not official guidance",
               "source": "open-meteo", "saved_at": datetime.now(timezone.utc).isoformat(),
               "forecasts": forecasts}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


@mcp.tool()
def record_treatment_plan(orchard_id: str, product: str, dose_l_per_ha: float, date: str) -> dict[str, Any]:
    """Record a planned olive fly treatment (in-memory log). Only call this once a treatment is justified.
    product: 'spinosad-bait' (max 1.5 L/ha, pre-harvest interval 7 days) or 'deltamethrin' (max 0.5 L/ha,
    PHI 14 days). dose_l_per_ha: litres per hectare. date: planned spray date, YYYY-MM-DD.
    The server REJECTS: unknown orchard or product, a dose above the product's cap, a date before the
    mock-world reference date, and any date where date + PHI falls after the planned harvest start.
    Illustrative mock values, not official guidance."""
    orchard, reference_date = _orchard(orchard_id)
    if product not in PRODUCTS:
        raise ToolError(f"Unknown product '{product}'. Known products: " + ", ".join(sorted(PRODUCTS)))
    cap = float(PRODUCTS[product]["max_dose_l_per_ha"])
    if not math.isfinite(dose_l_per_ha):
        raise ToolError("dose_l_per_ha must be a finite number")
    if dose_l_per_ha <= 0 or dose_l_per_ha > cap:
        if dose_l_per_ha > cap:
            raise ToolError(f"Dose exceeds the server-side cap of {cap} L/ha")
        raise ToolError("dose_l_per_ha must be greater than zero")
    try:
        treatment_date = datetime.strptime(date, "%Y-%m-%d").date()
        if treatment_date.isoformat() != date:
            raise ValueError(date)
    except (ValueError, TypeError) as exc:
        raise ToolError("date must be a valid YYYY-MM-DD date") from exc
    reference = Date.fromisoformat(reference_date)
    if treatment_date < reference:
        raise ToolError("date cannot be before the mock-world reference date " + reference_date)
    phi = int(PRODUCTS[product]["phi_days"])
    earliest = treatment_date + timedelta(days=phi)
    planned_harvest = Date.fromisoformat(orchard["planned_harvest_start"])
    if earliest > planned_harvest:
        raise ToolError(f"Rejected: inside the pre-harvest interval (PHI) of {phi} days for {product}. "
                        f"Spraying on {treatment_date.isoformat()} allows harvest only from {earliest.isoformat()}, "
                        f"but harvest is planned to start {planned_harvest.isoformat()}.")
    plan = {"status": "recorded", "plan_id": f"PLAN-{len(TREATMENT_LOG) + 1:04d}",
            "orchard_id": orchard_id, "product": product, "dose_l_per_ha": dose_l_per_ha,
            "date": date, "phi_days": phi, "earliest_harvest": earliest.isoformat(),
            "planned_harvest_start": orchard["planned_harvest_start"], "note": NOTE}
    TREATMENT_LOG.append(plan)
    return plan


def reset_treatment_log() -> None:
    """Clear the in-memory treatment log."""
    TREATMENT_LOG.clear()


def main() -> None:
    """Run the server over stdio."""
    mcp.run("stdio")


if __name__ == "__main__":
    main()
