# STEP 10 brief for Antigravity (agy): security review

You are a helper. Claude Code reviews and commits your work.

## Hard rules
- Edit ONLY `server.py` (the two fixes below) and create ONLY `docs/security.md` and `tests/test_security.py`.
  Do not touch any other file.
- Do NOT run git. Do NOT install packages. Do NOT read `.env` or anything outside this repo. Tests must not use the network.
- Every spec statement you cite must come from `docs/spec-notes.md` (section 8 lists the host-side security rules).
  Do not invent spec rules.
- Python 3.13, typed code. `.venv\Scripts\python.exe -m pytest -q` must pass.

## Findings to fix in `server.py`
1. **Symlinks.** `load_skill` lists files with `rglob` + `is_file()`, which follows symbolic links. A link inside a skill
   folder (for example to `../../.env`) would be listed in the manifest and served by `resources/read`.
   Fix: a skill folder, or any file in it, that is a symlink or resolves outside the skill folder is a
   `SkillValidationError` (the server fails loudly at startup, as for other invalid skills).
2. **Size limit after reading.** `MAX_SKILL_BYTES` is checked after every file has been read into memory.
   Fix: check the sizes with `stat()` first, then read.

## `docs/security.md`
A threat model for this server, its client and the evaluation runner. One table: threat, where, mitigation, evidence
(test name or file), residual risk. Cover at least: path traversal / unlisted files, symlinks, tampered or changed skill
content (digest, approval revocation), skill content as untrusted model input (prompt injection), unsafe treatment plans,
unjustified plans (the STEP 9 eval: 6 recorded without skills), secrets, live weather network access, oversized skills,
YAML parsing, and the isolation of `claude -p` runs in `eval/run_eval.py`. End with the residual risks and what a
production deployment would add.

## `tests/test_security.py`
Symlinked file and symlinked skill folder rejected (skip if the OS does not allow creating symlinks), hidden files never
served, traversal variants of `resources/read` rejected with `-32602`, oversized skill rejected before reading,
no secret-looking strings in tracked files, and `allowed-tools` in frontmatter does not add any tool to the server.

## Outcome (recorded by Claude Code)
- agy (`C:\Users\Dell\AppData\Local\agy\bin\agy.exe`) cannot sign in on this machine: print mode stops at Google sign-in and
  interactive login needs a Google Cloud project ID (see `delegation/step-3-brief.md`). It was not run again.
- As agreed for agy steps since STEP 3, Claude Code did this brief itself.
- Plan check (2026-12-02): the original plan's STEP 10 is the **justification** (`docs/justification.md`), not a security
  review. The security review above was kept, and the justification was added in `step-10-fix: justification`,
  written by Claude Code (agy unavailable).
