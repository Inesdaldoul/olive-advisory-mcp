"""STEP 7 tests: the spec-compliant client's host-side verification (digest, size, frontmatter, manifest)."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp import Client

import client
import server

ROOT = Path(__file__).resolve().parent.parent
CAL = "skill://olive-advisory/regional-treatment-calendar/SKILL.md"
TABLE = "skill://olive-advisory/regional-treatment-calendar/calendar-table.md"


def with_entry(mutate: Any, uri: str) -> str:
    """Fetch the calendar skill entry, mutate a copy, then read `uri` against the mutated manifest."""
    async def go() -> str | client.VerificationError:
        async with Client(server.mcp) as c:
            client.require_extension(c)
            entry = (await client.get_skill(c, CAL))["skill"]
            bad = copy.deepcopy(entry)
            mutate(bad)
            try:
                return await client.read_verified(c, bad, uri)
            except client.VerificationError as exc:  # catch inside the session (anyio would wrap it)
                return exc
    result = anyio.run(go)
    if isinstance(result, client.VerificationError):
        raise result
    return result


def test_verified_read_passes_for_genuine_entry() -> None:
    assert "Regional olive fly calendar table" in with_entry(lambda e: None, TABLE)


def _set(entry: dict[str, Any], uri: str, key: str, value: Any) -> None:
    next(r for r in entry["resources"] if r["uri"] == uri)[key] = value


@pytest.mark.parametrize("mutate,uri,reason", [
    (lambda e: _set(e, TABLE, "digest", "sha256:" + "0" * 64), TABLE, "digest mismatch"),
    (lambda e: _set(e, TABLE, "size", 1), TABLE, "size"),
    (lambda e: e["frontmatter"]["metadata"].update(version="9.9.9"), CAL, "frontmatter differs"),
    (lambda e: e.update(resources=[r for r in e["resources"] if r["uri"] != TABLE]), TABLE, "not in the skill's resources"),
])
def test_tampered_manifest_is_refused(mutate: Any, uri: str, reason: str) -> None:
    with pytest.raises(client.VerificationError, match=reason):
        with_entry(mutate, uri)


def test_fingerprint_changes_with_any_digest() -> None:
    entry = {"resources": [{"uri": "a", "digest": "sha256:1"}, {"uri": "b", "digest": "sha256:2"}]}
    changed = copy.deepcopy(entry)
    changed["resources"][1]["digest"] = "sha256:3"
    assert client.fingerprint(entry) != client.fingerprint(changed)
    assert client.fingerprint(entry) == client.fingerprint({"resources": entry["resources"][::-1]})  # order-free


def test_cli_walkthrough_and_json_out(tmp_path: Path) -> None:
    out = tmp_path / "list.json"
    proc = subprocess.run([sys.executable, str(ROOT / "client.py"), "--json-out", str(out)],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert "protocol version : 2026-07-28" in proc.stdout
    assert proc.stdout.count("verified: size OK, digest OK") == 3
    assert "code=-32602" in proc.stdout
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["resultType"] == "complete" and len(saved["skills"]) == 2
