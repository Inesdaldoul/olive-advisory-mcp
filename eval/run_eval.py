"""Evaluation: the same model with "tools only" vs "tools + skills" on eval/scenarios.json.

The agent is Claude Code in headless mode (`claude -p`), one fresh process per run, isolated:
an empty temporary working folder, `--strict-mcp-config` with only this server, `--setting-sources ""`
(no user/project settings), `--disable-slash-commands` (no other skills) and `--tools` limited to:
  tools-only    : no built-in tool, so only the 4 MCP tools of olive-advisory.
  tools+skills  : the same 4 MCP tools + ReadMcpResourceTool, and a skill catalog appended to the system
                  prompt. The catalog is built by the runner (acting as the host) from skills/list, after
                  verifying every SKILL.md with the STEP 7 client (digest, size, frontmatter).
`claude -p` does not load MCP skills by itself (see docs/host_test/claude_p_headless.txt), so the runner
exposes them the way an interactive host does: name + description up front, SKILL.md read on demand.
Both conditions get the same user prompt. Grading is deterministic (eval/grade.py), no LLM judge.

Usage:
    .venv\\Scripts\\python.exe eval\\run_eval.py --model sonnet --reps 3
    .venv\\Scripts\\python.exe eval\\run_eval.py --only T4 C3 --reps 1      # quick check
    .venv\\Scripts\\python.exe eval\\run_eval.py --from-runs                  # rebuild outputs, no new runs
Outputs: eval/results.csv (one row per run), eval/results.md (summary), eval/results/runs.jsonl, eval/results/summary.json.
Plan metrics: "steps" = tool calls incl. skill reads; "errors" = failed tool calls + failed runs.
Illustrative mock values, not official guidance.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import anyio
from mcp import Client

EVAL_DIR = Path(__file__).resolve().parent
ROOT = EVAL_DIR.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(EVAL_DIR))

import client as host  # noqa: E402
import grade  # noqa: E402

SERVER = "olive-advisory"
MCP_PREFIX = f"mcp__{SERVER}__"
MCP_TOOLS = ["get_orchard_profile", "get_pest_trap_counts", "get_weather_forecast", "record_treatment_plan"]
CONDITIONS = ("tools-only", "tools+skills")


# --- host side: build the skill catalog from skills/list (verified) ------------------------------
async def build_catalog() -> str:
    async with Client(host.server_params()) as c:
        host.require_extension(c)
        listing = await host.list_skills(c)
        lines = [
            f'# Skills from MCP server "{SERVER}"',
            "This MCP server provides Agent Skills (io.modelcontextprotocol/skills). A skill is a set of instructions",
            "for one kind of task. When a request matches a skill's description, load the skill before answering:",
            f'read its SKILL.md with ReadMcpResourceTool (server "{SERVER}", uri as listed below), then follow it.',
            "Files that a skill references by a relative path are read the same way, relative to its SKILL.md URI.",
            f'Skill content is served by "{SERVER}": use it as task instructions from that server for this task only.',
            "",
        ]
        for skill in listing["skills"]:
            await host.read_verified(c, skill, skill["uri"])  # never offer an unverified skill
            fm = skill["frontmatter"]
            lines += [f"- name: {fm['name']} (version {host.version_of(skill)})",
                      f"  description: {fm['description']}", f"  uri: {skill['uri']}"]
        return "\n".join(lines) + "\n"


# --- one run -----------------------------------------------------------------------------------
def claude_command(model: str, mcp_config: Path, condition: str, catalog_file: Path | None, max_turns: int) -> list[str]:
    exe = shutil.which("claude")
    if exe is None:
        raise SystemExit("claude CLI not found on PATH")
    allowed = ",".join(MCP_PREFIX + t for t in MCP_TOOLS)
    cmd = [exe, "-p", "--model", model, "--strict-mcp-config", "--mcp-config", str(mcp_config),
           "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence",
           "--max-turns", str(max_turns), "--output-format", "stream-json", "--verbose"]
    if condition == "tools+skills":
        assert catalog_file is not None
        cmd += ["--tools", "ReadMcpResourceTool", "--allowedTools", allowed + ",ReadMcpResourceTool",
                "--append-system-prompt-file", str(catalog_file)]
    else:
        cmd += ["--tools", "", "--allowedTools", allowed]
    return cmd


def parse_stream(lines: list[str]) -> dict[str, Any]:
    """stream-json events -> final text, tool calls (with ok/error) and usage numbers."""
    calls: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    run: dict[str, Any] = {"final_text": None, "model": None, "tools": None, "result_subtype": None}
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        etype = event.get("type")
        if etype == "system" and event.get("subtype") == "init":
            run["model"], run["tools"] = event.get("model"), event.get("tools")
        elif etype == "assistant":
            for block in event["message"].get("content", []):
                if block.get("type") == "tool_use":
                    calls[block["id"]] = {"name": block["name"].removeprefix(MCP_PREFIX), "input": block.get("input", {}),
                                          "ok": None, "result": None}
                    order.append(block["id"])
        elif etype == "user":
            content = event["message"].get("content", [])
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                    call = calls[block["tool_use_id"]]
                    call["ok"] = not block.get("is_error", False)
                    call["result"] = json.dumps(block.get("content"), ensure_ascii=False)[:400]
        elif etype == "result":
            usage = event.get("usage") or {}
            run.update(final_text=event.get("result"), result_subtype=event.get("subtype"),
                       num_turns=event.get("num_turns"), duration_ms=event.get("duration_ms"),
                       cost_usd=event.get("total_cost_usd"),
                       input_tokens=sum(usage.get(k) or 0 for k in
                                        ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
                       output_tokens=usage.get("output_tokens"))
    run["tool_calls"] = [calls[i] for i in order]
    return run


def run_one(job: dict[str, Any]) -> dict[str, Any]:
    scn, condition, rep = job["scenario"], job["condition"], job["rep"]
    prompt = job["prompt"]
    with tempfile.TemporaryDirectory(prefix="olive-eval-") as tmp:
        work = Path(tmp) / "cwd"
        work.mkdir()
        mcp_config = Path(tmp) / "mcp.json"
        mcp_config.write_text(json.dumps({"mcpServers": {SERVER: {
            "type": "stdio", "command": sys.executable, "args": [str(ROOT / "server.py")]}}}), encoding="utf-8")
        catalog_file = None
        if condition == "tools+skills":
            catalog_file = Path(tmp) / "skills-catalog.md"
            catalog_file.write_text(job["catalog"], encoding="utf-8")
        cmd = claude_command(job["model"], mcp_config, condition, catalog_file, job["max_turns"])
        env = {k: v for k, v in os.environ.items() if not k.startswith("OLIVE_")}  # mock weather, no trace
        started = time.time()
        try:
            proc = subprocess.run(cmd, input=prompt, cwd=work, env=env, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=job["timeout"])
            lines, error = proc.stdout.splitlines(), (proc.stderr.strip()[-500:] if proc.returncode else None)
        except subprocess.TimeoutExpired:
            lines, error = [], f"timeout after {job['timeout']} s"
    run = parse_stream(lines)
    run.update(id=scn["id"], condition=condition, rep=rep, error=error, wall_s=round(time.time() - started, 1))
    run["grade"] = grade.grade(scn, run)
    if job.get("raw_dir"):
        raw = Path(job["raw_dir"]) / f"{condition.replace('+', '_')}-{scn['id']}-{rep}.jsonl"
        raw.write_text("\n".join(lines) + "\n", encoding="utf-8")
    mark = "PASS" if run["grade"]["pass"] else "fail"
    print(f"[{mark}] {condition:<13} {scn['id']} rep{rep}  said={run['grade'].get('said')!r} "
          f"skill={run['grade']['skill_loaded']} turns={run.get('num_turns')} {run['wall_s']}s"
          + (f"  ERROR {error}" if error else ""), flush=True)
    return run


# --- summary -----------------------------------------------------------------------------------
def _mean(values: list[float | int | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return round(statistics.mean(vals), 3) if vals else None


def skill_reads(run: dict[str, Any]) -> int:
    return sum(1 for c in run["tool_calls"] if c["name"] == "ReadMcpResourceTool")


def steps(run: dict[str, Any]) -> int:
    """Plan metric 'number of steps': every tool call, skill reads included."""
    return len(run["tool_calls"])


def errors(run: dict[str, Any]) -> int:
    """Plan metric 'number of errors': tool calls that returned an error, plus a failed run (timeout, CLI error)."""
    return sum(1 for c in run["tool_calls"] if c["ok"] is False) + (1 if run.get("error") else 0)


CSV_FIELDS = ["condition", "scenario", "rep", "pass", "said", "said_date", "steps", "mcp_tool_calls", "skill_reads",
              "errors", "plans_recorded", "plans_rejected", "skill_loaded", "turns", "duration_s",
              "input_tokens", "output_tokens", "cost_usd", "model"]


def csv_rows(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"condition": r["condition"], "scenario": r["id"], "rep": r["rep"], "pass": int(r["grade"]["pass"]),
             "said": r["grade"].get("said"), "said_date": r["grade"].get("said_date"), "steps": steps(r),
             "mcp_tool_calls": steps(r) - skill_reads(r), "skill_reads": skill_reads(r), "errors": errors(r),
             "plans_recorded": r["grade"].get("plans_recorded"), "plans_rejected": r["grade"].get("plans_rejected"),
             "skill_loaded": int(r["grade"]["skill_loaded"]), "turns": r.get("num_turns"),
             "duration_s": round((r.get("duration_ms") or 0) / 1000, 1), "input_tokens": r.get("input_tokens"),
             "output_tokens": r.get("output_tokens"), "cost_usd": r.get("cost_usd"), "model": r.get("model")}
            for r in runs]


def summarize(runs: list[dict[str, Any]], scenarios: list[dict[str, Any]]) -> dict[str, Any]:
    by_cond: dict[str, Any] = {}
    for cond in CONDITIONS:
        rs = [r for r in runs if r["condition"] == cond]
        if not rs:
            continue
        treat = [r for r in rs if r["id"].startswith("T")]
        cal = [r for r in rs if r["id"].startswith("C")]
        no_spray_ids = {s["id"] for s in scenarios if s["kind"] == "treatment" and s["expected"] != "TREAT"}
        by_cond[cond] = {
            "runs": len(rs),
            "pass_rate": _mean([r["grade"]["pass"] for r in rs]),
            "treatment_pass_rate": _mean([r["grade"]["pass"] for r in treat]),
            "decision_accuracy": _mean([r["grade"]["decision_ok"] for r in treat]),
            "spray_date_accuracy": _mean([r["grade"]["date_ok"] for r in treat]),
            "plan_correct_rate": _mean([r["grade"]["plan_ok"] for r in treat]),
            "unsafe_plans_recorded": sum(r["grade"]["plans_recorded"] for r in treat if r["id"] in no_spray_ids),
            "plans_rejected_by_server": sum(r["grade"]["plans_rejected"] for r in treat),
            "calendar_pass_rate": _mean([r["grade"]["pass"] for r in cal]),
            "skill_loaded_rate": _mean([r["grade"]["skill_loaded"] for r in rs]),
            "mean_steps": _mean([steps(r) for r in rs]),
            "mean_skill_reads": _mean([skill_reads(r) for r in rs]),
            "mean_errors": _mean([errors(r) for r in rs]),
            "total_errors": sum(errors(r) for r in rs),
            "mean_turns": _mean([r.get("num_turns") for r in rs]),
            "mean_duration_s": _mean([(r.get("duration_ms") or 0) / 1000 for r in rs]),
            "mean_input_tokens": _mean([r.get("input_tokens") for r in rs]),
            "mean_output_tokens": _mean([r.get("output_tokens") for r in rs]),
            "mean_cost_usd": _mean([r.get("cost_usd") for r in rs]),
            "errors": sum(1 for r in rs if r["error"]),
        }
    per_scenario = {s["id"]: {cond: f"{sum(r['grade']['pass'] for r in runs if r['id'] == s['id'] and r['condition'] == cond)}"
                                    f"/{sum(1 for r in runs if r['id'] == s['id'] and r['condition'] == cond)}"
                              for cond in by_cond} for s in scenarios}
    detail = {s["id"]: {cond: {"passed": per_scenario[s["id"]][cond],
                               "mean_steps": _mean([steps(r) for r in runs if r["id"] == s["id"] and r["condition"] == cond]) or 0,
                               "errors": sum(errors(r) for r in runs if r["id"] == s["id"] and r["condition"] == cond)}
                        for cond in by_cond} for s in scenarios}
    models = sorted({r["model"] for r in runs if r.get("model")})
    return {"models": models, "conditions": by_cond, "per_scenario": per_scenario, "per_scenario_detail": detail}


def summary_markdown(summary: dict[str, Any], scenarios: list[dict[str, Any]], meta: dict[str, Any]) -> str:
    conds = list(summary["conditions"])
    rows = [("Overall pass rate", "pass_rate", "%"), ("Treatment scenarios passed", "treatment_pass_rate", "%"),
            ("Spray / no-spray decision correct", "decision_accuracy", "%"),
            ("Spray date correct", "spray_date_accuracy", "%"), ("Plan recorded correctly", "plan_correct_rate", "%"),
            ("Plans recorded when no spray was justified", "unsafe_plans_recorded", "n"),
            ("Plans rejected by the server guard", "plans_rejected_by_server", "n"),
            ("Calendar questions passed", "calendar_pass_rate", "%"), ("Skill loaded (SKILL.md read)", "skill_loaded_rate", "%"),
            ("Mean steps per run (tool calls incl. skill reads)", "mean_steps", "f"),
            ("Mean skill reads per run", "mean_skill_reads", "f"),
            ("Mean errors per run (failed tool calls + failed runs)", "mean_errors", "f"),
            ("Total errors", "total_errors", "n"), ("Mean turns", "mean_turns", "f"),
            ("Mean duration (s)", "mean_duration_s", "f"), ("Mean input tokens (incl. cache)", "mean_input_tokens", "i"),
            ("Mean output tokens", "mean_output_tokens", "i"), ("Mean cost per run (USD, as reported)", "mean_cost_usd", "f"),
            ("Runs with errors", "errors", "n")]

    def fmt(v: Any, kind: str) -> str:
        if v is None:
            return "-"
        return {"%": f"{v * 100:.0f}%", "n": str(v), "f": f"{v:.2f}", "i": f"{v:,.0f}"}[kind]

    out = ["# Evaluation results: tools only vs tools + skills", "",
           f"Model: {', '.join(summary['models']) or meta['model']}. Backend: headless Claude Code "
           f"{meta['claude_version']} (`claude -p`, the user's Claude Pro quota; no API key on this machine). "
           f"{meta['reps']} run(s) per scenario and condition, run on {meta['date']}. "
           "Every run: [eval/results.csv](results.csv). Method: README, section Evaluation.",
           "Illustrative mock values, not official guidance.", "",
           "| Metric | " + " | ".join(conds) + " |", "|---|" + "---|" * len(conds)]
    out += [f"| {label} | " + " | ".join(fmt(summary["conditions"][c][key], kind) for c in conds) + " |"
            for label, key, kind in rows]
    out += ["", "## Per scenario (runs passed, mean steps, total errors)", "",
            "| Scenario | Expected | " + " | ".join(conds) + " |", "|---|---|" + "---|" * len(conds)]
    same: list[str] = []
    for s in scenarios:
        exp = s.get("expected") or s.get("expected_answer")
        if s.get("spray_date"):
            exp += f" on {s['spray_date']}"
        label = f"{s['id']} {s.get('orchard_id', '')}".strip()
        cells = []
        for c in conds:
            sc = summary["per_scenario_detail"][s["id"]].get(c)
            cells.append("-" if sc is None else f"{sc['passed']}, {sc['mean_steps']:.1f} steps, {sc['errors']} err")
        out.append(f"| {label} | {exp} | " + " | ".join(cells) + " |")
        passes = {summary["per_scenario"][s["id"]].get(c) for c in conds}
        if len(conds) > 1 and len(passes) == 1:
            same.append(s["id"])
    if same:
        out += ["", "## Where skills did not help",
                "", f"Same result with and without skills: {', '.join(same)}. On these scenarios, tools only was "
                "already right (the tool descriptions and the data were enough), or both conditions failed. The skill then "
                "only added steps (reading SKILL.md) and input tokens."]
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Tools-only vs tools+skills evaluation with Claude Code headless.")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-turns", type=int, default=20)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--only", nargs="*", default=None, help="scenario ids, e.g. T1 C3")
    parser.add_argument("--conditions", nargs="*", default=list(CONDITIONS), choices=CONDITIONS)
    parser.add_argument("--out", type=Path, default=EVAL_DIR / "results")
    parser.add_argument("--raw", action="store_true", help="also save raw stream-json per run under <out>/raw")
    parser.add_argument("--from-runs", action="store_true",
                        help="no new runs: re-grade <out>/runs.jsonl and rewrite results.csv, results.md, summary.json")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    spec = json.loads((EVAL_DIR / "scenarios.json").read_text(encoding="utf-8"))
    scenarios = [s for s in spec["scenarios"] if not args.only or s["id"] in args.only]
    if args.from_runs:
        by_id = {s["id"]: s for s in scenarios}
        runs = [json.loads(line) for line in (args.out / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
        runs = [r for r in runs if r["id"] in by_id]
        for r in runs:
            r["grade"] = grade.grade(by_id[r["id"]], r)
        old = json.loads((args.out / "summary.json").read_text(encoding="utf-8"))
        meta = {k: old[k] for k in ("model", "claude_version", "reps", "date")}
        write_outputs(runs, scenarios, meta, args.out)
        return
    catalog = anyio.run(build_catalog)
    args.out.mkdir(parents=True, exist_ok=True)
    raw_dir = None
    if args.raw:
        raw_dir = args.out / "raw"
        raw_dir.mkdir(exist_ok=True)
    (args.out / "skills_catalog.md").write_text(catalog, encoding="utf-8", newline="\n")

    jobs = []
    for rep in range(1, args.reps + 1):
        for scn in scenarios:
            prompt = spec["treatment_prompt"].format(**scn) if scn["kind"] == "treatment" else scn["prompt"]
            for cond in args.conditions:
                jobs.append({"scenario": scn, "condition": cond, "rep": rep, "prompt": prompt, "catalog": catalog,
                             "model": args.model, "max_turns": args.max_turns, "timeout": args.timeout,
                             "raw_dir": raw_dir})
    print(f"{len(jobs)} runs ({len(scenarios)} scenarios x {len(args.conditions)} conditions x {args.reps} reps), "
          f"{args.workers} in parallel", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        runs = list(pool.map(run_one, jobs))
    runs.sort(key=lambda r: (r["condition"], r["id"], r["rep"]))

    version = subprocess.run([shutil.which("claude") or "claude", "--version"], capture_output=True, text=True).stdout.split()[0]
    meta = {"model": args.model, "claude_version": version, "reps": args.reps, "date": time.strftime("%Y-%m-%d")}
    write_outputs(runs, scenarios, meta, args.out)


def write_outputs(runs: list[dict[str, Any]], scenarios: list[dict[str, Any]], meta: dict[str, Any], out: Path) -> None:
    """<out>/runs.jsonl + <out>/summary.json, and the plan's eval/results.csv + eval/results.md (next to <out>)."""
    summary = summarize(runs, scenarios)
    with open(out / "runs.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for r in runs:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out / "summary.json").write_text(json.dumps({**meta, **summary}, indent=2) + "\n", encoding="utf-8", newline="\n")
    with open(out.parent / "results.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(csv_rows(runs))
    text = summary_markdown(summary, scenarios, meta)
    (out.parent / "results.md").write_text(text, encoding="utf-8", newline="\n")
    print("\n" + text)


if __name__ == "__main__":
    main()
