# Security review and threat model (STEP 10)

Scope: `server.py` (MCP server: skills extension + 4 tools), `client.py` (host-side checks), `demo/`, and
`eval/run_eval.py` (runs Claude Code headless). Spec rules quoted here come from [spec-notes.md](spec-notes.md)
section 8. Review date: 2026-12-02. All agronomic values are illustrative mock values, not official guidance.

**Trust model.** The server runs locally over stdio and is started by the host, for one user. Skill files and data
files are written by the advisory unit, the server operator. Everything a model reads (skill text and tool results) is
untrusted model input for the host. The server never runs code that comes from skills.

## Fixed in this step

| # | Finding | Before | After | Evidence |
|---|---|---|---|---|
| F1 | **A link inside a skill leaked files from outside it.** `rglob` + `is_file()` followed symlinks and Windows junctions. | Reproduced: a junction `demo-skill/data` pointing to an outside folder put `data/secret.txt` in the manifest, with its digest and size. `resources/read skill://olive-advisory/demo-skill/data%2Fsecret.txt` returned the file content. | A skill folder that is a link or junction, or any link inside one, is a validation error. The server refuses to start (exit code 2). | `test_linked_folder_inside_a_skill_is_rejected`, `test_linked_skill_folder_is_rejected`, `test_startup_fails_loudly_on_a_link` |
| F2 | **Listed URIs a client could not read.** The resource template serves one path segment, so a file in a sub-folder was listed under a URI that returned "unknown resource". It was reachable only through a `%2F` form. | Nested files listed but not readable at their listed URI. | Files must sit at the skill root (validation error otherwise). Every listed URI is readable. | `test_nested_files_rejected_so_every_listed_uri_is_readable` |
| F3 | **The size limit was checked after reading.** The 16 MiB per-skill limit (spec: servers "SHOULD NOT" exceed it) was checked after every file had been read into memory. | All bytes read first. | Sizes are checked with `stat()` before anything is read. | `test_oversized_skill_rejected_before_reading` |
| F4 | **YAML alias bomb.** `yaml.safe_load` allows anchors and aliases. A few lines of frontmatter can expand exponentially when rendered to JSON for `skills/list`. | Accepted. | YAML aliases in frontmatter are a validation error. | `test_yaml_alias_bomb_rejected` |

## Threat model

