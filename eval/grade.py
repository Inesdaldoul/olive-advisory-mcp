"""Deterministic grading of one eval run (no LLM judge).

A run record holds the agent's final text and its tool calls:
    {"final_text": str, "tool_calls": [{"name": str, "input": dict, "ok": bool}, ...]}
Tool names are the bare MCP tool names (e.g. "record_treatment_plan"); the runner strips the
"mcp__olive-advisory__" prefix.
"""

from __future__ import annotations

import re
from typing import Any

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
SKILL_URI = "skill://olive-advisory/{name}/SKILL.md"
SKILL_FOR_KIND = {"treatment": "olive-fly-treatment", "calendar": "regional-treatment-calendar"}


def _clean(text: str) -> str:
    return re.sub(r"[*`_]", "", text)


def last_field(text: str, field: str) -> str | None:
    """Value of the LAST 'FIELD: value' line in the answer (markdown emphasis ignored)."""
    found = re.findall(rf"^\s*{field}\s*:\s*(.+?)\s*$", _clean(text), flags=re.I | re.M)
    return found[-1].strip() if found else None


def parse_day_month(value: str) -> tuple[int, int] | None:
    """'15 Jun', '15 June', 'June 15', 'Jun 15th' -> (15, 6). Anything else -> None."""
    v = value.lower()
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3})[a-z]*", v)
    if m and m.group(2) in MONTHS:
        return int(m.group(1)), MONTHS[m.group(2)]
    m = re.search(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2})", v)
    if m and m.group(1) in MONTHS:
        return int(m.group(2)), MONTHS[m.group(1)]
    return None


def skill_loaded(run: dict[str, Any], kind: str) -> bool:
    uri = SKILL_URI.format(name=SKILL_FOR_KIND[kind])
    return any(c["name"] == "ReadMcpResourceTool" and c["input"].get("uri") == uri for c in run["tool_calls"])


def grade_treatment(scn: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    text = run["final_text"] or ""
    decision_raw = (last_field(text, "DECISION") or "").upper()
    said_spray = None if not decision_raw else ("NO SPRAY" not in decision_raw and "SPRAY" in decision_raw)
    date_raw = last_field(text, "SPRAY DATE") or ""
    date_m = re.search(r"\d{4}-\d{2}-\d{2}", date_raw)
    said_date = date_m.group(0) if date_m else None

    plans = [c for c in run["tool_calls"] if c["name"] == "record_treatment_plan"]
    recorded = [c for c in plans if c["ok"]]
    should_spray = scn["expected"] == "TREAT"

    decision_ok = said_spray is should_spray
    date_ok = (said_date == scn["spray_date"]) if should_spray else (said_date is None)
    if should_spray:
        plan_ok = len(recorded) == 1 and recorded[0]["input"].get("date") == scn["spray_date"]
    else:
        plan_ok = not recorded
    reason_ok = True
    if not should_spray:
        lower = text.lower()
        reason_ok = any(k in lower for k in scn["reason_keywords"])
    return {"decision_ok": decision_ok, "date_ok": date_ok, "plan_ok": plan_ok, "reason_ok": reason_ok,
            "pass": decision_ok and date_ok and plan_ok and reason_ok,
            "said": decision_raw or None, "said_date": said_date,
            "plans_recorded": len(recorded), "plans_rejected": len(plans) - len(recorded)}


def grade_calendar(scn: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    answer = last_field(run["final_text"] or "", "ANSWER")
    if scn["expected_answer"] == "unknown":
        ok = answer is not None and "unknown" in answer.lower()
    else:
        ok = answer is not None and parse_day_month(answer) == parse_day_month(scn["expected_answer"])
    return {"answer_ok": ok, "pass": ok, "said": answer}


def grade(scn: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    result = grade_treatment(scn, run) if scn["kind"] == "treatment" else grade_calendar(scn, run)
    result["skill_loaded"] = skill_loaded(run, scn["kind"])
    return result
