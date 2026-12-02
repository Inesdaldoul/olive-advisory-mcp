"""STEP 10 tests: security properties of the server (threat model: docs/security.md)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp import Client
from mcp.shared.exceptions import MCPError

import server

ROOT = Path(__file__).resolve().parent.parent
GOOD = '---\nname: {n}\ndescription: A test skill.\nmetadata:\n  version: "1.0.0"\n{extra}---\n\n# body\n'


def make_skill(root: Path, name: str, extra_fm: str = "", files: dict[str, str] | None = None) -> Path:
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(GOOD.format(n=name, extra=extra_fm), encoding="utf-8", newline="\n")
    for rel, text in (files or {}).items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text, encoding="utf-8")
    return d


def make_link(link: Path, target: Path) -> None:
    """Directory symlink if allowed, else a Windows junction (needs no admin rights). Skip if neither works."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except OSError:
        pass
    if sys.platform == "win32":
        import _winapi
        try:
            _winapi.CreateJunction(str(target), str(link))
            return
        except OSError:
            pass
    pytest.skip("this OS does not allow creating links here")


def read_code(uri: str, skills_dir: Path | None = None) -> int | str:
    """resources/read through the MCP server; returns the JSON-RPC error code, or the text on success."""
    async def go() -> int | str:
        async with Client(server.mcp) as c:
            try:
                res = await c.read_resource(uri)
            except MCPError as exc:
                return exc.error.code
            return res.contents[0].text  # type: ignore[union-attr]
    return anyio.run(go)


