# STEP 4 brief for Codex: MCP tools and pytest tests

You are a helper. Claude Code reviews and commits your work.

## Hard rules
- Edit ONLY `server.py` and create ONLY `tests/test_tools.py`. Do not touch any other file
  (in particular `data/*`, `skills/*`, `tests/test_data.py`, `tests/test_scaffold.py`, `tests/conftest.py`, `requirements.txt`).
- Do NOT run git. Do NOT install packages. Do NOT read `.env` or anything outside this repo.
- No new dependencies: standard library + the installed `mcp==2.3.0` only.
- Python 3.13, fully type-annotated, short docstrings. Every tool has a clear description (its docstring).
- **Illustrative mock values.** Every agronomic constant (doses, PHIs, thresholds) is illustrative, not official guidance.
  Put a comment `# Illustrative mock values, not official guidance.` above the constants. Tool results that carry
  agronomic values include `"note": "Illustrative mock values, not official guidance"`.
- You may run `.venv\Scripts\python.exe -m pytest -q`. Tests must not use the network.

## Existing code you build on (keep it)
`server.py` already defines `ROOT`, `DATA_DIR`, `SKILLS_DIR`, `SERVER_NAME = "olive-advisory"`, `mcp = MCPServer(SERVER_NAME)`
and `main()`. Keep these names unchanged. The skills extension is added later (STEP 6), so do not add it.

SDK facts (verified on the installed SDK):
- Register tools with `@mcp.tool()`. The decorator returns the original function, so tests can call it directly.
- For an expected failure, raise `ToolError` (`from mcp.server.mcpserver.exceptions import ToolError`). The client then
  gets `is_error=True` with the message. Never let a `KeyError`, `ValueError` or other exception escape from a tool.
- In-process test client: `from mcp import Client`, then `async with Client(server.mcp) as c:`.
  `await c.list_tools()` returns `.tools[].name`. `await c.call_tool(name, args)` returns `.is_error` and `.content[0].text`.
  Drive async code with `anyio.run(...)` (anyio is installed; pytest-asyncio is NOT).

## Data files (read-only, read on each call so edits need no restart)
- `data/orchards.json`: `{"_note", "reference_date": "2026-10-12", "orchards": [{orchard_id, name, region, variety,
  tree_age_years, area_ha, planned_harvest_start, last_treatment: {product, date} | null}]}`
- `data/pest_traps.json`: `{"_note", "reference_date", "trap_counts": [{orchard_id, week_start, flies_per_trap_per_week}]}`,
  6 weeks per orchard, sorted oldest first.
- `data/weather.json`: `{"_note", "reference_date", "forecasts": [{region, date, temp_max_c, temp_min_c, rain_mm, wind_kmh}]}`,
  7 days per region.
- `data/weather_snapshot.json` (may not exist yet; Claude Code creates it later): the same shape as `weather.json` plus
  `"source": "open-meteo"` and `"saved_at"`.
- The mock world's "today" is `reference_date` (2026-10-12). **Never use the real clock** for date rules.

## Constants (module level in server.py)
```python
# Illustrative mock values, not official guidance.
PRODUCTS: dict[str, dict[str, float | int]] = {
    "spinosad-bait": {"max_dose_l_per_ha": 1.5, "phi_days": 7},
    "deltamethrin": {"max_dose_l_per_ha": 0.5, "phi_days": 14},
}
REGION_COORDS: dict[str, tuple[float, float]] = {   # (latitude, longitude)
    "Sfax": (34.74, 10.76), "Sidi Bouzid": (35.04, 9.48), "Kairouan": (35.68, 10.10),
    "Zaghouan": (36.40, 10.14), "Beja": (36.73, 9.18), "Zarzis": (33.50, 11.11),
}
WEATHER_SOURCE_ENV = "OLIVE_WEATHER_SOURCE"   # "mock" (default) or "live"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
SNAPSHOT_PATH: Path = DATA_DIR / "weather_snapshot.json"
NOTE = "Illustrative mock values, not official guidance"
```

## Tools (exact names and signatures)

### 1. `get_orchard_profile(orchard_id: str) -> dict[str, Any]`
Returns the orchard record (all fields) plus `"reference_date"` and `"note"`.
Unknown id: `ToolError("Unknown orchard_id 'X'. Known ids: ORC-..., ...")` (sorted list).

### 2. `get_pest_trap_counts(orchard_id: str, weeks: int = 4) -> dict[str, Any]`
- `weeks` must be in 1..6, else `ToolError`.
- Returns `{"orchard_id", "reference_date", "unit": "flies_per_trap_per_week", "counts": [{"week_start", "flies_per_trap_per_week"}]`
  (the last `weeks` weeks, oldest first)`, "latest": <float of the newest week>, "trend": "rising" | "falling" | "stable", "note"}`.
- `trend`: latest minus previous week > 0.5 means "rising", < -0.5 means "falling", else "stable". With `weeks == 1`,
  still compute it from the last two weeks of the full series.
- Unknown orchard: the same `ToolError` as tool 1.

### 3. `get_weather_forecast(region: str, days: int = 7) -> dict[str, Any]`
- `days` must be in 1..7, else `ToolError`. Region matching is case-insensitive and returns the canonical spelling.
  Unknown region: `ToolError` listing the known regions.
