# AGENTS.md

Rules for every AI agent (Claude Code, Codex, Antigravity) and human working in this repo.

## Project
`olive-advisory-mcp`: an MCP server for Tunisian olive-farm advisory that declares the
Skills extension (`io.modelcontextprotocol/skills`, SEP-2640). It provides mock-data tools and two skills,
plus an evaluation (skills vs tools only). Course: CS586 "AI for Emergent Applications".

## Layout
| Path | What |
|---|---|
| `server.py` | MCP server: tools + skills extension (`skills/list`, `skills/get`, `skill://` resources) |
| `client.py` | Spec-compliant mini client: connects over stdio, calls `skills/list`, `skills/get`, `resources/read` |
| `data/` | Mock data: `orchards.json`, `pest_traps.json`, `weather.json`; `weather_snapshot.json` (live-weather fallback) |
| `skills/<name>/SKILL.md` | Skills. The folder name MUST equal the frontmatter `name`. Files sit at the skill root; no symlinks or junctions, no YAML aliases (the server refuses to start otherwise) |
| `skills/regional-treatment-calendar/calendar-table.md` | Supporting file bundled with skill A |
| `tests/` | pytest tests |
| `eval/` | Evaluation: `scenarios.json`, `oracle.py`, `grade.py`, `run_eval.py`; `results.md`, `results.csv`, `results/` |
| `demo/` | Version-bump demo, video script |
| `docs/` | Need statement, spec notes, justification, security review, saved proofs, submission checklist |
| `delegation/` | Briefs given to helper AIs |
| `report/` | `report.pdf` and `build_report.py` (extra packages: `requirements-report.txt`) |

## Rules
1. **Illustrative mock values.** Every agronomic number (thresholds, doses, pre-harvest intervals, calendar
   dates, trap counts, weather) is illustrative, not official guidance. Label it "illustrative mock values"
   in data files (`_note`), skill text and the report.
2. **Never commit secrets.** No `.env`, API keys or tokens. `.env.example` holds placeholders only.
3. **All spec facts come from `docs/spec-notes.md`.** Do not invent method names, fields or URI rules. If
   something is missing there, stop and ask; do not guess.
4. **Only Claude Code commits to `main`.** Helper AIs (Codex, Antigravity) only write files on an
   `assist/step-N-<helper>` branch. They never run git and never touch files outside their brief.
5. Python 3.13 in `.venv`, typed code, tests with pytest. Commands must work in Windows PowerShell.

## Commands
```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pytest -q
```
