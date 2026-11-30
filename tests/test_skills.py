"""STEP 6 tests: the io.modelcontextprotocol/skills extension (rules: docs/spec-notes.md)."""

from __future__ import annotations

import hashlib
import shutil
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal

import anyio
import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.shared.exceptions import MCPError
from mcp_types import Request, RequestParams, Result

import server

ROOT = Path(__file__).resolve().parent.parent
FLY = "skill://olive-advisory/olive-fly-treatment/SKILL.md"
CAL = "skill://olive-advisory/regional-treatment-calendar/SKILL.md"
TABLE = "skill://olive-advisory/regional-treatment-calendar/calendar-table.md"


# --- client-side request models (a host would define these) ------------------------------------
class ListParams(RequestParams):
    cursor: str | None = None


class ListSkills(Request[ListParams, Literal["skills/list"]]):
    method: Literal["skills/list"] = "skills/list"
    params: ListParams = ListParams()


class GetParams(RequestParams):
    uri: str


class GetSkill(Request[GetParams, Literal["skills/get"]]):
    method: Literal["skills/get"] = "skills/get"
    params: GetParams


class AnyResult(Result):
    model_config = {"extra": "allow"}


def run(fn: Callable[[Client], Awaitable[Any]], target: Any = None) -> Any:
    async def go() -> Any:
        async with Client(target if target is not None else server.mcp) as c:
            return await fn(c)
    return anyio.run(go)


async def list_skills(c: Client, cursor: str | None = None) -> dict[str, Any]:
    r = await c.session.send_request(ListSkills(params=ListParams(cursor=cursor)), AnyResult)
    return r.model_dump(by_alias=True, mode="json")


async def get_skill(c: Client, uri: str) -> dict[str, Any]:
    r = await c.session.send_request(GetSkill(params=GetParams(uri=uri)), AnyResult)
    return r.model_dump(by_alias=True, mode="json")


def error_code(fn: Callable[[Client], Awaitable[Any]]) -> int:
    """Run fn and return the JSON-RPC error code it raised (caught inside the session)."""
    async def go(c: Client) -> int:
        try:
            await fn(c)
        except MCPError as exc:
            return exc.error.code
        raise AssertionError("expected an MCPError")
    return run(go)


def sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


# --- capability + skills/list -------------------------------------------------------------------
def test_capability_declared_with_resources() -> None:
    async def capabilities(c: Client) -> Any:
        return c.server_capabilities

    caps = run(capabilities)
    assert caps.extensions == {"io.modelcontextprotocol/skills": {}}
    assert caps.resources is not None  # spec: extension requires the resources capability


def test_list_returns_both_skills() -> None:
    res = run(list_skills)
    assert res["resultType"] == "complete" and res["ttlMs"] == 0 and res["cacheScope"] == "private"
    assert [s["uri"] for s in res["skills"]] == [FLY, CAL]
    for s in res["skills"]:
        name = s["frontmatter"]["name"]
        raw = (ROOT / "skills" / name / "SKILL.md").read_bytes()
        assert s["frontmatter"] == server.parse_frontmatter(raw)  # verbatim frontmatter
        assert s["frontmatter"]["metadata"]["version"] == "1.0.0"
        assert s["uri"].rsplit("/", 2)[1] == name  # final skill-path segment == name


def test_manifest_complete_with_digests_and_sizes() -> None:
    res = run(list_skills)
    by_name = {s["frontmatter"]["name"]: s for s in res["skills"]}
    assert [r["uri"] for r in by_name["regional-treatment-calendar"]["resources"]] == [CAL, TABLE]
    assert [r["uri"] for r in by_name["olive-fly-treatment"]["resources"]] == [FLY]
    for s in res["skills"]:
        for r in s["resources"]:
            data = (ROOT / "skills" / r["uri"].removeprefix("skill://olive-advisory/")).read_bytes()
            assert r["digest"] == sha(data) and len(r["digest"]) == 7 + 64
            assert r["size"] == len(data)


def test_list_rejects_unknown_cursor() -> None:
    assert error_code(lambda c: list_skills(c, cursor="page-2")) == -32602


# --- skills/get ---------------------------------------------------------------------------------
def test_get_returns_metadata() -> None:
    res = run(lambda c: get_skill(c, CAL))
    assert res["resultType"] == "complete"
    skill = res["skill"]
    assert skill["uri"] == CAL
    assert skill["frontmatter"]["name"] == "regional-treatment-calendar"
    assert skill["frontmatter"]["metadata"]["version"] == "1.0.0"
    assert "calendar" in skill["frontmatter"]["description"]
    assert {r["uri"] for r in skill["resources"]} == {CAL, TABLE}


@pytest.mark.parametrize("uri", ["skill://olive-advisory/nope/SKILL.md", TABLE, "skill://other/olive-fly-treatment/SKILL.md"])
def test_get_unknown_is_invalid_params(uri: str) -> None:
    assert error_code(lambda c: get_skill(c, uri)) == -32602


