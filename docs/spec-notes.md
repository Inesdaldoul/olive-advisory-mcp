# Spec notes: SEP-2640 "Skills over MCP" + Python MCP SDK

Single source of truth for every spec fact used in this repo (see AGENTS.md).
Researched 2026-11-27. Quotes are verbatim from the sources listed at the end.

## 1. Status and identifier

| Item | Value |
|---|---|
| SEP | 2640 "Skills Extension", Extensions Track, created 2026-04-23 |
| SEP status | **Final** (merged 2026-09-13). The SEP page is "preserved as a historical record"; later changes live in the ext-skills repo. |
| Extension lifecycle | **Beta** (`ext-skills/specification/beta/skills.mdx`): "A Beta revision may make breaking changes." |
| Extension identifier | `io.modelcontextprotocol/skills` |
| Base protocol | Written against MCP revision **`2026-07-28`** or later (the stateless per-request envelope; negotiated via `server/discover`, not `initialize`). |
| Skill format | Delegated to the Agent Skills spec: https://agentskills.io/specification |

## 2. Capability declaration (SEP-2133 `extensions` field)

```json
{
  "capabilities": {
    "resources": {},
    "extensions": {
      "io.modelcontextprotocol/skills": {}
    }
  }
}
```

- `directoryRead` (boolean, default `false`) is the only setting: "The server implements `resources/directory/read`." "An empty object indicates support for the extension with no optional features."
- "A server declaring this extension MUST also declare the `resources` capability."
- Clients "MUST NOT call `resources/directory/read` against a server that has not declared `directoryRead: true`."
- **We declare `{}` (no `directoryRead`).** Our skills are small and fully enumerated in `skills/list`.

## 3. `skills/list`

Request (params optional; `cursor` for pagination):

```json
{"jsonrpc": "2.0", "id": 4, "method": "skills/list", "params": {}}
```

Result (shape from the SEP, our URIs):

```json
{
  "resultType": "complete",
  "ttlMs": 0,
  "cacheScope": "private",
  "skills": [
    {
      "uri": "skill://olive-advisory/olive-fly-treatment/SKILL.md",
      "frontmatter": {
        "name": "olive-fly-treatment",
        "description": "...",
        "metadata": {"version": "1.0.0"}
      },
      "resources": [
        {"uri": "skill://olive-advisory/olive-fly-treatment/SKILL.md",
         "digest": "sha256:<64 lowercase hex>", "size": 2314}
      ]
    }
  ]
}
```

| Field | Required | Rule |
|---|---|---|
| `resultType` | yes | MUST be `"complete"` on `ListSkillsResult` and `GetSkillResult`. |
| `ttlMs`, `cacheScope` | yes (2026-07-28) | `ListSkillsResult extends PaginatedResult, CacheableResult`. SDK defaults: `ttlMs=0` (immediately stale), `cacheScope="private"`. We keep these defaults, so clients always re-fetch and a version bump is seen immediately. |
| `nextCursor` | optional | Pagination "mirrors the base protocol's list methods". "a skill's `resources` set is never split across pages." |
| `skills[].uri` | yes | URI of the skill's `SKILL.md`. |
| `skills[].frontmatter` | yes | "Verbatim copy of the skill's `SKILL.md` YAML frontmatter, rendered as JSON." It "MUST be identical in content to the frontmatter of the `SKILL.md` it describes." |
| `skills[].resources` | yes | Array of `{uri, digest, size}`, **or** the string `"dynamic"`. When an array, it "MUST be complete: it lists every file of the skill, each exactly once", including `SKILL.md`. |
| `resources[].digest` | yes | `sha256:{hex}`, hex = 64 lowercase chars, over the file's **raw bytes**. |
| `resources[].size` | yes | "Length in bytes of the file's raw content." |
| `skills[]._meta` | optional | Keys under the `io.modelcontextprotocol.skills/` prefix are reserved. |

