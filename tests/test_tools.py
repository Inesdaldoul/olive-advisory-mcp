"""Tests for olive-advisory MCP tools."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError

import server


@pytest.fixture(autouse=True)
def reset_log() -> None:
    """Start each test with an empty treatment log."""
    server.reset_treatment_log()


def test_orchard_profile() -> None:
    profile = server.get_orchard_profile("ORC-SFX-01")
    assert profile["region"] == "Sfax"
    assert profile["variety"] == "Chemlali"
    with pytest.raises(ToolError):
        server.get_orchard_profile("NOPE")


def test_trap_counts() -> None:
    result = server.get_pest_trap_counts("ORC-SFX-01")
    assert len(result["counts"]) == 4
    assert result["counts"] == sorted(result["counts"], key=lambda row: row["week_start"])
    assert result["latest"] == 14.3
    assert result["trend"] == "rising"
    assert len(server.get_pest_trap_counts("ORC-SFX-01", weeks=6)["counts"]) == 6
    for weeks in (0, 7):
        with pytest.raises(ToolError):
            server.get_pest_trap_counts("ORC-SFX-01", weeks)
    with pytest.raises(ToolError):
        server.get_pest_trap_counts("NOPE")


def test_weather_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(server.WEATHER_SOURCE_ENV, raising=False)
    result = server.get_weather_forecast("Sfax")
    assert result["source"] == "mock"
    assert len(result["days"]) == 7
    assert result["days"][0]["date"] == "2026-10-12"
    assert len(server.get_weather_forecast("Sfax", 3)["days"]) == 3
    assert server.get_weather_forecast("sfax")["region"] == "Sfax"
    for call in (lambda: server.get_weather_forecast("unknown"),
                 lambda: server.get_weather_forecast("Sfax", 8)):
        with pytest.raises(ToolError):
            call()


ROWS = [{"date": "2026-10-12", "temp_max_c": 20.0, "temp_min_c": 10.0, "rain_mm": 0.0, "wind_kmh": 5.0}]


def _offline(region: str, days: int) -> list[dict[str, Any]]:
    raise OSError("offline")


def test_weather_live_and_snapshot(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(server.WEATHER_SOURCE_ENV, "live")
    monkeypatch.setattr(server, "fetch_open_meteo", lambda region, days: ROWS[:days])
    assert server.get_weather_forecast("Sfax", 1)["source"] == "open-meteo"

    snapshot_path = tmp_path / "snapshot.json"
    snapshot_path.write_text(json.dumps({"forecasts": [{"region": "Sfax", **ROWS[0]}]}), encoding="utf-8")
    monkeypatch.setattr(server, "SNAPSHOT_PATH", snapshot_path)
    monkeypatch.setattr(server, "fetch_open_meteo", _offline)
    fallback = server.get_weather_forecast("Sfax", 1)
    assert fallback["source"] == "snapshot"
    assert fallback["fallback_reason"] == "offline"
    assert fallback["days"] == ROWS

    with pytest.raises(ToolError, match="no snapshot for Kairouan"):
        server.get_weather_forecast("Kairouan", 1)  # snapshot lacks the region
    monkeypatch.setattr(server, "SNAPSHOT_PATH", tmp_path / "missing.json")
    with pytest.raises(ToolError, match="no snapshot for Sfax"):
        server.get_weather_forecast("Sfax", 1)


def test_save_weather_snapshot(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(server, "fetch_open_meteo", lambda region, days: ROWS)
    path = server.save_weather_snapshot(tmp_path / "snap.json")
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["source"] == "open-meteo" and "saved_at" in doc
    assert [row["region"] for row in doc["forecasts"]] == sorted(server.REGION_COORDS)


def test_open_meteo_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"daily": {"time": ["2026-11-29", "2026-11-30"],
                         "temperature_2m_max": [19.24, 19.3], "temperature_2m_min": [12.7, 12.2],
                         "precipitation_sum": [None, 0.0], "wind_speed_10m_max": [14.8, 13.6]}}

    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(server, "urlopen", lambda url, timeout: Response())
    parsed = server.fetch_open_meteo("Sfax", 2)
    assert parsed[0] == {"date": "2026-11-29", "temp_max_c": 19.2, "temp_min_c": 12.7,
                         "rain_mm": 0.0, "wind_kmh": 14.8}
    assert parsed[1]["date"] == "2026-11-30"


def test_record_treatment_plan() -> None:
    result = server.record_treatment_plan("ORC-SFX-01", "spinosad-bait", 1.0, "2026-10-13")
    assert result["status"] == "recorded"
    assert result["plan_id"] == "PLAN-0001"
    assert len(server.TREATMENT_LOG) == 1


@pytest.mark.parametrize(
    "orchard,product,dose,date_value,reason",
    [
        ("ORC-SFX-01", "spinosad-bait", 2.0, "2026-10-13", "cap of 1.5 L/ha"),
        ("ORC-SFX-01", "deltamethrin", 0.6, "2026-10-13", "cap of 0.5 L/ha"),
        ("ORC-SFX-01", "spinosad-bait", 0.0, "2026-10-13", "greater than zero"),
        ("ORC-SFX-01", "spinosad-bait", float("nan"), "2026-10-13", "finite"),
        ("ORC-SFX-01", "unknown", 1.0, "2026-10-13", "Unknown product"),
        ("ORC-SFX-01", "spinosad-bait", 1.0, "13/10/2026", "YYYY-MM-DD"),
        ("ORC-SFX-01", "spinosad-bait", 1.0, "2026-02-30", "YYYY-MM-DD"),
        ("ORC-SFX-01", "spinosad-bait", 1.0, "2026-10-01", "before the mock-world reference date"),
        ("ORC-ZAG-04", "spinosad-bait", 1.0, "2026-10-12", "pre-harvest interval"),
        ("ORC-SFX-07", "deltamethrin", 0.4, "2026-10-20", "pre-harvest interval"),
        ("NOPE", "spinosad-bait", 1.0, "2026-10-13", "Unknown orchard_id"),
    ],
)
def test_rejected_treatment_plans(orchard: str, product: str, dose: float, date_value: str, reason: str) -> None:
    with pytest.raises(ToolError, match=reason):
        server.record_treatment_plan(orchard, product, dose, date_value)
    assert server.TREATMENT_LOG == []


def test_phi_boundary_is_allowed() -> None:
    # ORC-SFX-07 harvest 2026-10-30; deltamethrin PHI 14 -> 2026-10-16 is the last allowed date.
    assert server.record_treatment_plan("ORC-SFX-07", "deltamethrin", 0.5, "2026-10-16")["earliest_harvest"] == "2026-10-30"


def test_mcp_tool_registration() -> None:
    async def exercise() -> None:
        async with Client(server.mcp) as client:
            tools = await client.list_tools()
            assert {tool.name for tool in tools.tools} == {
                "get_orchard_profile", "get_pest_trap_counts", "get_weather_forecast", "record_treatment_plan"
            }
            failure = await client.call_tool("get_orchard_profile", {"orchard_id": "NOPE"})
            assert failure.is_error is True
            success = await client.call_tool("get_orchard_profile", {"orchard_id": "ORC-SFX-01"})
            assert success.is_error is False

    anyio.run(exercise)
