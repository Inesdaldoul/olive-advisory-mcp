# Demo video script (3:00 max)

Presenter: Ines Daldoul. Record the screen (VS Code + its PowerShell terminal) with voice-over.
All agronomic values shown are illustrative mock values, not official guidance. Say this once, at 0:00.

## Before recording (not filmed)
```powershell
cd "<path to>\olive-advisory-mcp"
.venv\Scripts\python.exe -m pytest -q          # expect: all passed
.venv\Scripts\python.exe client.py > $null      # warm-up: first start is slower
```
- Rehearse 1:20 once in Claude Code. The first time Claude calls an `olive-advisory` tool, Claude Code may ask for
  permission. Allow it, and allow it again on camera if asked. Each Claude Code session starts its own server, so the
  treatment log is empty again on camera.
- If Claude Code asks whether you trust the folder, answer **Yes** during the rehearsal, not on camera.
- Open in VS Code tabs: `docs/need-statement.md`, `server.py` (scroll to `class SkillsExtension`),
  `skills/olive-fly-treatment/SKILL.md`, `eval/results.md`, `report/report.pdf` (page 2).
- Terminal font size 16+, window maximized, notifications off.
- Harvest dates at 1:20: if the answer shows harvest from 2026-11-20, that is ORC-SFX-01's own
  `planned_harvest_start`. 15 November is the regional calendar's harvest window start for Sfax/Chemlali, not this
  orchard's date.

## Shot list

| Time | Shot | On screen | Say |
|---|---|---|---|
| 0:00-0:20 (20 s) | **Need** | `docs/need-statement.md` | "Olive advisers in Tunisia ask an AI: should I spray against olive fly this week? A general assistant suggests calendar spraying and ignores trap counts, rain and the pre-harvest interval. The regional advisory unit has the procedure. Skills over MCP lets it ship the procedure with its data tools. All numbers here are illustrative mock values." |
| 0:20-0:50 (30 s) | **Architecture** | README Overview, then `server.py` at `class SkillsExtension`, then the `skills/` tree | "One MCP server. It declares the skills extension, io.modelcontextprotocol/skills. Four tools on mock data: orchard profile, trap counts, weather, and record a plan, with a server-side dose and PHI guard. Two skills: a treatment workflow over those tools, and a regional calendar that bundles a table file. Skill files are served as skill:// resources, and only if they are in the manifest." |
| 0:50-1:20 (30 s) | **skills/list live** | Terminal: `.venv\Scripts\python.exe client.py` and scroll the output | "This spec-compliant client connects on protocol 2026-07-28 and checks the capability. skills/list returns both skills, with version, files and per-file SHA-256 digests. Then skills/get and resources/read: every file is verified for size, digest and frontmatter before use. An unknown skill gets error -32602." |
| 1:20-2:10 (50 s) | **Skill workflow in action** | Terminal: `claude --strict-mcp-config --mcp-config demo/claude-code-mcp.json`, then type `/mcp` (show `olive-advisory`, 4 tools), Esc, then `/olive-advisory:olive-fly-treatment Should we spray orchard ORC-SFX-01 against olive fly this week?` | "Here is a real host, Claude Code, with only this server. /mcp shows it connected with four tools, and the skills appear as slash commands. I ask the treatment skill about a Chemlali orchard in Sfax. It loads SKILL.md from the server, calls profile, trap counts and weather, applies the unit's rules: 14.3 flies per trap is above the threshold of 10, and the first days are dry and calm. So it decides TREAT on the 12th of October and records the plan. The server checked the dose and the pre-harvest interval." |
| 2:10-2:40 (30 s) | **Version bump** | `/exit`, then terminal: `.venv\Scripts\python.exe demo\version_bump_demo.py` | "Here the host is my spec-compliant client, acting as the host, not Claude Code. The unit publishes version 1.1.0 while the server keeps running. The same session lists the new version and new digests with no restart. The changed skill's approval is revoked, so the user is asked again. The unchanged skill keeps its approval. And the new file fails verification against the old manifest." |
| 2:40-3:00 (20 s) | **Results and close** | `eval/results.md` table, then `report/report.pdf` page 2 (Figure 1) | "Same model, sixty runs. With tools only, 40% task success and six unjustified sprays. With skills, 100%. The skill costs about one extra step and more input tokens per run. Code, report and every run are on GitHub. Thank you." |

## If something fails on camera
- Claude Code is slow or asks for a permission: approve it, and cut the wait in editing.
- The model words its answer differently: keep the take if it says TREAT on 2026-10-12 and records a plan.
- No time for the live host: show `docs/host_test/claude_interactive.txt` instead and say "recorded earlier".