Notes:
- **There is no top-level `name`, `description` or `version` on a skill entry.** They live in `frontmatter` (`frontmatter.name`, `frontmatter.description`, `frontmatter.metadata.version`). Our client/README display them by reading `frontmatter`.
- **There is no per-skill digest in the spec.** Digests are per file. For the version-bump demo, the client computes an informational "skill fingerprint" = sha256 of the sorted `uri:digest` lines. It is a client-side convenience, not a protocol field.
- "The result MAY be empty." Hosts "MUST NOT treat an empty or partial listing as proof that a server has no skills."
- Names "SHOULD be unique" within a listing. Hosts "MUST NOT assume name uniqueness."

## 4. `skills/get`

```json
{"jsonrpc": "2.0", "id": 5, "method": "skills/get",
 "params": {"uri": "skill://olive-advisory/olive-fly-treatment/SKILL.md"}}
```

Result: `{"resultType": "complete", "ttlMs": ..., "cacheScope": ..., "skill": { <same entry shape as in skills/list> }}`.

- "`params.uri` MUST be the URI of a skill's `SKILL.md`." The param is `uri`, **not** `name`.
- Unknown skill: "the server MUST return error `-32602` (Invalid params)". Internal failure: `-32603`.
- "A server MUST answer for every skill it serves, whether or not that skill appears in its `skills/list` result."
- No pagination cursor.

## 5. URIs and `resources/read`

- Format: `skill://<skill-path>/<file-path>`. `<skill-path>` is one or more `/`-separated segments. `<file-path>` is relative to the skill root.
- "The final segment of `<skill-path>` MUST equal the skill's `name` as declared in its `SKILL.md` frontmatter."
- The first segment sits in the URI authority. It "SHOULD be a valid `reg-name`", and "clients MUST NOT attempt DNS or network resolution of it."
- "Servers SHOULD use the `skill://` URI scheme." Hosts "MUST NOT conclude that a resource is a skill merely because its URI carries a particular scheme."
- **Our URIs** (skill-path = `olive-advisory/<skill-name>`; `olive-advisory` is a namespace prefix, not a skill):
  - `skill://olive-advisory/olive-fly-treatment/SKILL.md`
  - `skill://olive-advisory/regional-treatment-calendar/SKILL.md`
  - `skill://olive-advisory/regional-treatment-calendar/calendar-table.md`
- Files are read with the standard `resources/read`. "No skill-specific read semantics are defined." "A skill's URI is directly readable via `resources/read` whether or not it appears in any listing." So skill files need **not** be in `resources/list`.
- Relative links in `SKILL.md` resolve against the skill root: `calendar-table.md` in `skill://olive-advisory/regional-treatment-calendar/SKILL.md` resolves to `skill://olive-advisory/regional-treatment-calendar/calendar-table.md`.
- Resource metadata: "`mimeType` SHOULD be `text/markdown`". `name` and `description` SHOULD come from the frontmatter.
- "A skill is always retrieved as individually addressable resources; this extension defines no packed or bundled retrieval form."
- Unknown resource returns `-32602`.
- Limits: servers "SHOULD NOT" exceed 512 files or 16 MiB per skill.

## 6. Frontmatter rules (Agent Skills spec)

