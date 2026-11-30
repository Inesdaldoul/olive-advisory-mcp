"""Spec-compliant mini client (host side) for the io.modelcontextprotocol/skills extension (SEP-2640).

It starts server.py over stdio, connects on protocol 2026-07-28 (server/discover), checks that the
server declares the extension, then calls skills/list, skills/get and resources/read. Before using
any file it does the host-side checks the spec requires: SHA-256 digest + byte size against the
manifest, and a field-by-field frontmatter comparison for SKILL.md. Spec facts: docs/spec-notes.md.

Usage:
    .venv\\Scripts\\python.exe client.py                 # human-readable walkthrough
    .venv\\Scripts\\python.exe client.py --json-out docs\\skills_list_output.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Literal

import anyio
import yaml
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp_types import Request, RequestParams, Result

ROOT = Path(__file__).resolve().parent
SKILLS_EXTENSION_ID = "io.modelcontextprotocol/skills"


# --- wire models for the two extension methods ------------------------------------------------
class ListSkillsParams(RequestParams):
    cursor: str | None = None


class ListSkillsRequest(Request[ListSkillsParams, Literal["skills/list"]]):
    method: Literal["skills/list"] = "skills/list"
    params: ListSkillsParams = ListSkillsParams()


class GetSkillParams(RequestParams):
    uri: str


class GetSkillRequest(Request[GetSkillParams, Literal["skills/get"]]):
    method: Literal["skills/get"] = "skills/get"
    params: GetSkillParams


class RawResult(Result):
    """Keep every field the server sends (skills, resultType, ttlMs, cacheScope, _meta, ...)."""

    model_config = {"extra": "allow"}


class VerificationError(Exception):
    """Content does not match the manifest: a host MUST NOT use it."""


# --- helpers -----------------------------------------------------------------------------------
def server_params() -> StdioServerParameters:
    return StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], cwd=str(ROOT))


def sha256_digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def parse_frontmatter(text: str) -> dict[str, Any]:
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n") or (end := text.find("\n---\n", 4)) == -1:
        raise VerificationError("SKILL.md has no YAML frontmatter")
    data = yaml.safe_load(text[4:end])
    if not isinstance(data, dict):
        raise VerificationError("frontmatter is not a mapping")
    return data


def fingerprint(skill: dict[str, Any]) -> str:
    """Client-side convenience (NOT a protocol field): one hash over the entry's sorted uri:digest set.
    Per the spec, an approval is bound to exactly this set, so a changed fingerprint revokes approval."""
    lines = sorted(f"{r['uri']}:{r['digest']}" for r in skill["resources"])
    return sha256_digest("\n".join(lines).encode("utf-8"))[:19]


def version_of(skill: dict[str, Any]) -> str:
    return str(skill["frontmatter"].get("metadata", {}).get("version", "?"))


def require_extension(client: Client) -> None:
    """Clients issue skills/* only after observing the server's declaration (spec-notes section 2)."""
    caps = client.server_capabilities
    if not caps.extensions or SKILLS_EXTENSION_ID not in caps.extensions:
        raise RuntimeError(f"server does not declare {SKILLS_EXTENSION_ID}")
    if caps.resources is None:
        raise RuntimeError("server declares skills but not the resources capability")


async def list_skills(client: Client) -> dict[str, Any]:
    result = await client.session.send_request(ListSkillsRequest(), RawResult)
    return result.model_dump(by_alias=True, mode="json", exclude_none=True)


async def get_skill(client: Client, uri: str) -> dict[str, Any]:
    result = await client.session.send_request(GetSkillRequest(params=GetSkillParams(uri=uri)), RawResult)
    return result.model_dump(by_alias=True, mode="json", exclude_none=True)


async def read_verified(client: Client, skill: dict[str, Any], uri: str) -> str:
    """resources/read + host-side verification. Only URIs in the entry's manifest may be read."""
    manifest = {r["uri"]: r for r in skill["resources"]}
    if uri not in manifest:
        raise VerificationError(f"{uri} is not in the skill's resources; refusing to read it")
    result = await client.read_resource(uri)
    text: str = result.contents[0].text  # type: ignore[union-attr]
    data = text.encode("utf-8")
    if len(data) != manifest[uri]["size"]:
        raise VerificationError(f"{uri}: size {len(data)} != manifest size {manifest[uri]['size']}")
    if sha256_digest(data) != manifest[uri]["digest"]:
        raise VerificationError(f"{uri}: digest mismatch")
    if uri == skill["uri"] and parse_frontmatter(text) != skill["frontmatter"]:
        raise VerificationError(f"{uri}: frontmatter differs from the skills/list entry")
    return text


# --- walkthrough -------------------------------------------------------------------------------
def rule(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 70 - len(title)))


async def walkthrough(json_out: Path | None) -> None:
    async with Client(server_params()) as client:
        rule("connect")
        print(f"protocol version : {client.protocol_version}")
        print(f"server           : {client.server_info.name if client.server_info else '?'}")
        print(f"extensions       : {client.server_capabilities.extensions}")
        print(f"resources cap    : {client.server_capabilities.resources is not None}")
        require_extension(client)

        rule("skills/list")
        listing = await list_skills(client)
        print(f"resultType={listing.get('resultType')} ttlMs={listing.get('ttlMs')} cacheScope={listing.get('cacheScope')}")
        print(f"{'name':<30}{'version':<10}{'files':<7}fingerprint  uri")
        for s in listing["skills"]:
            print(f"{s['frontmatter']['name']:<30}{version_of(s):<10}{len(s['resources']):<7}{fingerprint(s)}  {s['uri']}")
        if json_out is not None:
            json_out.parent.mkdir(parents=True, exist_ok=True)
            json_out.write_text(json.dumps(listing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            shown = json_out.relative_to(ROOT).as_posix() if json_out.is_relative_to(ROOT) else str(json_out)
            print(f"saved raw skills/list result -> {shown}")

        for entry in listing["skills"]:
            rule(f"skills/get {entry['frontmatter']['name']}")
            got = (await get_skill(client, entry["uri"]))["skill"]
            print(f"uri         : {got['uri']}")
            print(f"description : {got['frontmatter']['description'][:110]}...")
            print(f"version     : {version_of(got)}   owner: {got['frontmatter'].get('metadata', {}).get('owner')}")
            for r in got["resources"]:
                print(f"  - {r['uri']}  {r['size']} B  {r['digest'][:23]}...")

            for r in got["resources"]:
                rule(f"resources/read {r['uri'].removeprefix('skill://')}")
                text = await read_verified(client, got, r["uri"])
                print(f"verified: size OK, digest OK{', frontmatter OK' if r['uri'] == got['uri'] else ''}")
                for line in text.splitlines()[:8]:
                    print(f"  | {line[:100]}")

        rule("negative check: unknown skill")
        try:
            await get_skill(client, "skill://olive-advisory/does-not-exist/SKILL.md")
        except Exception as exc:  # MCPError
            print(f"skills/get unknown -> {type(exc).__name__} code={getattr(getattr(exc, 'error', None), 'code', '?')}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Spec-compliant skills client (skills/list, skills/get, resources/read).")
    parser.add_argument("--json-out", type=Path, default=None, help="save the raw skills/list result as JSON")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    json_out = (ROOT / args.json_out) if args.json_out is not None and not args.json_out.is_absolute() else args.json_out
    anyio.run(walkthrough, json_out)


if __name__ == "__main__":
    main()
