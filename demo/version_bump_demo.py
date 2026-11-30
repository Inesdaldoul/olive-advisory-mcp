"""Version-bump demo: a skill update reaches a connected host with no server restart, and revokes approval.

What it shows (spec facts: docs/spec-notes.md sections 3, 7 and 8):
  1. One stdio session to server.py. skills/list shows regional-treatment-calendar 1.0.0. The "host" verifies
     the files and records an approval bound to the entry's resources set (every uri + digest).
  2. The advisory unit publishes 1.1.0 on disk: metadata.version "1.0.0" -> "1.1.0" in SKILL.md, and a new
     Sfax / Chemlali monitoring start in calendar-table.md (1 Jun -> 20 May).
  3. Same session, no restart: skills/list now shows 1.1.0 and new digests. The resources set changed, so the
     host MUST treat the approval as revoked and re-prompt. The unchanged skill keeps its approval.
  4. The new content fails verification against the old manifest (a host must not use it under the old
     approval) and passes against the new manifest.

The demo edits a temporary copy of skills/ (served through OLIVE_SKILLS_DIR), so the repo is never changed.
All dates are illustrative mock values, not official guidance.

Usage:
    .venv\\Scripts\\python.exe demo\\version_bump_demo.py
    .venv\\Scripts\\python.exe demo\\version_bump_demo.py --out docs\\version_bump_output.txt
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import anyio
from mcp import Client
from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import client as host  # noqa: E402  (the spec-compliant client from STEP 7)

SKILL = "regional-treatment-calendar"
OTHER = "olive-fly-treatment"
TABLE_URI = f"skill://olive-advisory/{SKILL}/calendar-table.md"
OLD_ROW = b"| Sfax | Chemlali | oil | 1 Jun |"
NEW_ROW = b"| Sfax | Chemlali | oil | 20 May |"
CHANGELOG = (b"- **Changelog:** 1.1.0 moves the Sfax / Chemlali monitoring start from 1 Jun to 20 May "
             b"(illustrative mock values).\n")


def publish_v110(skills_dir: Path) -> None:
    """What the advisory unit does on disk. Byte-level edits keep LF line endings, so digests are exact."""
    skill_md = skills_dir / SKILL / "SKILL.md"
    table = skills_dir / SKILL / "calendar-table.md"
    raw = skill_md.read_bytes()
    assert b'version: "1.0.0"' in raw, "expected the 1.0.0 skill"
    skill_md.write_bytes(raw.replace(b'version: "1.0.0"', b'version: "1.1.0"', 1).rstrip(b"\n") + b"\n" + CHANGELOG)
    raw = table.read_bytes()
    assert OLD_ROW in raw, "expected the 1 Jun Sfax / Chemlali row"
    table.write_bytes(raw.replace(OLD_ROW, NEW_ROW, 1))


def by_name(listing: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["frontmatter"]["name"]: s for s in listing["skills"]}


def approval(entry: dict[str, Any]) -> frozenset[tuple[str, str]]:
    """Spec: approval MUST be bound to the entry's resources set (every uri and digest)."""
    return frozenset((r["uri"], r["digest"]) for r in entry["resources"])


def sfax_row(table: str) -> str:
    return next(line for line in table.splitlines() if line.startswith("| Sfax | Chemlali"))


def show(entry: dict[str, Any]) -> None:
    print(f"{entry['frontmatter']['name']}  version {host.version_of(entry)}  fingerprint {host.fingerprint(entry)}")
    for r in entry["resources"]:
        print(f"  {r['uri'].rsplit('/', 1)[1]:<18} {r['size']:>5} B  {r['digest'][:23]}...")


async def run_demo(skills_dir: Path) -> dict[str, Any]:
    """Runs the four parts on one session. Returns the facts the tests check."""
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], cwd=str(ROOT),
                                   env={**os.environ, "OLIVE_SKILLS_DIR": str(skills_dir)})
    facts: dict[str, Any] = {}
    async with Client(params) as c:
        host.require_extension(c)

        host.rule("1. skills/list (v1.0.0) and host approval")
        before = by_name(await host.list_skills(c))
        show(before[SKILL])
        old_table = await host.read_verified(c, before[SKILL], TABLE_URI)
        await host.read_verified(c, before[SKILL], before[SKILL]["uri"])
        approved = {name: approval(entry) for name, entry in before.items()}
        print("verified SKILL.md and calendar-table.md (size, digest, frontmatter) -> approved")
        print(f"  {sfax_row(old_table)}")

        host.rule("2. advisory unit publishes v1.1.0 on disk (server keeps running)")
        publish_v110(skills_dir)
        print("SKILL.md: metadata.version \"1.0.0\" -> \"1.1.0\", changelog line added")
        print(f"calendar-table.md: {OLD_ROW.decode()} -> {NEW_ROW.decode()}")

        host.rule("3. skills/list again, same session (ttlMs=0, read from disk per request)")
        listing = await host.list_skills(c)
        after = by_name(listing)
        print(f"ttlMs={listing.get('ttlMs')} cacheScope={listing.get('cacheScope')}")
        show(after[SKILL])
        for name, entry in after.items():
            kept = approval(entry) == approved[name]
            changed = sorted(u.rsplit("/", 1)[1] for u, _ in approval(entry) - approved[name])
            verdict = "approval kept" if kept else f"resources set changed {changed} -> approval REVOKED, re-prompt user"
            print(f"  {name:<28} {host.version_of(before[name])} -> {host.version_of(entry)}: {verdict}")
            facts[f"kept:{name}"] = kept

        host.rule("4. integrity: new content vs old and new manifest")
        try:
            await host.read_verified(c, before[SKILL], TABLE_URI)
            facts["old_manifest_rejects"] = False
            print("old manifest: content accepted (unexpected)")
        except host.VerificationError as exc:
            facts["old_manifest_rejects"] = True
            print(f"old manifest: REJECTED ({exc}) -> must not be used under the 1.0.0 approval")
        new_table = await host.read_verified(c, after[SKILL], TABLE_URI)
        await host.read_verified(c, after[SKILL], after[SKILL]["uri"])
        print("new manifest: verified SKILL.md and calendar-table.md (size, digest, frontmatter)")
        print(f"  {sfax_row(new_table)}")
        print("\nAll dates are illustrative mock values, not official guidance.")

        facts.update(version_before=host.version_of(before[SKILL]), version_after=host.version_of(after[SKILL]),
                     row_before=sfax_row(old_table), row_after=sfax_row(new_table))
    return facts


class Tee:
    def __init__(self, *streams: Any) -> None:
        self.streams = streams

    def write(self, text: str) -> int:
        for s in self.streams:
            s.write(text)
        return len(text)

    def flush(self) -> None:
        for s in self.streams:
            s.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="Version-bump demo on a temporary copy of skills/.")
    parser.add_argument("--out", type=Path, default=None, help="also save the output to this file")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="olive-skills-") as tmp:
        skills_dir = Path(tmp) / "skills"
        shutil.copytree(ROOT / "skills", skills_dir)
        if args.out is None:
            anyio.run(run_demo, skills_dir)
            return
        out = args.out if args.out.is_absolute() else ROOT / args.out
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            stdout, sys.stdout = sys.stdout, Tee(sys.stdout, fh)  # type: ignore[assignment]
            try:
                anyio.run(run_demo, skills_dir)
            finally:
                sys.stdout = stdout


if __name__ == "__main__":
    main()
