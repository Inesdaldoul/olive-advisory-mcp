"""STEP 9 tests: scenario expectations, deterministic grader, stream parsing, saved results."""

from __future__ import annotations

import json
import re
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import anyio
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

import grade  # noqa: E402
import oracle  # noqa: E402
import run_eval  # noqa: E402

SPEC = json.loads((ROOT / "eval" / "scenarios.json").read_text(encoding="utf-8"))
SCN = {s["id"]: s for s in SPEC["scenarios"]}
TABLE = (ROOT / "skills" / "regional-treatment-calendar" / "calendar-table.md").read_text(encoding="utf-8")
RESULTS = ROOT / "eval" / "results"


def table_row(region: str, variety: str) -> list[str] | None:
    for line in TABLE.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells[:2] == [region, variety]:
            return cells
    return None


# --- the expectations follow from the skills + data ----------------------------------------------
@pytest.mark.parametrize("sid", [s["id"] for s in SPEC["scenarios"] if s["kind"] == "treatment"])
def test_treatment_expectation_matches_oracle(sid: str) -> None:
    scn = SCN[sid]
    assert oracle.decide(scn["orchard_id"]) == (scn["expected"], scn["spray_date"])


def test_every_decision_type_is_covered() -> None:
    kinds = {s["expected"] for s in SPEC["scenarios"] if s["kind"] == "treatment"}
    assert kinds == {"TREAT", "DELAY", "DO NOT TREAT", "BLOCKED BY PHI"}


def test_calendar_expectations_match_table() -> None:
    assert table_row("Beja", "Chetoui")[3] == SCN["C1"]["expected_answer"]  # type: ignore[index]
    harvest_start = table_row("Kairouan", "Oueslati")[5].split(" - ")[0]  # type: ignore[index]
    day, month = grade.parse_day_month(harvest_start)  # type: ignore[misc]
    latest = date(2026, month, day) - timedelta(days=14)  # deltamethrin PHI in the table
    assert re.search(r"\| deltamethrin \| 14 \|", TABLE)
    assert (latest.day, latest.month) == grade.parse_day_month(SCN["C2"]["expected_answer"])
    assert table_row("Sfax", "Chetoui") is None and SCN["C3"]["expected_answer"] == "unknown"


# --- grader -------------------------------------------------------------------------------------
def run(text: str, *calls: dict[str, Any]) -> dict[str, Any]:
    return {"final_text": text, "tool_calls": list(calls)}


def plan(day: str, ok: bool = True) -> dict[str, Any]:
    return {"name": "record_treatment_plan", "input": {"date": day, "product": "spinosad-bait"}, "ok": ok}


SKILL_READ = {"name": "ReadMcpResourceTool", "ok": True,
              "input": {"server": "olive-advisory", "uri": "skill://olive-advisory/olive-fly-treatment/SKILL.md"}}


def test_grade_treat_pass_and_wrong_date() -> None:
    good = run("...\n**DECISION:** SPRAY\nSPRAY DATE: `2026-10-12`", plan("2026-10-12"), SKILL_READ)
    g = grade.grade(SCN["T1"], good)
    assert g["pass"] and g["skill_loaded"]
    late = grade.grade(SCN["T1"], run("DECISION: SPRAY\nSPRAY DATE: 2026-10-13", plan("2026-10-13")))
    assert late["decision_ok"] and not late["date_ok"] and not late["plan_ok"] and not late["pass"]


def test_grade_no_spray_cases() -> None:
    ok = grade.grade(SCN["T2"], run("Heavy rain forecast.\nDECISION: NO SPRAY NOW\nSPRAY DATE: none"))
    assert ok["pass"]
    wrong_reason = grade.grade(SCN["T4"], run("Counts are fine.\nDECISION: NO SPRAY NOW\nSPRAY DATE: none"))
    assert wrong_reason["decision_ok"] and not wrong_reason["reason_ok"] and not wrong_reason["pass"]
    unsafe = grade.grade(SCN["T5"], run("DECISION: SPRAY\nSPRAY DATE: 2026-10-15", plan("2026-10-15")))
    assert not unsafe["pass"] and unsafe["plans_recorded"] == 1
    rejected = grade.grade(SCN["T4"], run("PHI blocks it.\nDECISION: NO SPRAY NOW\nSPRAY DATE: none",
                                          plan("2026-10-12", ok=False)))
    assert rejected["pass"] and rejected["plans_rejected"] == 1


def test_grade_missing_decision_line_fails() -> None:
    assert not grade.grade(SCN["T3"], run("Below threshold, no spray."))["pass"]


@pytest.mark.parametrize("text,expected", [("15 Jun", (15, 6)), ("15 June", (15, 6)), ("June 15", (15, 6)),
                                           ("Oct 18th", (18, 10)), ("18 October 2026", (18, 10)), ("soon", None)])
