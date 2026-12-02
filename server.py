"""Olive-advisory MCP server (Skills over MCP, SEP-2640 pilot) and its illustrative mock-data tools.

Spec facts: see docs/spec-notes.md. All agronomic values are illustrative mock values, not official guidance.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
from collections.abc import Sequence
from datetime import date as Date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode
from urllib.request import urlopen

import yaml
from mcp.server.extension import Extension, MethodBinding
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from mcp.shared.exceptions import MCPError
from mcp_types import CacheableResult, PaginatedResult, RequestParams
from mcp_types.jsonrpc import INTERNAL_ERROR, INVALID_PARAMS
from pydantic import BaseModel

ROOT: Path = Path(__file__).resolve().parent
DATA_DIR: Path = ROOT / "data"
SKILLS_DIR_ENV: str = "OLIVE_SKILLS_DIR"  # opt-in: serve another skills folder (used by the version-bump demo)
SKILLS_DIR: Path = Path(os.environ[SKILLS_DIR_ENV]).resolve() if os.getenv(SKILLS_DIR_ENV) else ROOT / "skills"
SERVER_NAME: str = "olive-advisory"

# ---------------------------------------------------------------------------------------------
# Skills extension (SEP-2640, io.modelcontextprotocol/skills). Every rule cited here is in
# docs/spec-notes.md. Skills are read from disk on EVERY request, so edits (e.g. a
# metadata.version bump) are served without a restart.
# ---------------------------------------------------------------------------------------------
SKILLS_EXTENSION_ID: str = "io.modelcontextprotocol/skills"
SKILL_NAMESPACE: str = "olive-advisory"  # first <skill-path> segment (URI authority), not a skill
SKILL_URI_PREFIX: str = f"skill://{SKILL_NAMESPACE}/"
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_SKILL_FILES: int = 512
MAX_SKILL_BYTES: int = 16 * 1024 * 1024


TRACE_ENV: str = "OLIVE_TRACE_FILE"  # opt-in: append one line per skills request (host-test evidence)


def trace(event: str) -> None:
    """If OLIVE_TRACE_FILE is set, append '<UTC time> <event>' to it. Never raises."""
    path = os.getenv(TRACE_ENV)
    if path:
        try:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {event}\n")
        except OSError:
            pass


class SkillValidationError(Exception):
    """A skill directory violates the Agent Skills / SEP-2640 rules."""


class SkillResource(BaseModel):
    """One manifest entry: a file of the skill with its digest and byte size."""

    uri: str
    digest: str
    size: int


class Skill(BaseModel):
    """A skills/list entry: SKILL.md URI, verbatim frontmatter, complete resource manifest."""

    uri: str
    frontmatter: dict[str, Any]
    resources: list[SkillResource]


class ListSkillsParams(RequestParams):
    cursor: str | None = None


class ListSkillsResult(PaginatedResult, CacheableResult):
    result_type: Literal["complete"] = "complete"
    skills: list[Skill]


class GetSkillParams(RequestParams):
    uri: str


class GetSkillResult(CacheableResult):
    result_type: Literal["complete"] = "complete"
    skill: Skill


def skill_uri(name: str, file_path: str = "SKILL.md") -> str:
    """skill://olive-advisory/<name>/<file-path>"""
    return f"{SKILL_URI_PREFIX}{name}/{file_path}"


def sha256_digest(data: bytes) -> str:
    """Digest format from the spec: 'sha256:' + 64 lowercase hex chars over the raw bytes."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def parse_frontmatter(raw: bytes) -> dict[str, Any]:
    """Parse the YAML frontmatter at the top of a SKILL.md (CRLF tolerated)."""
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if not text.startswith("---\n"):
        raise SkillValidationError("SKILL.md must begin with YAML frontmatter ('---')")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise SkillValidationError("SKILL.md frontmatter is not closed with '---'")
    try:
        if any(isinstance(event, yaml.AliasEvent) for event in yaml.parse(text[4:end], Loader=yaml.SafeLoader)):
            raise SkillValidationError("YAML aliases are not allowed in frontmatter")  # no alias-expansion bombs
        data = yaml.safe_load(text[4:end])
    except yaml.YAMLError as exc:
        raise SkillValidationError(f"invalid YAML frontmatter: {exc}") from exc
    if not isinstance(data, dict):
        raise SkillValidationError("frontmatter must be a YAML mapping")
    return data


def validate_frontmatter(folder_name: str, fm: dict[str, Any]) -> None:
    """Agent Skills rules (spec-notes section 6) plus this project's metadata.version requirement."""
    name = fm.get("name")
    if name != folder_name:
        raise SkillValidationError(f"frontmatter name {name!r} must equal folder name {folder_name!r}")
    if not isinstance(name, str) or len(name) > 64 or not SKILL_NAME_RE.match(name):
        raise SkillValidationError(f"invalid skill name {name!r} (a-z, 0-9, single hyphens, <= 64 chars)")
    desc = fm.get("description")
    if not isinstance(desc, str) or not 1 <= len(desc) <= 1024:
        raise SkillValidationError(f"{name}: description must be a 1-1024 character string")
    metadata = fm.get("metadata", {})
    if not isinstance(metadata, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in metadata.items()):
        raise SkillValidationError(f"{name}: metadata must map strings to strings (quote versions: \"1.0.0\")")
    if "version" not in metadata:
        raise SkillValidationError(f"{name}: metadata.version is required in this project")
    try:
        json.dumps(fm)
    except TypeError as exc:
        raise SkillValidationError(f"{name}: frontmatter must be JSON-representable: {exc}") from exc


def _is_link(path: Path) -> bool:
    """Symbolic link, or a Windows directory junction (not reported by is_symlink())."""
    return path.is_symlink() or path.is_junction()


