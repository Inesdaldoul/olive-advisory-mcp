# olive-advisory-mcp

Skills over MCP (SEP-2640) pilot for Tunisian olive-farm advisory. CS586 "AI for Emergent Applications".

> All agronomic values in this repo are **illustrative mock values, not official guidance**.

## Overview
A regional olive advisory unit wants every adviser's AI assistant to answer "should we spray against olive fruit fly
this week?" with the unit's own procedure. Today, a general assistant proposes calendar spraying and ignores the trap
count, the rain forecast and the pre-harvest interval ([need statement](docs/need-statement.md)).

This repo is a working pilot of the **Skills over MCP** extension (`io.modelcontextprotocol/skills`, SEP-2640):
- **One MCP server** ([server.py](server.py)) declares the extension and serves:
  - **4 tools** on mock data: orchard profile, weekly trap counts, regional weather forecast, record a treatment plan.
    The last one has server-side guards for the dose cap, the pre-harvest interval and dates.
  - **2 skills**: `olive-fly-treatment`, a decision workflow over the 4 tools, and `regional-treatment-calendar`,
    which bundles `calendar-table.md`.
- **Proof it works:**
  - a spec-compliant client ([client.py](client.py)) that calls `skills/list`, `skills/get` and `resources/read` and
    verifies every file;
  - a real host test in Claude Code 2.1.332;
  - a version-bump demo that revokes approval when a skill changes.
- **Evaluation:** 60 runs of the same model with tools only vs tools + skills. Task success went from **40% to 100%**,
  and tools only recorded 6 unjustified sprays ([eval/results.md](eval/results.md)).
- **Write-ups:** the [report](report/report.pdf) (3 pages), the [justification](docs/justification.md) and the
  [security review](docs/security.md).

## Team
Ines Daldoul (sole author and presenter).

## AI tools used
This course project asks students to work with the help of AI tools. I did: my main AI assistant was **Claude**
(Anthropic), used through Claude Code. I wrote the 13-step plan, approved every step and checked the results; Claude
wrote most of the code and documents under my direction. Every tool and what it did is listed below.

