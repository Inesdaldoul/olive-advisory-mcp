"""STEP 8 tests: the version-bump demo (served without restart, approval revoked, repo never changed)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import anyio
import pytest

import server

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "demo"))

import version_bump_demo as demo  # noqa: E402


def repo_skill_digests() -> dict[str, str]:
    return {r.uri: r.digest for s in server.discover_skills(ROOT / "skills") for r in s.resources}


def test_publish_v110_edits_only_the_copy(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "skills", tmp_path / "skills")
    before = repo_skill_digests()
    demo.publish_v110(tmp_path / "skills")
    copy = {s.frontmatter["name"]: s for s in server.discover_skills(tmp_path / "skills")}
    assert copy[demo.SKILL].frontmatter["metadata"]["version"] == "1.1.0"  # still passes startup validation
    assert demo.NEW_ROW in (tmp_path / "skills" / demo.SKILL / "calendar-table.md").read_bytes()
    assert repo_skill_digests() == before


def test_demo_over_stdio(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "skills", tmp_path / "skills")
    facts = anyio.run(demo.run_demo, tmp_path / "skills")
    assert (facts["version_before"], facts["version_after"]) == ("1.0.0", "1.1.0")
    assert "| 1 Jun |" in facts["row_before"] and "| 20 May |" in facts["row_after"]
    assert facts[f"kept:{demo.OTHER}"] is True
    assert facts[f"kept:{demo.SKILL}"] is False
    assert facts["old_manifest_rejects"] is True


@pytest.mark.parametrize("override", [True, False])
def test_skills_dir_env_override(tmp_path: Path, override: bool) -> None:
    """OLIVE_SKILLS_DIR picks the folder; without it the server serves skills/ in the repo."""
    env = {k: v for k, v in os.environ.items() if k != server.SKILLS_DIR_ENV}
    if override:
        env[server.SKILLS_DIR_ENV] = str(tmp_path)
    out = subprocess.run([sys.executable, "-c", "import server; print(server.SKILLS_DIR)"],
                         cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    assert Path(out.stdout.strip()) == (tmp_path.resolve() if override else ROOT / "skills")


def test_demo_cli_saves_output(tmp_path: Path) -> None:
    out = tmp_path / "bump.txt"
    before = repo_skill_digests()
    subprocess.run([sys.executable, str(ROOT / "demo" / "version_bump_demo.py"), "--out", str(out)],
                   cwd=ROOT, check=True, capture_output=True, timeout=120)
    text = out.read_text(encoding="utf-8")
    assert "approval REVOKED" in text and "approval kept" in text and "old manifest: REJECTED" in text
    assert repo_skill_digests() == before
