# olive-advisory-mcp

Skills over MCP (SEP-2640) pilot for Tunisian olive-farm advisory. CS586 "AI for Emergent Applications".

> All agronomic values in this repo are **illustrative mock values, not official guidance**.

## Overview
TODO (STEP 12)

## Team
TODO: team member names

## AI tools used
TODO (STEP 12)

## Install
```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run
```powershell
# MCP server over stdio (validates both skills at startup, exits with code 2 if one is invalid)
.venv\Scripts\python.exe server.py

# Spec-compliant client: starts the server, connects (protocol 2026-07-28), checks the capability,
# calls skills/list, skills/get and resources/read, and verifies digest/size/frontmatter of every file
.venv\Scripts\python.exe client.py --json-out docs\skills_list_output.json

# Tests
.venv\Scripts\python.exe -m pytest -q

# Optional: live weather (Open-Meteo, falls back to data/weather_snapshot.json). The default is mock data.
$env:OLIVE_WEATHER_SOURCE = "live"
```

## skills/list output
Real output of `client.py`, saved in [docs/skills_list_output.json](docs/skills_list_output.json).
The full walkthrough (skills/get, resources/read and verification) is in
[docs/client_walkthrough_output.txt](docs/client_walkthrough_output.txt).

```
resultType=complete ttlMs=0 cacheScope=private
name                          version   files  fingerprint  uri
olive-fly-treatment           1.0.0     1      sha256:7e43ae54a4f0  skill://olive-advisory/olive-fly-treatment/SKILL.md
regional-treatment-calendar   1.0.0     2      sha256:5f9d70a05a05  skill://olive-advisory/regional-treatment-calendar/SKILL.md
```

`fingerprint` is computed by the client (a hash over the sorted `uri:digest` set). It is not a protocol field.

```json
{
  "_meta": {
    "io.modelcontextprotocol/serverInfo": {
      "name": "olive-advisory",
      "version": ""
    }
  },
  "ttlMs": 0,
  "cacheScope": "private",
  "resultType": "complete",
  "skills": [
    {
      "uri": "skill://olive-advisory/olive-fly-treatment/SKILL.md",
      "frontmatter": {
        "name": "olive-fly-treatment",
        "description": "Decide whether, when and how to treat an olive orchard against olive fruit fly (Bactrocera oleae) in Tunisia, using the orchard profile, weekly trap counts, the regional weather forecast and the pre-harvest interval, then record the plan and write an adviser-facing recommendation. Use when asked \"should I spray\", \"treat olive fly\", \"is a treatment justified\", or for any olive fly treatment decision for an orchard_id.",
        "metadata": {
          "version": "1.0.0",
          "owner": "regional-olive-advisory-unit"
        }
      },
      "resources": [
        {
          "uri": "skill://olive-advisory/olive-fly-treatment/SKILL.md",
          "digest": "sha256:cfb966053626f21e2616d720bb59f11ec053cde88af7259e612d8f64d698aa51",
          "size": 5155
        }
      ]
    },
    {
      "uri": "skill://olive-advisory/regional-treatment-calendar/SKILL.md",
      "frontmatter": {
        "name": "regional-treatment-calendar",
        "description": "Answer olive fruit fly calendar questions for Tunisian olive regions (Sfax, Sidi Bouzid, Kairouan, Zaghouan, Beja, Zarzis) by variety, such as when to install traps and start monitoring, when the main fly-risk window is, and when the typical harvest window starts, using the bundled calendar-table.md. Use for \"when should I start monitoring\", \"when is the risk period\", \"when is harvest\" or \"latest spray date before harvest\" questions.",
        "metadata": {
          "version": "1.0.0",
          "owner": "regional-olive-advisory-unit"
        }
      },
      "resources": [
        {
          "uri": "skill://olive-advisory/regional-treatment-calendar/SKILL.md",
          "digest": "sha256:d2168bccbfe393a7ef220fdb6308ac98036f5a660d05b057704a9e8a032cb653",
          "size": 2547
        },
        {
          "uri": "skill://olive-advisory/regional-treatment-calendar/calendar-table.md",
          "digest": "sha256:993a5bf5883c818215b0f3e46b43c37e474510abc034ae81c5877efc672c241c",
          "size": 1827
        }
      ]
    }
  ]
}
```

## Host test (Claude Code 2.1.332)
```powershell
$env:OLIVE_TRACE_FILE = "docs\host_test\interactive_trace.log"   # optional: server logs each skills request
claude --strict-mcp-config --mcp-config demo/claude-code-mcp.json
# in the session: /mcp, then /olive-advisory:regional-treatment-calendar When should I start monitoring olive fly in Sfax for Chemlali?
```
- **Interactive session** ([docs/host_test/claude_interactive.txt](docs/host_test/claude_interactive.txt)): `/mcp` shows
  `olive-advisory` connected with 4 tools. Both skills appear as `/olive-advisory:<skill-name>` commands. Invoking the
  calendar skill gives the Sfax/Chemlali dates from `calendar-table.md` (1 Jun; 15 Sep - 15 Nov; 15 Nov - 31 Jan).
  The server trace ([docs/host_test/interactive_trace.log](docs/host_test/interactive_trace.log)) records
  `skills/list`, then `resources/read` of `SKILL.md` and `calendar-table.md`.
- **Headless `claude -p`** ([docs/host_test/claude_p_headless.txt](docs/host_test/claude_p_headless.txt)): the server
  connects and its 4 tools are available, but no skills are loaded. The Claude Code docs say MCP skills are not
  supported in `-p` mode.

## Version-bump demo
```powershell
.venv\Scripts\python.exe demo\version_bump_demo.py --out docs\version_bump_output.txt
```
The demo opens **one** stdio session to `server.py`. It edits a temporary copy of `skills/`, served through
`OLIVE_SKILLS_DIR`, so the repo is never changed. Saved output:
[docs/version_bump_output.txt](docs/version_bump_output.txt).

1. `skills/list` shows `regional-treatment-calendar` **1.0.0**. The host verifies both files and records an approval
   bound to the entry's resources set (every `uri` + `digest`), as the spec requires.
2. The advisory unit publishes **1.1.0** while the server keeps running. It sets `metadata.version` to `"1.1.0"` and adds
   a changelog line to `SKILL.md`. In `calendar-table.md`, the Sfax / Chemlali monitoring start moves from 1 Jun to 20 May.
3. On the same session, `skills/list` returns 1.1.0 with new digests for both files. No restart is needed: the server
   reads skills from disk on every request and sends `ttlMs: 0`.
   - `regional-treatment-calendar`: the resources set changed, so the approval is revoked and the user must be asked again.
   - `olive-fly-treatment`: nothing changed, so its approval is kept.
4. The new table fails verification against the 1.0.0 manifest. It passes against the 1.1.0 manifest.

```
regional-treatment-calendar  version 1.1.0  fingerprint sha256:19d80748797f
  SKILL.md            2662 B  sha256:83b061d8cdf252c5...
  calendar-table.md   1828 B  sha256:bec4bc68bebe944a...
  olive-fly-treatment          1.0.0 -> 1.0.0: approval kept
  regional-treatment-calendar  1.0.0 -> 1.1.0: resources set changed ['SKILL.md', 'calendar-table.md'] -> approval REVOKED, re-prompt user
```
The spec has no change notification for skills. Hosts see an update by fetching `skills/list` or `skills/get` again and
comparing digests. `metadata.version` is only a human-readable label: change detection comes from the per-file digests.
All dates are illustrative mock values, not official guidance.

## Evaluation
TODO (STEP 9)

## Security
TODO (STEP 10 / 12)

## Repo layout
See [AGENTS.md](AGENTS.md). Finalized in STEP 12.

## Limitations
TODO (STEP 12)
