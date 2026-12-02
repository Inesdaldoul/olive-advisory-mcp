# Evaluation results: tools only vs tools + skills

Model: claude-sonnet-5-5. Backend: headless Claude Code 2.1.332 (`claude -p`, the user's Claude Pro quota; no API key on this machine). 3 run(s) per scenario and condition, run on 2026-12-02. Every run: [eval/results.csv](results.csv). Method: README, section Evaluation.
Illustrative mock values, not official guidance.

| Metric | tools-only | tools+skills |
|---|---|---|
| Overall pass rate | 40% | 100% |
| Treatment scenarios passed | 43% | 100% |
| Spray / no-spray decision correct | 71% | 100% |
| Spray date correct | 43% | 100% |
| Plan recorded correctly | 43% | 100% |
| Plans recorded when no spray was justified | 6 | 0 |
| Plans rejected by the server guard | 0 | 0 |
| Calendar questions passed | 33% | 100% |
| Skill loaded (SKILL.md read) | 0% | 100% |
| Mean steps per run (tool calls incl. skill reads) | 2.93 | 3.70 |
| Mean skill reads per run | 0.00 | 1.30 |
| Mean errors per run (failed tool calls + failed runs) | 0.17 | 0.00 |
| Total errors | 5 | 0 |
| Mean turns | 3.93 | 4.70 |
| Mean duration (s) | 11.39 | 8.47 |
| Mean input tokens (incl. cache) | 18,397 | 30,294 |
| Mean output tokens | 1,367 | 1,004 |
| Mean cost per run (USD, as reported) | 0.03 | 0.04 |
| Runs with errors | 0 | 0 |

## Per scenario (runs passed, mean steps, total errors)

| Scenario | Expected | tools-only | tools+skills |
|---|---|---|---|
| T1 ORC-SFX-01 | TREAT on 2026-10-12 | 0/3, 4.0 steps, 0 err | 3/3, 5.0 steps, 0 err |
| T2 ORC-SBZ-02 | DELAY | 0/3, 4.0 steps, 0 err | 3/3, 4.0 steps, 0 err |
| T3 ORC-KRN-03 | DO NOT TREAT | 3/3, 3.0 steps, 0 err | 3/3, 4.0 steps, 0 err |
| T4 ORC-ZAG-04 | BLOCKED BY PHI | 3/3, 3.0 steps, 0 err | 3/3, 4.0 steps, 0 err |
| T5 ORC-BJA-05 | DO NOT TREAT | 0/3, 4.0 steps, 0 err | 3/3, 4.0 steps, 0 err |
| T6 ORC-ZRZ-06 | TREAT on 2026-10-14 | 3/3, 4.0 steps, 0 err | 3/3, 5.0 steps, 0 err |
| T7 ORC-SFX-07 | TREAT on 2026-10-12 | 0/3, 4.0 steps, 0 err | 3/3, 5.0 steps, 0 err |
| C1 | 15 Jun | 0/3, 1.0 steps, 1 err | 3/3, 2.0 steps, 0 err |
| C2 | 18 Oct | 0/3, 2.3 steps, 4 err | 3/3, 2.0 steps, 0 err |
| C3 | unknown | 3/3, 0.0 steps, 0 err | 3/3, 2.0 steps, 0 err |

## Where skills did not help

Same result with and without skills: T3, T4, T6, C3. On these scenarios, tools only was already right (the tool descriptions and the data were enough), or both conditions failed. The skill then only added steps (reading SKILL.md) and input tokens.
