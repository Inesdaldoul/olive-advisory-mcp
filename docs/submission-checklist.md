# Submission checklist (CS586, due Friday 4 December 2026, 10:00)

Repo: https://github.com/Inesdaldoul/olive-advisory-mcp (tag `v1.0`). Author and presenter: Ines Daldoul.

## Deliverables

| # | Deliverable (from the project brief) | Where | Status |
|---|---|---|---|
| 1 | MCP server (Python) declaring the skills extension, >= 3 tools on mock data, >= 2 skills (A bundles a file, B is a workflow calling the tools) | [server.py](../server.py): 4 tools; [skills/](../skills/): `regional-treatment-calendar` + `calendar-table.md` (A), `olive-fly-treatment` (B) | done |
| 2 | Proof that `skills/list` works, saved and shown in the README | [skills_list_output.json](skills_list_output.json), [client_walkthrough_output.txt](client_walkthrough_output.txt), README "skills/list output" | done |
| 3 | Proof that a `metadata.version` bump is picked up by the host/client | [demo/version_bump_demo.py](../demo/version_bump_demo.py), [version_bump_output.txt](version_bump_output.txt) | done |
| 4 | Spec-compliant client (`skills/list`, `skills/get`, `resources/read`), plus a real host if one supports the extension | [client.py](../client.py); Claude Code 2.1.332 host test in [host_test/](host_test/) | done |
| 5 | Evaluation: >= 3 scenarios, skills vs tools only; task success, steps, errors | [eval/](../eval/): 10 scenarios x 2 conditions x 3 runs; [results.md](../eval/results.md), [results.csv](../eval/results.csv) | done |
| 6 | Report PDF, 3-5 pages: need, justification, evaluation, limitations, team, AI tools used | [report/report.pdf](../report/report.pdf) (3 pages) | done |
| 7 | Code on GitHub, README including the `skills/list` output | [README.md](../README.md) | done |
| 8 | Demo video script (video <= 3 minutes) | [demo/video-script.md](../demo/video-script.md) | done (the video itself is still to record) |

Also in the repo: [need statement](need-statement.md), [spec notes](spec-notes.md), [justification](justification.md),
[security review](security.md), helper briefs in [delegation/](../delegation/), and the pytest suite in [tests/](../tests/).

## Still to do by hand (the author)

- [ ] Rehearse the live Claude Code segment once (see "Before recording" in the video script).
- [ ] Record the video (<= 3 minutes) following [demo/video-script.md](../demo/video-script.md).
- [ ] Check the video length and that the terminal text is readable.
- [ ] Upload the video, and make sure the link works for the instructor.
- [ ] Check that the GitHub repo is public (or shared with the instructor) and opens at tag `v1.0`.
- [ ] Submit on Google Classroom **before Friday 4 December 2026, 10:00**:
  - [ ] the report PDF (`report/report.pdf`);
  - [ ] the GitHub link;
  - [ ] the video (file or link);
  - [ ] the team member(s): Ines Daldoul.