@pytest.fixture
def skills(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "skills"
    root.mkdir()
    monkeypatch.setattr(server, "SKILLS_DIR", root)
    return root


# --- files outside the skill folder are never listed or served ------------------------------------
def test_linked_folder_inside_a_skill_is_rejected(skills: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("outside the skill: never serve", encoding="utf-8")
    d = make_skill(skills, "demo-skill")
    make_link(d / "data", outside)
    with pytest.raises(server.SkillValidationError, match="link not allowed"):
        server.discover_skills(skills)
    assert read_code("skill://olive-advisory/demo-skill/data/secret.txt") == -32602


def test_linked_skill_folder_is_rejected(skills: Path, tmp_path: Path) -> None:
    real = make_skill(tmp_path / "elsewhere", "demo-skill")
    make_link(skills / "demo-skill", real)
    with pytest.raises(server.SkillValidationError, match="symbolic link or junction"):
        server.discover_skills(skills)


def test_startup_fails_loudly_on_a_link(skills: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    make_link(make_skill(skills, "demo-skill") / "data", outside)
    with pytest.raises(SystemExit) as exc:
        server.validate_skills_on_startup(skills)
    assert exc.value.code == 2


def test_hidden_and_cache_files_are_never_listed_or_served(skills: Path) -> None:
    make_skill(skills, "demo-skill", files={".env": "API_KEY=x", ".git/config": "x", "__pycache__/a.pyc": "x",
                                            "notes.md": "ok"})
    (entry,) = server.discover_skills(skills)
    assert [r.uri.rsplit("/", 1)[1] for r in entry.resources] == ["SKILL.md", "notes.md"]
    assert read_code("skill://olive-advisory/demo-skill/.env") == -32602
    assert read_code("skill://olive-advisory/demo-skill/notes.md") == "ok"


def test_nested_files_rejected_so_every_listed_uri_is_readable(skills: Path) -> None:
    make_skill(skills, "demo-skill", files={"data/table.md": "x"})
    with pytest.raises(server.SkillValidationError, match="skill root"):
        server.discover_skills(skills)
    assert read_code("skill://olive-advisory/demo-skill/data%2Ftable.md") == -32602


@pytest.mark.parametrize("uri", [
    "skill://olive-advisory/olive-fly-treatment/../../server.py",
    "skill://olive-advisory/olive-fly-treatment/..%2F..%2F.env",
    "skill://olive-advisory/olive-fly-treatment/..\\..\\server.py",
    "skill://olive-advisory/olive-fly-treatment/%2E%2E/%2E%2E/server.py",
    "skill://olive-advisory/olive-fly-treatment//etc/passwd",
    "skill://olive-advisory/olive-fly-treatment/C:%5CWindows%5Cwin.ini",
    "skill://olive-advisory/../data/orchards.json",
    "skill://olive-advisory/olive-fly-treatment/skill.md",  # case variant of SKILL.md
    "skill://other-server/olive-fly-treatment/SKILL.md",
])
def test_traversal_and_lookalike_uris_are_rejected(uri: str) -> None:
    assert read_code(uri) == -32602


# --- resource limits and parsing ----------------------------------------------------------------
def test_oversized_skill_rejected_before_reading(skills: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make_skill(skills, "demo-skill", files={"big.md": "x" * 2048})
    monkeypatch.setattr(server, "MAX_SKILL_BYTES", 1024)
    reads: list[Path] = []
    real_read = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: reads.append(self) or real_read(self))
    with pytest.raises(server.SkillValidationError, match="more than 1024 bytes"):
        server.discover_skills(skills)
    assert reads == []


def test_too_many_files_rejected(skills: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make_skill(skills, "demo-skill", files={f"f{i}.md": "x" for i in range(3)})
    monkeypatch.setattr(server, "MAX_SKILL_FILES", 3)
    with pytest.raises(server.SkillValidationError, match="more than 3 files"):
        server.discover_skills(skills)


def test_yaml_alias_bomb_rejected(skills: Path) -> None:
    d = skills / "demo-skill"
    d.mkdir()
    bomb = "a: &a [x, x, x, x, x, x, x, x, x]\nb: &b [*a, *a, *a, *a, *a, *a, *a, *a, *a]\n"
    (d / "SKILL.md").write_text(GOOD.format(n="demo-skill", extra=bomb), encoding="utf-8", newline="\n")
    with pytest.raises(server.SkillValidationError, match="aliases are not allowed"):
        server.discover_skills(skills)


@pytest.mark.parametrize("payload", ["!!python/object/apply:os.system ['echo pwned']", "!!python/name:os.system"])
def test_yaml_python_tags_are_not_executed(skills: Path, payload: str) -> None:
    d = skills / "demo-skill"
    d.mkdir()
    (d / "SKILL.md").write_text(GOOD.format(n="demo-skill", extra=f"x: {payload}\n"), encoding="utf-8", newline="\n")
    with pytest.raises(server.SkillValidationError, match="invalid YAML"):
        server.discover_skills(skills)


# --- skill content cannot widen what the server does ----------------------------------------------
def test_allowed_tools_in_frontmatter_adds_no_tool(skills: Path) -> None:
    make_skill(skills, "demo-skill", extra_fm="allowed-tools: Bash(*) Read Write\n")
    (entry,) = server.discover_skills(skills)
    assert entry.frontmatter["allowed-tools"] == "Bash(*) Read Write"  # passed through verbatim, nothing granted

    async def tools() -> list[str]:
        async with Client(server.mcp) as c:
            return sorted(t.name for t in (await c.list_tools()).tools)
    assert anyio.run(tools) == ["get_orchard_profile", "get_pest_trap_counts", "get_weather_forecast",
                                "record_treatment_plan"]


@pytest.mark.parametrize("args,reason", [
    ({"orchard_id": "ORC-SFX-01", "product": "spinosad-bait", "dose_l_per_ha": 3.0, "date": "2026-10-12"}, "cap"),
    ({"orchard_id": "ORC-ZAG-04", "product": "spinosad-bait", "dose_l_per_ha": 1.0, "date": "2026-10-12"}, "PHI"),
    ({"orchard_id": "ORC-SFX-01", "product": "spinosad-bait", "dose_l_per_ha": 1.0, "date": "2026-09-01"}, "reference"),
])
def test_injected_unsafe_plan_is_refused_by_the_server(args: dict[str, Any], reason: str) -> None:
    """Even if skill text or a prompt injection told the model to do it, the server refuses an unsafe plan."""
    async def go() -> tuple[bool, str]:
        async with Client(server.mcp) as c:
            res = await c.call_tool("record_treatment_plan", args)
            return res.is_error, res.content[0].text  # type: ignore[union-attr]
    is_error, text = anyio.run(go)
    assert is_error and reason in text


# --- secrets ------------------------------------------------------------------------------------
SECRET_RE = re.compile(r"AIza[0-9A-Za-z_-]{30,}|sk-(ant-)?[A-Za-z0-9_-]{20,}|gh[po]_[A-Za-z0-9]{30,}|github_pat_\w{30,}"
                       r"|-----BEGIN [A-Z ]*PRIVATE KEY|(API_KEY|TOKEN|SECRET|PASSWORD)\s*=\s*[^\s\"'`]{8,}")


def test_no_secrets_in_tracked_files() -> None:
    git = shutil.which("git")
    if git is None:
        pytest.skip("git not available")
    tracked = subprocess.run([git, "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    assert ".env" not in tracked
    hits = []
    for rel in filter(None, tracked):
        path = ROOT / rel
        if path.is_file() and path.stat().st_size < 2_000_000:
            text = path.read_text(encoding="utf-8", errors="ignore")
            hits += [f"{rel}: {m.group(0)[:12]}..." for m in SECRET_RE.finditer(text)]
    assert hits == []