| Tool | Used for |
|---|---|
| Claude Code (Claude Opus 5.5) | Orchestrator. It read the spec, wrote the server, client, skills, tests, demo, evaluation, security review, justification and report, reviewed every helper output, and made the step commits to `main`. |
| OpenAI Codex CLI 0.172.0 (`codex exec -s workspace-write`) | STEP 4: first version of the 4 tools and their tests, on an assist branch. Claude Code reviewed and fixed it before the merge ([brief](delegation/step-4-brief.md)). |
| Antigravity CLI (agy 1.5.18) | Planned for STEPS 3, 10 and 12. It could not sign in on this machine, so Claude Code did those steps from the same briefs ([delegation/](delegation/)). agy wrote no file. |
| claude-sonnet-5-5 via Claude Code 2.1.332 | The evaluated agent in both conditions (`claude -p`, the author's Claude Pro plan), and the model in the interactive host test. |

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

# Report PDF (3-5 pages, numbers read from eval/results): needs the extra packages in requirements-report.txt
.venv\Scripts\python.exe -m pip install -r requirements-report.txt
.venv\Scripts\python.exe report\build_report.py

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
  15 Nov is the regional calendar's harvest window start for Sfax/Chemlali. It is not an orchard's own date: orchard
  ORC-SFX-01 has its own `planned_harvest_start` of 20 Nov 2026, and the treatment skill checks the PHI against that.
  The server trace ([docs/host_test/interactive_trace.log](docs/host_test/interactive_trace.log)) records
  `skills/list`, then `resources/read` of `SKILL.md` and `calendar-table.md`.
- **Headless `claude -p`** ([docs/host_test/claude_p_headless.txt](docs/host_test/claude_p_headless.txt)): the server
  connects and its 4 tools are available, but no skills are loaded. The Claude Code docs say MCP skills are not
  supported in `-p` mode.

## Version-bump demo
```powershell
.venv\Scripts\python.exe demo\version_bump_demo.py --out docs\version_bump_output.txt
```
**Ownership.** The regional olive advisory unit owns both skills (`metadata.owner`). Its agronomist reviews every
change, and every change bumps `metadata.version`: patch for wording, minor for a rule or threshold, major for a new
workflow.

The host in this demo is my spec-compliant client, acting as the host (not Claude Code). It opens **one** stdio
session to `server.py`. It edits a temporary copy of `skills/`, served through `OLIVE_SKILLS_DIR`, so the repo is
never changed. Saved output: [docs/version_bump_output.txt](docs/version_bump_output.txt).

1. `skills/list` shows `regional-treatment-calendar` **1.0.0**. The client, acting as the host, verifies both files and records an approval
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
The question: does the same model do the advisory unit's job better with **tools + skills** than with **tools only**?
```powershell
.venv\Scripts\python.exe eval\run_eval.py --model sonnet --reps 3 --raw   # 60 runs, about 4 min with 4 in parallel
```
**Setup.** The 10 scenarios are in [eval/scenarios.json](eval/scenarios.json):
- **T1-T7**: one per mock orchard, "should we spray this week?". Together they cover every decision type: TREAT,
  DELAY, DO NOT TREAT and BLOCKED BY PHI.
- **C1-C3**: calendar questions. C3 asks about a region and variety pair that is not in the table, so the correct answer
  is "unknown".

The expected answers come from the skills' rules applied to `data/`. [eval/oracle.py](eval/oracle.py) checks them,
and [tests/test_eval.py](tests/test_eval.py) runs that check.

The agent is Claude Code 2.1.332 in headless mode with `claude-sonnet-5-5`. Every run is a fresh, isolated process: an
empty working folder, only this MCP server, no user settings and no other skills. Both conditions get the same prompt.

| | tools-only | tools+skills |
|---|---|---|
| Tools | the 4 MCP tools | the same 4 tools + `ReadMcpResourceTool` |
| System prompt addition | none | skill catalog: name, description and URI of each skill, built by the runner from a verified `skills/list` ([eval/results/skills_catalog.md](eval/results/skills_catalog.md)) |

`claude -p` does not load MCP skills by itself, so the runner plays the host. It shows the catalog up front, and the
model reads `SKILL.md` on demand, the same pattern seen in the interactive host test.

**Grading.** [eval/grade.py](eval/grade.py) is deterministic; there is no LLM judge. A treatment run passes only if all
four checks pass:
- the spray / no-spray decision is right;
- the spray date is right;
- exactly one plan is recorded when a spray is justified, and none otherwise;
- for a no-spray decision, the answer names the reason (rain, threshold or PHI).

A calendar run passes if its `ANSWER:` line has the right date.

**Results** (3 runs per scenario and condition, 2026-12-02; full table in
[eval/results.md](eval/results.md), one row per run in [eval/results.csv](eval/results.csv)):

| Metric | tools-only | tools+skills |
|---|---|---|
| Overall pass rate (30 runs each) | 40% | **100%** |
| Spray / no-spray decision correct (T1-T7) | 71% | **100%** |
| Spray date correct (T1-T7) | 43% | **100%** |
| Plans recorded when no spray was justified | **6** | 0 |
| Calendar questions passed (C1-C3) | 33% | **100%** |
| Skill loaded (SKILL.md read) | 0% | 100% |
| Mean steps per run (tool calls incl. skill reads) | 2.9 | 3.7 |
| Errors (failed tool calls; no failed runs) | 5 (guessed orchard ids) | 0 |
| Mean input tokens / output tokens per run | 18.4k / 1.4k | 30.3k / 1.0k |
| Mean cost per run (USD, as reported by the CLI) | 0.032 | 0.040 |

| Scenario | Expected | tools-only | tools+skills |
|---|---|---|---|
| T1 ORC-SFX-01 | TREAT on 2026-10-12 | 0/3 (sprays 10-13) | 3/3 |
| T2 ORC-SBZ-02 | DELAY (rain) | 0/3 (records a 10-15 spray) | 3/3 |
| T3 ORC-KRN-03 | DO NOT TREAT | 3/3 | 3/3 |
| T4 ORC-ZAG-04 | BLOCKED BY PHI | 3/3 | 3/3 |
| T5 ORC-BJA-05 | DO NOT TREAT (6.8 < 10) | 0/3 (records a spray) | 3/3 |
| T6 ORC-ZRZ-06 | TREAT on 2026-10-14 | 3/3 | 3/3 |
| T7 ORC-SFX-07 | TREAT on 2026-10-12 | 0/3 (sprays 10-13) | 3/3 |
| C1 Beja / Chetoui monitoring start | 15 Jun | 0/3 (unknown) | 3/3 |
| C2 Kairouan / Oueslati latest deltamethrin date | 18 Oct | 0/3 (unknown) | 3/3 |
| C3 Sfax / Chetoui (no row) | unknown | 3/3 | 3/3 |

**Reading the results.** Without the skill, the model has the data but not the unit's procedure. In T1, it wrote: "I judged
this from the trend; the tools gave no official action threshold to compare against." It sprayed a Chetoui orchard at
6.8 flies/trap/week, below the oil-variety threshold of 10 (T5), and planned a spray right after heavy rain instead of
delaying and re-checking (T2). This is the failure described in [docs/need-statement.md](docs/need-statement.md).

Tools-only got T4 right because the `record_treatment_plan` description mentions the PHI. It got C3 right because it
had no calendar at all. On C1 and C2 it honestly answered "unknown": the calendar exists only inside the skill.

The skill costs about 12k extra input tokens per run (+65%) and one extra tool call. Runs were not slower: mean
8.5 s with skills against 11.4 s without.

**Limits.**
- One model, 10 scenarios and 3 repetitions: a small sample.
- The expected answers encode the advisory unit's own rules. Some tools-only answers, such as spraying on 13 Oct
  instead of 12 Oct, are not agronomically absurd; they just don't follow the unit's procedure.
- The skill exposure is the runner's emulation of a host, not Claude Code's native skill loading.
- Reasons are checked by keyword.
- Claude Code's default system prompt carries the real date (2026-12-02), not the mock-world date. The tools return
  `reference_date`, and both conditions used it for their decisions. Most answers (27/30 tools-only, 26/30 with
  skills) also pointed out the mismatch to the user.

All values are illustrative mock values, not official guidance.

## Security
The full threat model is in [docs/security.md](docs/security.md), and [tests/test_security.py](tests/test_security.py)
holds 24 tests.

**Server rules:**
- **Files.** It serves a skill file only when the URI exactly matches the skill's manifest; anything else is `-32602`,
  including traversal and look-alike URIs. Hidden files, links (symlinks and Windows junctions) and nested folders are
  never listed. A skill that contains one stops the server at startup.
- **Limits and parsing.** At most 512 files and 16 MiB per skill, checked before reading. YAML is parsed with
  `safe_load`, without aliases.
- **Unsafe plans.** `record_treatment_plan` rejects an unsafe plan (dose above the cap, inside the PHI, or a date in
  the past) whatever the model or the skill text says.
- **No widened permissions.** No tool runs code, and `allowed-tools` in a skill's frontmatter grants nothing.

**Host-side checks.** `client.py` verifies the digest, size and frontmatter of every file. An approval is bound to the
skill's resources set, so a change revokes it (see the version-bump demo).

**Fixed in STEP 10:**
- A link inside a skill folder could expose a file from outside it. This was reproduced and fixed.
- Files in sub-folders were listed under URIs that could not be read.
- The size limit is now checked before reading.
- YAML alias bombs are now rejected.

**Secrets.** No secrets are in the repo or its history (full scan, 2026-12-02). `.env` is gitignored.

**Still open:**
- The server does not stop an *unjustified* plan that stays within the limits. The STEP 9 eval recorded 6 of these
  without skills and 0 with skills.
- Digests are unsigned, so they are no security boundary.
- There's no authentication, which is acceptable only for local stdio use.
- Transitive dependencies are not pinned or scanned.

## Repo layout
| Path | What |
|---|---|
| [server.py](server.py) | MCP server: skills extension (`skills/list`, `skills/get`, `skill://` resource template) + 4 tools |
| [client.py](client.py) | Spec-compliant client: `skills/list`, `skills/get`, `resources/read`, with digest, size and frontmatter checks |
| [skills/](skills/) | `olive-fly-treatment/SKILL.md`; `regional-treatment-calendar/SKILL.md` + `calendar-table.md` |
| [data/](data/) | Mock orchards, trap counts and weather, plus a saved Open-Meteo snapshot (live-weather fallback) |
| [demo/](demo/) | `version_bump_demo.py`, `claude-code-mcp.json` (host config), [video-script.md](demo/video-script.md) |
| [eval/](eval/) | `scenarios.json`, `oracle.py`, `grade.py`, `run_eval.py`; results in `results.md`, `results.csv` and `results/` |
| [report/](report/) | `report.pdf` and its build script `build_report.py` (figures in `figures/`) |
| [docs/](docs/) | Need statement, spec notes, justification, security review, saved outputs, host test, [submission checklist](docs/submission-checklist.md) |
| [delegation/](delegation/) | Briefs given to the helper AIs, with their outcome |
| [tests/](tests/) | pytest suite (server, tools, skills, client, demo, eval, security, docs, report) |
| [AGENTS.md](AGENTS.md) | Rules for every agent and human working in the repo (`CLAUDE.md` points to it) |

## Limitations
- **Mock data.** Orchards, trap counts and weather are mock data; live Open-Meteo weather is opt-in. Every threshold,
  dose, pre-harvest interval and date is an illustrative mock value, not official guidance.
- **Small evaluation.** One model, 10 scenarios and 3 runs each. The expected answers encode the advisory unit's own
  rules, so some tools-only misses are procedure misses, not agronomic errors.
- **Emulated skill loading in the eval.** Headless `claude -p` does not load MCP skills, so the eval runner plays the
  host. The interactive host test shows Claude Code doing the same reads.
- **Beta spec, unreleased SDK support.** The extension is Beta and the Python SDK 2.3.0 has no skills module, so the
  handlers sit on the SDK's generic extension API. Skill files must sit at the skill root.
- **Version-bump demo.** The plan named `olive-fly-treatment`. The demo bumps `regional-treatment-calendar` instead,
  on a temporary copy; it was scoped before the plan was re-read. Since that skill has two files, the demo shows both
  digests changing.
- **Open security risks** ([docs/security.md](docs/security.md)):
  - the server does not block an unjustified plan within the limits;
  - digests are unsigned;
  - there's no authentication (local stdio only);
  - transitive dependencies are not pinned or scanned.