- "`SKILL.md` MUST begin with YAML frontmatter containing at minimum the `name` and `description` fields."
- `name`: 1-64 chars, only `a-z`, `0-9` and `-`, no leading or trailing hyphen, no `--`, and it "Must match the parent directory name".
- `description`: 1-1024 chars, non-empty, "what the skill does and when to use it".
- Optional: `license`, `compatibility` (at most 500 chars), `metadata`, `allowed-tools` (experimental).
- `metadata`: "a map from string keys to string values". **So the version is written as a quoted string: `metadata: {version: "1.0.0"}`.**
- `metadata.version` is **not defined by either spec**. It is an author convention that SEP examples use (`"metadata": {"version": "2.1.0"}`). We use it as our human-readable version. Integrity and change detection come from the per-file digests.
- Body: keep it under 500 lines and about 5000 tokens. Reference files by relative path, one level deep.
- **Our startup validation (server fails loudly):** folder name == `frontmatter.name`, name matches `^[a-z0-9]+(-[a-z0-9]+)*$` and is at most 64 chars, description is non-empty and at most 1024 chars, every `metadata` value is a string, and `metadata.version` is present. Since STEP 10 (ours, not the spec's): no symlinks or junctions, files only at the skill root, no YAML aliases, and the 512-file / 16 MiB limits checked before reading (see `docs/security.md`).

## 7. Versioning and change detection

- **The spec has no change notification for skills** (no `list_changed`, no `notifications/skills/*`). "A host need not poll for changes."
- Detection works by re-fetching: re-call `skills/list` or `skills/get` and compare the entry's `resources` set (every `uri` + `digest`). "If a subsequent entry ... advertises a different set ... the host MUST treat the prior approval as revoked and re-prompt before loading or executing."
- Our server reads skills from disk **on every request** and keeps `ttlMs: 0`. So editing `metadata.version` and the text changes `frontmatter.metadata.version`, the `SKILL.md` digest and the size on the next `skills/list`, without a restart.

## 8. Integrity and security (host-side obligations our client demonstrates)

- "When a host retrieves a file listed in a skill's `resources`, it MUST verify the content against that entry's digest." A size mismatch is also a verification failure. "hosts MUST NOT use the unverified content."
- Frontmatter check: hosts "MUST parse its YAML frontmatter and compare it field-by-field against the entry's `frontmatter`". On any discrepancy the skill "MUST NOT be loaded".
- "Digests are unsigned and supplied by the same server ... Hosts MUST NOT treat a digest match as a security boundary."
- "Hosts MUST treat MCP-served skill content as untrusted model input." Tag it with the originating server, and identify servers by a host-assigned label, not `serverInfo.name`.
- "Hosts MUST NOT allow MCP-served skill content to cause host-side code execution without explicit per-skill user approval." Hosts "MAY gate loading behind per-skill or per-server user approval".
- Approval "MUST be bound to the entry's `resources` set (every `uri` and `digest`)". A changed set revokes it.
- `allowed-tools` "MUST be ignored for MCP-origin skills unless the user has explicitly approved that grant for that skill". **Frontmatter cannot widen permissions.**
- "a skill served by server A MUST NOT cause a `resources/read` against server B."
- Hosts "MUST NOT retrieve a skill's files ahead of need". While acting on a skill they resolve reads "only to URIs listed in that entry's `resources`".
- A `resources/read` of a `SKILL.md` that arrives by another route is not a "load".
- **Project safeguard (ours, not the spec's):** `record_treatment_plan` enforces a server-side dose cap and the pre-harvest interval, so unsafe skill text cannot make the server record an unsafe plan.

## 9. Python SDK status (verified locally, not just from web pages)

- PyPI latest: **`mcp` 2.3.0** (2026-10-02, `Requires-Python >=3.10`, depends on `mcp-types==2.3.0`). Verified with `pip index versions mcp`.
- SDK skills support (python-sdk PR #3485) was **merged 2026-10-11 but is not in any release**. Installed 2.3.0 has no `skills` module (`grep -ri skill` over `mcp/` and `mcp_types/` finds nothing).
- 2.3.0 **does** ship the generic SEP-2133 extension API:
  - Server: `mcp.server.extension.Extension` (with `identifier`, `settings()`, `methods()`, `resources()`, `tools()`) and `MethodBinding(method, params_type, handler, protocol_versions=None)`. `MCPServer(name, extensions=[...])` advertises `capabilities.extensions[identifier] = settings()`.
  - Base classes: `mcp_types.RequestParams`, `PaginatedResult`, `CacheableResult` (`ttl_ms`/`cache_scope`, emitted as `ttlMs`/`cacheScope`). Results get `resultType: "complete"` on 2026-07-28.
  - Client: `mcp.Client(StdioServerParameters(...))` in default `mode="auto"` probes `server/discover` and negotiates `2026-07-28`. Custom methods go through `client.session.send_request(Request subclass, ResultModel)`.
  - Resource templates: `@mcp.resource("skill://olive-advisory/{skill}/{file}")`.
- `capabilities.extensions` exists only in the 2026-07-28 types. Over the legacy `initialize` handshake (`2025-11-25`) the client sees `extensions = None`. **So our client must use the modern path** (`server/discover`); there is no `initialize` call in 2026-07-28.

## 10. Strategy decision: **(B) custom handlers on the SDK's extension API**

The released SDK (2.3.0) has no skills support, so strategy (A) is impossible without installing unreleased code from git `main`. We use (B), with no hand-written JSON-RPC layer:

1. `class SkillsExtension(Extension)` with `identifier = "io.modelcontextprotocol/skills"`, `settings() -> {}`, and `methods()` returning `MethodBinding`s for `skills/list` and `skills/get`.
2. Result models subclass `PaginatedResult, CacheableResult`, so `resultType`, `ttlMs` and `cacheScope` are emitted.
3. Skill files are served by a resource template `skill://olive-advisory/{skill}/{file}` that reads from disk on each call, and only files listed in the skill's manifest. Unknown files return `-32602`.
4. Pin `mcp==2.3.0` and `mcp-types==2.3.0`, with Python 3.13 (`py -3.13`).

**Feasibility proven 2026-11-27** with a throwaway prototype (not committed) over stdio:
```
protocol: 2026-07-28
caps.extensions: {'io.modelcontextprotocol/skills': {}} | resources: True
skills/list: {"_meta": {...serverInfo...}, "ttlMs": 0, "cacheScope": "private", "skills": [...], "resultType": "complete"}
resources/read: content of demo/SKILL.md
tools: ['ping']
```
We are not using the unreleased SDK code: pinning a git commit is fragile for a fresh-clone demo, and its API was still being renamed in review.

## 11. Unclear / to verify

1. **Our deviation from the brief's field list:** the brief asks for skills/list items with `name, description, version, uri`. The spec puts name, description and version inside `frontmatter` and adds `resources` (uri, digest, size). **We follow the spec.** The README shows a flattened view for readability.
2. ~~Error code for an unknown skill URI in our resource template.~~ **Resolved in STEP 6:** the handler raises
   `ResourceNotFoundError`, which the SDK maps to `-32602`. `skills/get` for an unknown URI raises
   `MCPError(INVALID_PARAMS)`. Both are covered by `tests/test_skills.py`.
3. ~~The resource template `{file}` with nested paths.~~ **Resolved in STEP 6:** `resources/read` only serves URIs
   that appear in the skill's manifest (an allow-list). An unlisted file, an unknown skill and `..%2F` traversal all return
   `-32602` (tested). Nested skill files are not supported by our template; our skills are flat.
4. **Host support:** implementations.md (self-reported) says Claude Code has `beta` support since **v2.1.331**. Installed here: **2.1.114**, which is older. VS Code Copilot has `beta` since 1.147. In STEP 7, check `claude --version` after an update and try it. Otherwise fall back to our spec-compliant client.
5. **`resultType` on the legacy handshake:** on `2025-11-25` the SDK drops `resultType`. We only claim compliance on `2026-07-28`.
6. **Extension is Beta:** field names may change. We pin to the beta spec as read on 2026-11-27.
7. **Frontmatter comparison "field-by-field":** we compare the parsed YAML dict to the listed `frontmatter` with `==` (after JSON round-trip). Whether type coercion (for example an unquoted `1.0` parsed as a float) is allowed is unclear, so we always quote metadata values.

## Sources

- SEP-2640 text: https://modelcontextprotocol.io/seps/2640-skills-extension.md
- Extension overview (current): https://modelcontextprotocol.io/extensions/skills/overview.md
- Beta spec: https://github.com/modelcontextprotocol/ext-skills/blob/main/specification/beta/skills.mdx
- Decisions log: https://github.com/modelcontextprotocol/ext-skills/blob/main/docs/decisions.md
- Implementations list: https://github.com/modelcontextprotocol/ext-skills/blob/main/docs/implementations.md
- Client matrix: https://modelcontextprotocol.io/extensions/client-matrix.md
- Agent Skills spec: https://agentskills.io/specification
- Python SDK skills PR (merged, unreleased): https://github.com/modelcontextprotocol/python-sdk/pull/3485
- Python SDK extensions doc: https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/advanced/extensions.md
- PyPI `mcp`: https://pypi.org/project/mcp/ (checked locally with `pip index versions mcp` and by installing 2.3.0)