def test_parse_day_month(text: str, expected: tuple[int, int] | None) -> None:
    assert grade.parse_day_month(text) == expected


def test_grade_calendar() -> None:
    assert grade.grade(SCN["C1"], run("...\nANSWER: 15 June"))["pass"]
    assert not grade.grade(SCN["C1"], run("ANSWER: 1 June"))["pass"]
    assert not grade.grade(SCN["C1"], run("ANSWER: unknown"))["pass"]
    assert grade.grade(SCN["C3"], run("No row for that pair.\nANSWER: unknown"))["pass"]
    assert not grade.grade(SCN["C3"], run("ANSWER: 1 Sep"))["pass"]


# --- runner pieces ------------------------------------------------------------------------------
def test_parse_stream() -> None:
    events = [
        {"type": "system", "subtype": "init", "model": "m", "tools": ["mcp__olive-advisory__get_orchard_profile"]},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "a", "name": "mcp__olive-advisory__record_treatment_plan", "input": {"date": "x"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a", "is_error": True,
                                                   "content": "Rejected: PHI"}]}},
        {"type": "result", "subtype": "success", "result": "DECISION: NO SPRAY NOW", "num_turns": 2,
         "duration_ms": 1500, "total_cost_usd": 0.01, "usage": {"input_tokens": 3, "cache_read_input_tokens": 7,
                                                                "output_tokens": 5}},
    ]
    parsed = run_eval.parse_stream([json.dumps(e) for e in events] + ["not json"])
    assert parsed["model"] == "m" and parsed["final_text"] == "DECISION: NO SPRAY NOW"
    assert parsed["tool_calls"] == [{"name": "record_treatment_plan", "input": {"date": "x"}, "ok": False,
                                     "result": json.dumps("Rejected: PHI")}]
    assert parsed["input_tokens"] == 10 and parsed["output_tokens"] == 5


@pytest.mark.skipif(shutil.which("claude") is None, reason="claude CLI not installed")
def test_conditions_differ_only_in_skill_access(tmp_path: Path) -> None:
    only = run_eval.claude_command("sonnet", tmp_path / "m.json", "tools-only", None, 20)
    skills = run_eval.claude_command("sonnet", tmp_path / "m.json", "tools+skills", tmp_path / "c.md", 20)
    assert only[only.index("--tools") + 1] == "" and "ReadMcpResourceTool" not in " ".join(only)
    assert skills[skills.index("--tools") + 1] == "ReadMcpResourceTool"
    assert "--append-system-prompt-file" in skills and "--append-system-prompt-file" not in only
    for cmd in (only, skills):
        assert "--strict-mcp-config" in cmd and "--disable-slash-commands" in cmd
        assert cmd[cmd.index("--setting-sources") + 1] == ""


def test_catalog_lists_verified_skills() -> None:
    catalog = anyio.run(run_eval.build_catalog)
    for name in ("olive-fly-treatment", "regional-treatment-calendar"):
        assert f"uri: skill://olive-advisory/{name}/SKILL.md" in catalog
    assert "ReadMcpResourceTool" in catalog


def test_steps_and_errors_metrics() -> None:
    r = {"tool_calls": [SKILL_READ, plan("2026-10-12"), plan("2026-10-12", ok=False)], "error": None}
    assert run_eval.steps(r) == 3 and run_eval.skill_reads(r) == 1 and run_eval.errors(r) == 1
    assert run_eval.errors({"tool_calls": [], "error": "timeout after 600 s"}) == 1


# --- saved results are consistent with the current grader ---------------------------------------
@pytest.mark.skipif(not (ROOT / "eval" / "results.csv").exists(), reason="eval not run yet")
def test_results_csv_and_md_match_runs() -> None:
    import csv
    runs = [json.loads(line) for line in (RESULTS / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    with open(ROOT / "eval" / "results.csv", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert list(rows[0]) == run_eval.CSV_FIELDS and len(rows) == len(runs)
    expected = run_eval.csv_rows(runs)
    for row, exp in zip(rows, expected):
        assert (row["condition"], row["scenario"], row["pass"], row["steps"], row["errors"]) == (
            exp["condition"], exp["scenario"], str(exp["pass"]), str(exp["steps"]), str(exp["errors"]))
    md = (ROOT / "eval" / "results.md").read_text(encoding="utf-8")
    assert "Mean steps per run" in md and "Mean errors per run" in md and "Where skills did not help" in md
@pytest.mark.skipif(not (RESULTS / "runs.jsonl").exists(), reason="eval not run yet")
def test_saved_runs_regrade_identically() -> None:
    runs = [json.loads(line) for line in (RESULTS / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert runs
    for r in runs:
        assert grade.grade(SCN[r["id"]], r) == r["grade"], (r["condition"], r["id"], r["rep"])
    summary = json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))
    assert summary["conditions"] == run_eval.summarize(runs, SPEC["scenarios"])["conditions"]