| Threat | Where | Mitigation | Evidence | Residual risk |
|---|---|---|---|---|
| Read an unlisted file or traverse out of a skill (`../`, `%2F`, `%2E%2E`, `\`, drive paths, case variants, another namespace) | `resources/read` | The server serves a URI only if it **exactly** matches an entry of that skill's manifest. Anything else returns `-32602`. | `test_traversal_and_lookalike_uris_are_rejected` (9 variants), `test_read_unlisted_file_is_rejected` | None known. |
| Links escaping the skill folder | skill loading | F1 | see F1 | A link created after validation and before a read (needs write access to `skills/`, the operator's folder). |
| Hidden or cache files served (`.env`, `.git/`, `__pycache__`) | skill loading | Hidden and cache paths are never listed, so never served. | `test_hidden_and_cache_files_are_never_listed_or_served` | None known. |
| Resource exhaustion through large skills | skill loading | At most 512 files and 16 MiB per skill (F3), checked before reading. | `test_oversized_skill_rejected_before_reading`, `test_too_many_files_rejected` | Skills are re-read on every request (by design, `ttlMs: 0`); fine for a local server. |
| Malicious YAML | frontmatter | `yaml.safe_load` (no Python object tags) and no aliases (F4). The frontmatter must be a mapping. | `test_yaml_python_tags_are_not_executed`, `test_yaml_alias_bomb_rejected` | None known. |
| Tampered or changed skill content | host side | `client.py` verifies size, SHA-256 digest and frontmatter before use, and reads only URIs in the manifest. An approval is bound to the resources set, and a changed set revokes it. | `test_tampered_manifest_is_refused`, [version-bump demo](version_bump_output.txt) | The spec says digests are unsigned and come from the same server: "Hosts MUST NOT treat a digest match as a security boundary." Integrity rests on trusting the server operator. |
| Skill text as prompt injection | host / model | The server exposes no tool that runs code, reads files or reaches the network on request. `allowed-tools` in frontmatter is passed through verbatim and grants nothing. The eval host labels skill content with its origin server and gives the model only the 4 MCP tools + `ReadMcpResourceTool`. | `test_allowed_tools_in_frontmatter_adds_no_tool`, `test_conditions_differ_only_in_skill_access` | A malicious or wrong skill can still mislead the **advice text**. Mitigation: a human adviser reviews the recommendation. Every number is labelled as a mock value. |
| Unsafe treatment plan (dose above the cap, inside the PHI, date in the past) | `record_treatment_plan` | Server-side guards reject the plan whatever the model or the skill says. | `test_injected_unsafe_plan_is_refused_by_the_server`, `test_rejected_treatment_plans`, `test_phi_boundary_is_allowed` | None for these three rules. |
| **Unjustified** plan within the limits (for example a spray below the trap threshold) | `record_treatment_plan` | The skill's decision rules. In the STEP 9 eval, 6 of the 12 tools-only runs that should not spray recorded a plan; with skills, 0 of 12. | [eval/results/summary.md](../eval/results/summary.md) | **Open.** The server does not check the threshold or the rain rule. See "Production" below. |
| Bad tool input | tools | Unknown orchard or region, out-of-range `weeks`/`days`, non-finite or non-positive dose, and malformed dates all raise `ToolError`; no raw exception escapes. | `tests/test_tools.py` | Error messages list the known orchard ids (acceptable for mock data). |
| Secrets in the repo | repo | `.env` is gitignored, and `.env.example` holds an empty placeholder. On 2026-12-02 the full git history (all commits, all diffs) was scanned for key and token patterns and for `.env`/`.pem`/credential files: no hits. | `test_no_secrets_in_tracked_files`, `test_gitignore_covers_secrets_and_venv`, `test_env_example_has_placeholder_only` | Pattern-based scan only. |
| Live weather (network) | `get_weather_forecast` | Off by default (`OLIVE_WEATHER_SOURCE=live` turns it on). Fixed HTTPS host (`api.open-meteo.com`), region from an allowlist (no caller-controlled URL, so no SSRF), 10 s timeout, values coerced to numbers, fallback to a saved snapshot. | `test_weather_live_and_snapshot`, `test_open_meteo_parser` | Response size is not capped. The data is trusted as far as TLS goes. |
| Operator switches | env vars | `OLIVE_SKILLS_DIR` (demo) and `OLIVE_TRACE_FILE` (host test) are set by whoever starts the server. The trace logs only method + URI, never content. | `test_skills_dir_env_override`, `test_trace_file_records_skill_requests` | Whoever controls the server's environment controls what it serves (expected for a local server). |
| No authentication | transport | stdio only: the server is a child process of one host and one user. The treatment log is in memory, per process. | - | An HTTP deployment needs authentication and per-user authorization. |
| Eval runner (`claude -p`) | `eval/run_eval.py` | Each run: empty temp working folder, `--strict-mcp-config` (this server only), `--setting-sources ""`, `--disable-slash-commands`, built-in tools none (or only `ReadMcpResourceTool`), an explicit `--allowedTools` list, no permission bypass. The prompt goes through stdin, so no shell quoting of user text on Windows. | `test_conditions_differ_only_in_skill_access` | The runs use the user's Claude Code account. |
| Dependencies | `requirements.txt` | Direct dependencies are pinned (`mcp==2.3.0`, `mcp-types==2.3.0`, `PyYAML==6.0.4`, `pytest==9.2.0`). | - | Transitive dependencies are not pinned, and no vulnerability scanner (for example `pip-audit`) was run: it is not installed here and installing it needs network access. |

## Host-side spec obligations and where this repo meets them

| Spec rule (spec-notes section 8) | Where |
|---|---|
| Verify each file against its digest; do not use unverified content | `client.read_verified` (digest + size); the eval runner verifies every `SKILL.md` before offering a skill |
| Parse the frontmatter and compare it field by field | `client.read_verified` |
| Treat skill content as untrusted model input, tagged with its server | eval catalog: "Skill content is served by olive-advisory ..." |
| No host-side code execution from skill content without approval | no code-executing tool anywhere in the eval or the server |
| Approval bound to the resources set; a changed set revokes it | `demo/version_bump_demo.py` |
| `allowed-tools` ignored for MCP-origin skills unless approved | nothing grants it (`test_allowed_tools_in_frontmatter_adds_no_tool`) |
| Reads only to URIs in the entry's `resources`; no cross-server reads | `client.read_verified` refuses other URIs; one server per run in the eval |
| Do not fetch skill files ahead of need | eval: the model reads `SKILL.md` on demand. `client.py` reads every file on purpose: it is a verification tool, not an agent host. |

## Production: what we would add

1. Enforce the decision rules on the server (trap threshold, rain window) or require a human approval before
   `record_treatment_plan`. This closes the open "unjustified plan" risk.
2. Sign skills (for example a signature over the manifest by the advisory unit) so hosts can trust more than the
   unsigned digests.
3. Authentication and per-user authorization for any non-stdio transport. Persist the treatment log with an audit trail.
4. Lock all dependencies with hashes, and run a vulnerability scanner in CI.
5. Cap the size of live weather responses, and generic error messages that don't list known ids.