# --- resources/read -----------------------------------------------------------------------------
def test_resources_read_skill_md_and_bundled_file_verify_against_manifest() -> None:
    async def go(c: Client) -> tuple[dict[str, Any], dict[str, str]]:
        listing = await list_skills(c)
        texts = {}
        for uri in (FLY, CAL, TABLE):
            rr = await c.read_resource(uri)
            assert rr.contents[0].mime_type == "text/markdown"
            texts[uri] = rr.contents[0].text
        return listing, texts

    listing, texts = run(go)
    manifest = {r["uri"]: r for s in listing["skills"] for r in s["resources"]}
    for uri, text in texts.items():  # what a host MUST do: verify digest + size before use
        data = text.encode("utf-8")
        assert sha(data) == manifest[uri]["digest"] and len(data) == manifest[uri]["size"]
    assert "get_orchard_profile" in texts[FLY]
    assert "| Zaghouan | Chetoui |" in texts[TABLE]


@pytest.mark.parametrize("uri", [
    "skill://olive-advisory/olive-fly-treatment/secret.md",
    "skill://olive-advisory/nope/SKILL.md",
    "skill://olive-advisory/olive-fly-treatment/..%2F..%2Fserver.py",
])
def test_read_unlisted_file_is_rejected(uri: str) -> None:
    assert error_code(lambda c: c.read_resource(uri)) == -32602


# --- validation ---------------------------------------------------------------------------------
def make_skill(root: Path, folder: str, frontmatter: str, extra: dict[str, str] | None = None) -> Path:
    d = root / folder
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\n{frontmatter}---\n\n# body\n", encoding="utf-8", newline="\n")
    for name, text in (extra or {}).items():
        (d / name).write_text(text, encoding="utf-8")
    return d


GOOD = 'name: {n}\ndescription: A test skill.\nmetadata:\n  version: "1.0.0"\n'


def test_mismatched_name_rejected(tmp_path: Path) -> None:
    make_skill(tmp_path, "foo", GOOD.format(n="bar"))
    with pytest.raises(server.SkillValidationError, match="must equal folder name"):
        server.discover_skills(tmp_path)
    with pytest.raises(SystemExit) as exc:
        server.validate_skills_on_startup(tmp_path)
    assert exc.value.code == 2


@pytest.mark.parametrize("fm,reason", [
    ('name: Foo\ndescription: d\nmetadata:\n  version: "1"\n', "must equal folder name"),
    ("name: foo\ndescription: d\nmetadata:\n  version: 1.0\n", "metadata must map strings to strings"),
    ("name: foo\ndescription: d\n", "metadata.version is required"),
    ('name: foo\ndescription: ""\nmetadata:\n  version: "1"\n', "description"),
])
def test_invalid_frontmatter_rejected(tmp_path: Path, fm: str, reason: str) -> None:
    make_skill(tmp_path, "foo", fm)
    with pytest.raises(server.SkillValidationError, match=reason):
        server.discover_skills(tmp_path)


def test_missing_frontmatter_rejected(tmp_path: Path) -> None:
    d = tmp_path / "foo"
    d.mkdir()
    (d / "SKILL.md").write_text("# no frontmatter\n", encoding="utf-8")
    with pytest.raises(server.SkillValidationError, match="must begin with YAML frontmatter"):
        server.discover_skills(tmp_path)


def test_real_skills_pass_startup_validation() -> None:
    assert [s.frontmatter["name"] for s in server.validate_skills_on_startup()] == [
        "olive-fly-treatment", "regional-treatment-calendar"]


# --- read at request time: a version bump is served without restart ------------------------------
def test_version_bump_served_without_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shutil.copytree(ROOT / "skills", tmp_path / "skills")
    monkeypatch.setattr(server, "SKILLS_DIR", tmp_path / "skills")
    skill_md = tmp_path / "skills" / "olive-fly-treatment" / "SKILL.md"

    async def go(c: Client) -> tuple[dict[str, Any], dict[str, Any], str]:
        before = await get_skill(c, FLY)
        text = skill_md.read_text(encoding="utf-8").replace('version: "1.0.0"', 'version: "1.1.0"')
        skill_md.write_text(text + "\nChange in 1.1.0: test line.\n", encoding="utf-8", newline="\n")
        after = await get_skill(c, FLY)  # same session, same server process
        body = (await c.read_resource(FLY)).contents[0].text
        return before, after, body

    before, after, body = run(go)
    assert before["skill"]["frontmatter"]["metadata"]["version"] == "1.0.0"
    assert after["skill"]["frontmatter"]["metadata"]["version"] == "1.1.0"
    assert before["skill"]["resources"][0]["digest"] != after["skill"]["resources"][0]["digest"]
    assert "Change in 1.1.0" in body


# --- one end-to-end check over the real stdio transport ------------------------------------------
def test_stdio_transport_end_to_end() -> None:
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], cwd=str(ROOT))

    async def go(c: Client) -> tuple[str, dict[str, Any], str]:
        return c.protocol_version, await list_skills(c), (await c.read_resource(TABLE)).contents[0].text

    version, listing, table = run(go, params)
    assert version == "2026-07-28"
    assert len(listing["skills"]) == 2 and "Regional olive fly calendar table" in table


def test_trace_file_records_skill_requests(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log = tmp_path / "trace.log"
    monkeypatch.setenv(server.TRACE_ENV, str(log))

    async def go(c: Client) -> None:
        await list_skills(c)
        await get_skill(c, CAL)
        await c.read_resource(TABLE)

    run(go)
    events = [line.split(" ", 1)[1] for line in log.read_text(encoding="utf-8").splitlines()]
    assert events == ["skills/list", f"skills/get {CAL}", f"resources/read {TABLE}"]
