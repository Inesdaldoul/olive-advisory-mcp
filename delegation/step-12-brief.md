# STEP 12 brief for Antigravity (agy): README wording and video script

You are a helper. Claude Code reviews and commits your work.

## Hard rules
- Edit ONLY `README.md` (sections Overview, Team, AI tools used, Repo layout, Limitations; keep every other section as it
  is) and create ONLY `demo/video-script.md`. Do not touch any other file. Do NOT run git. Do NOT install anything.
- Facts only from the repo: `docs/need-statement.md`, `docs/justification.md`, `eval/results.md`, `docs/security.md`,
  `report/report.pdf`. Do not invent numbers.
- Every agronomic value is an illustrative mock value, not official guidance. Say so.
- Team: Ines Daldoul (sole author and presenter).

## `README.md`
- Overview: what the server does (4 tools, 2 skills, skills extension declared), and the headline eval result.
- AI tools used: Claude Code (orchestrator), Codex CLI (STEP 4), Antigravity (planned, could not sign in), the evaluated model.
- Repo layout: one table of the tracked files and folders.
- Limitations: mock data, small evaluation, emulated skill loading in the eval, Beta spec, open security risks.

## `demo/video-script.md`
A 3-minute shot list with timestamps and exact PowerShell commands:
0:00 need (20 s), 0:20 architecture (30 s), 0:50 skills/list live (30 s), 1:20 skill workflow in action (50 s),
2:10 version bump (30 s), 2:40 results and close (20 s).

## Outcome (recorded by Claude Code)
- agy cannot sign in on this machine (see `delegation/step-3-brief.md`); it was not run again.
- As for STEPS 3 and 10, Claude Code did this brief itself.