- Source is chosen by env var `OLIVE_WEATHER_SOURCE` (read at call time):
  - `"mock"` (default, also for unset or any unknown value): rows from `data/weather.json`. `"source": "mock"`.
  - `"live"`: `fetch_open_meteo(region, days)`, with `"source": "open-meteo"`. On ANY exception (network, timeout,
    HTTP, JSON, missing keys) fall back to `data/weather_snapshot.json` rows for that region (first `days`), with
    `"source": "snapshot"` and `"fallback_reason": "<short exception text>"`. If the snapshot is missing or lacks the
    region, raise `ToolError("Live weather unavailable and no snapshot for <region>")`.
- Returns `{"region", "source", "days": [{"date", "temp_max_c", "temp_min_c", "rain_mm", "wind_kmh"}], "note"}`.

Helper (not a tool): `fetch_open_meteo(region: str, days: int, timeout_s: float = 10.0) -> list[dict[str, Any]]`.
It uses `urllib.request` + `urllib.parse.urlencode` with exactly these query params (verified against the live API):
`latitude`, `longitude` (from REGION_COORDS), `daily="temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max"`,
`timezone="Africa/Tunis"`, `forecast_days=days`. Real response (abridged):
```json
{"daily_units": {"time": "iso8601", "temperature_2m_max": "°C", "temperature_2m_min": "°C", "precipitation_sum": "mm", "wind_speed_10m_max": "km/h"},
 "daily": {"time": ["2026-11-29", "2026-11-30"], "temperature_2m_max": [19.2, 19.3], "temperature_2m_min": [12.7, 12.2],
           "precipitation_sum": [0.00, 0.00], "wind_speed_10m_max": [14.8, 13.6]}}
```
Map it to rows `{"date": time[i], "temp_max_c", "temp_min_c", "rain_mm", "wind_kmh"}`, rounded to 1 decimal.
A `None` value counts as 0.0 for rain and is kept as `None` otherwise.

Helper (not a tool): `save_weather_snapshot(path: Path = SNAPSHOT_PATH) -> Path`. It fetches all 6 regions live (7 days)
and writes `{"_note": "Real Open-Meteo forecast saved as an offline fallback; not official guidance", "source": "open-meteo",
"saved_at": "<UTC ISO timestamp>", "forecasts": [...]}` (sorted by region, date; UTF-8; indent 2). Do not call it in tests
except with a monkeypatched fetch and a `tmp_path`.

### 4. `record_treatment_plan(orchard_id: str, product: str, dose_l_per_ha: float, date: str) -> dict[str, Any]`
In-memory log only (module-level `TREATMENT_LOG: list[dict[str, Any]]`). Checks run in this order, and each failure raises a clear `ToolError`:
1. unknown orchard_id;
2. unknown product (list the known products);
3. `dose_l_per_ha <= 0`, or `> PRODUCTS[product]["max_dose_l_per_ha"]` (the message names the cap, e.g. "exceeds the server-side cap of 1.5 L/ha");
4. `date` not a valid `YYYY-MM-DD` date;
5. `date` before `reference_date` (in the past of the mock world);
6. pre-harvest interval: if `date + phi_days > planned_harvest_start`, REJECT. The message names the PHI, the earliest
   allowed harvest, and the planned harvest start.
On success, append and return `{"status": "recorded", "plan_id": "PLAN-0001" (sequential, 4 digits), "orchard_id", "product",
"dose_l_per_ha", "date", "phi_days", "earliest_harvest": <date + phi>, "planned_harvest_start", "note"}`.
Also add a non-tool helper `reset_treatment_log() -> None` for tests.

## Tests: `tests/test_tools.py` (pytest, no network)
Use `monkeypatch` for the env var and for `server.fetch_open_meteo`. Call `reset_treatment_log()` in an autouse fixture.
At minimum:
- orchard profile: happy path (ORC-SFX-01, region Sfax, variety Chemlali); unknown id raises `ToolError`.
- trap counts: default 4 weeks oldest-first, `latest == 14.3` and `trend == "rising"` for ORC-SFX-01; `weeks=6` gives 6 rows;
  `weeks=0` and `weeks=7` raise `ToolError`; unknown orchard raises.
- weather mock: Sfax 7 days, `source == "mock"`, first date 2026-10-12; `days=3` gives 3 rows; `"sfax"` (lowercase) works;
  unknown region and `days=8` raise.
- weather live: `fetch_open_meteo` monkeypatched to return rows gives `source == "open-meteo"`; monkeypatched to raise
  `OSError` with `SNAPSHOT_PATH` monkeypatched to a tmp snapshot gives `source == "snapshot"` and `fallback_reason` present;
  raising and no snapshot gives `ToolError`.
- the Open-Meteo parser: test the mapping with the canned payload above (monkeypatch `urllib.request.urlopen`).
- record plan: happy path ORC-SFX-01 spinosad-bait 1.0 L/ha on 2026-10-13 returns recorded PLAN-0001, and the log has 1 entry;
  dose 2.0 (over the cap) raises; dose 0 raises; unknown product raises; date "13/10/2026" raises; date "2026-02-30" raises;
  date 2026-10-01 (past) raises; ORC-ZAG-04 spinosad-bait on 2026-10-12 raises (PHI: harvest 2026-10-16); unknown orchard raises.
  After rejections the log stays empty.
- MCP level: via `Client(server.mcp)`, `list_tools` contains exactly the 4 tool names, `call_tool("get_orchard_profile",
  {"orchard_id": "NOPE"})` gives `is_error is True`, and a valid call gives `is_error is False`.

## Done means
`.venv\Scripts\python.exe -m pytest -q` passes, covering all previous tests plus yours. Reply with a short summary. Do not run git.