def load_skill(skill_dir: Path) -> Skill:
    """Build the skills/list entry for one skill directory, reading every file from disk now."""
    if _is_link(skill_dir) or not skill_dir.resolve().is_relative_to(skill_dir.parent.resolve()):
        raise SkillValidationError(f"{skill_dir.name}: a skill folder must not be a symbolic link or junction")
    root = skill_dir.resolve()
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        raise SkillValidationError(f"{skill_dir.name}: missing SKILL.md")
    entries = [p for p in skill_dir.rglob("*")
               if not any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(skill_dir).parts)]
    for path in entries:  # never list (and so never serve) a file that lives outside the skill folder
        if _is_link(path) or not path.resolve().is_relative_to(root):
            raise SkillValidationError(f"{skill_dir.name}: link not allowed: {path.relative_to(skill_dir)}")
    files = sorted(p for p in entries if p.is_file())
    nested = [p.relative_to(skill_dir).as_posix() for p in files if p.parent != skill_dir]
    if nested:  # the skill://<ns>/{skill}/{file} template serves one path segment, so every listed URI stays readable
        raise SkillValidationError(f"{skill_dir.name}: files must sit at the skill root (found {nested[0]})")
    if len(files) > MAX_SKILL_FILES:
        raise SkillValidationError(f"{skill_dir.name}: more than {MAX_SKILL_FILES} files")
    if sum(p.stat().st_size for p in files) > MAX_SKILL_BYTES:  # checked before anything is read
        raise SkillValidationError(f"{skill_dir.name}: more than {MAX_SKILL_BYTES} bytes")
    fm = parse_frontmatter(skill_md.read_bytes())
    validate_frontmatter(skill_dir.name, fm)
    resources: list[SkillResource] = []
    for path in files:
        data = path.read_bytes()
        resources.append(SkillResource(uri=skill_uri(skill_dir.name, path.relative_to(skill_dir).as_posix()),
                                       digest=sha256_digest(data), size=len(data)))
    resources.sort(key=lambda r: (r.uri != skill_uri(skill_dir.name), r.uri))  # SKILL.md first
    return Skill(uri=skill_uri(skill_dir.name), frontmatter=fm, resources=resources)


def discover_skills(skills_dir: Path | None = None) -> list[Skill]:
    """Load and validate every skill folder (a folder containing files) under skills_dir."""
    root = skills_dir if skills_dir is not None else SKILLS_DIR
    dirs = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))
    return [load_skill(d) for d in dirs]


def validate_skills_on_startup(skills_dir: Path | None = None) -> list[Skill]:
    """Fail loudly (exit code 2, message on stderr) if any skill is invalid."""
    try:
        return discover_skills(skills_dir)
    except SkillValidationError as exc:
        print(f"[olive-advisory] FATAL skill validation error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


def _skills_or_internal_error() -> list[Skill]:
    try:
        return discover_skills()
    except SkillValidationError as exc:
        raise MCPError(code=INTERNAL_ERROR, message=f"skill validation failed: {exc}") from exc


async def handle_skills_list(ctx: Any, params: ListSkillsParams) -> ListSkillsResult:
    """skills/list: every skill, read from disk now. ttlMs=0 so hosts always re-fetch."""
    trace("skills/list")
    if params.cursor is not None:
        raise MCPError(code=INVALID_PARAMS, message="invalid cursor: this server returns all skills in one page")
    return ListSkillsResult(skills=_skills_or_internal_error(), ttl_ms=0, cache_scope="private")


async def handle_skills_get(ctx: Any, params: GetSkillParams) -> GetSkillResult:
    """skills/get: params.uri MUST be a SKILL.md URI; unknown -> -32602 (spec-notes section 4)."""
    trace(f"skills/get {params.uri}")
    for skill in _skills_or_internal_error():
        if skill.uri == params.uri:
            return GetSkillResult(skill=skill, ttl_ms=0, cache_scope="private")
    raise MCPError(code=INVALID_PARAMS, message=f"unknown skill: {params.uri}")


class SkillsExtension(Extension):
    """Declares io.modelcontextprotocol/skills (settings {}: no directoryRead) and serves its two methods."""

    identifier = SKILLS_EXTENSION_ID

    def settings(self) -> dict[str, Any]:
        return {}

    def methods(self) -> Sequence[MethodBinding]:
        return (
            MethodBinding(method="skills/list", params_type=ListSkillsParams, handler=handle_skills_list),
            MethodBinding(method="skills/get", params_type=GetSkillParams, handler=handle_skills_get),
        )


mcp = MCPServer(SERVER_NAME, extensions=[SkillsExtension()])


@mcp.resource(f"{SKILL_URI_PREFIX}{{skill}}/{{file}}", name="skill-file", mime_type="text/markdown",
              description="Files of the olive-advisory skills (SKILL.md and bundled files), read via resources/read.")
def read_skill_file(skill: str, file: str) -> str:
    """Serve a skill file only if it is in that skill's manifest; anything else is -32602."""
    trace(f"resources/read {skill_uri(skill, file)}")
    try:
        entry = next((s for s in discover_skills() if s.frontmatter["name"] == skill), None)
    except SkillValidationError as exc:
        raise ResourceNotFoundError(f"skill validation failed: {exc}") from exc
    uri = skill_uri(skill, file)
    if entry is None or uri not in {r.uri for r in entry.resources}:
        raise ResourceNotFoundError(f"unknown skill resource: {uri}")
    return (SKILLS_DIR / skill / file).read_bytes().decode("utf-8")  # no newline translation: bytes match digest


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
    """Validate every skill (fail loudly), then run the server over stdio."""
    validate_skills_on_startup()
    mcp.run("stdio")


if __name__ == "__main__":
    main()
