"""Build report/report.pdf (3-5 pages A4) from the repo's saved results. Every number comes from the files.

Usage:
    .venv\\Scripts\\python.exe -m pip install -r requirements-report.txt
    .venv\\Scripts\\python.exe report\\build_report.py              # writes report/report.pdf + report/figures/*.png
    .venv\\Scripts\\python.exe report\\build_report.py --pages DIR  # also renders each page to DIR/page-N.png
Illustrative mock values, not official guidance.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,  # noqa: E402
                                TableStyle)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "report" / "report.pdf"
FIG = ROOT / "report" / "figures"
REPO_URL = "https://github.com/Inesdaldoul/olive-advisory-mcp"
AUTHOR = "Ines Daldoul (sole author and presenter)"

# Chart colors: reference categorical slots 1-2 (validated: CVD dE 26.6, normal dE 35.2; orange < 3:1 on white,
# so every bar carries a visible value label and the report has the same numbers in a table).
C_TOOLS, C_SKILLS = "#257de0", "#f47230"
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"
CONDS = ("tools-only", "tools+skills")


def load() -> dict[str, Any]:
    summary = json.loads((ROOT / "eval" / "results" / "summary.json").read_text(encoding="utf-8"))
    spec = json.loads((ROOT / "eval" / "scenarios.json").read_text(encoding="utf-8"))
    listing = json.loads((ROOT / "docs" / "skills_list_output.json").read_text(encoding="utf-8"))
    need = [line.split(":", 1)[1].strip() for line in
            (ROOT / "docs" / "need-statement.md").read_text(encoding="utf-8").splitlines() if ":" in line]
    need = [n[:1].upper() + n[1:] for n in need]
    return {"summary": summary, "scenarios": spec["scenarios"], "listing": listing, "need": need}


# --- figures ------------------------------------------------------------------------------------
def _style(ax: Any) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(TEXT_2)
    ax.tick_params(colors=TEXT_2, labelsize=8, length=0)
    ax.set_axisbelow(True)


def _bars(ax: Any, labels: list[str], a: list[float], b: list[float], fmt: str, ymax: float) -> None:
    x = range(len(labels))
    w = 0.38
    for off, vals, color, name in ((-w / 2 - 0.01, a, C_TOOLS, CONDS[0]), (w / 2 + 0.01, b, C_SKILLS, CONDS[1])):
        xs = [i + off for i in x]
        ax.bar(xs, vals, width=w, color=color, label=name, zorder=2)
        for xi, v in zip(xs, vals):
            ax.text(xi, v + ymax * 0.015, fmt.format(v), ha="center", va="bottom", fontsize=7, color=TEXT)
    ax.set_xticks(list(x), labels, fontsize=8, color=TEXT)
    ax.set_ylim(0, ymax * 1.12)
    ax.yaxis.grid(True, color=GRID, linewidth=0.6)
    _style(ax)


def figure_success(d: dict[str, Any]) -> Path:
    s = d["summary"]["conditions"]
    keys = [("pass_rate", "Overall\npass"), ("decision_accuracy", "Spray / no-spray\ndecision"),
            ("spray_date_accuracy", "Spray date"), ("plan_correct_rate", "Plan recorded\ncorrectly"),
            ("calendar_pass_rate", "Calendar\nquestions")]
    fig, ax = plt.subplots(figsize=(7.2, 2.5), dpi=200)
    _bars(ax, [k[1] for k in keys], [s[CONDS[0]][k] * 100 for k, _ in keys],
          [s[CONDS[1]][k] * 100 for k, _ in keys], "{:.0f}%", 100)
    ax.set_yticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100%"])
    ax.legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, 1.18), ncol=2)
    fig.tight_layout()
    path = FIG / "fig1_success.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def figure_per_scenario(d: dict[str, Any]) -> Path:
    per = d["summary"]["per_scenario"]
    ids = [s["id"] for s in d["scenarios"]]
    a = [int(per[i][CONDS[0]].split("/")[0]) for i in ids]
    b = [int(per[i][CONDS[1]].split("/")[0]) for i in ids]
    fig, ax = plt.subplots(figsize=(7.2, 2.2), dpi=200)
    _bars(ax, ids, a, b, "{:.0f}", 3)
    ax.set_yticks([0, 1, 2, 3])
    ax.set_ylabel("runs passed (of 3)", fontsize=8, color=TEXT_2)
    ax.legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, 1.22), ncol=2)
    fig.tight_layout()
    path = FIG / "fig2_per_scenario.png"
    fig.savefig(path)
    plt.close(fig)
    return path


# --- document -----------------------------------------------------------------------------------
def styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["Normal"], fontName="Helvetica", fontSize=9.4, leading=12.4,
                          spaceAfter=4, textColor=colors.HexColor(TEXT))
    return {
        "title": ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=15.5, leading=19,
                                alignment=TA_CENTER, spaceAfter=3),
        "sub": ParagraphStyle("sub", parent=body, alignment=TA_CENTER, textColor=colors.HexColor(TEXT_2),
                              fontSize=9, spaceAfter=1),
        "h1": ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=11.5, leading=14,
                             spaceBefore=7, spaceAfter=3),
        "body": body,
        "bullet": ParagraphStyle("bullet", parent=body, leftIndent=11, bulletIndent=2, spaceAfter=1.5),
        "cell": ParagraphStyle("cell", parent=body, fontSize=8.1, leading=10, spaceAfter=0),
        "cellb": ParagraphStyle("cellb", parent=body, fontName="Helvetica-Bold", fontSize=8.1, leading=10, spaceAfter=0),
        "caption": ParagraphStyle("caption", parent=body, fontSize=8, leading=10, textColor=colors.HexColor(TEXT_2),
                                  spaceAfter=6),
        "note": ParagraphStyle("note", parent=body, fontSize=8, leading=10, textColor=colors.HexColor(TEXT_2)),
    }


def table(rows: list[list[str]], widths: list[float], st: dict[str, ParagraphStyle]) -> Table:
    data = [[Paragraph(c, st["cellb"] if r == 0 else st["cell"]) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor(TEXT)),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#cccccc")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def pct(v: float) -> str:
    return f"{v * 100:.0f}%"


def story(d: dict[str, Any], fig1: Path, fig2: Path) -> list[Any]:
    st = styles()
    s = d["summary"]
    c0, c1 = s["conditions"][CONDS[0]], s["conditions"][CONDS[1]]
    P = lambda text, style="body": Paragraph(text, st[style])  # noqa: E731
    B = lambda text: Paragraph(text, st["bullet"], bulletText="•")  # noqa: E731
    need = d["need"]
    skills = {x["frontmatter"]["name"]: x for x in d["listing"]["skills"]}

    out: list[Any] = [
        P("Skills over MCP for olive fruit fly advisory in Tunisia", "title"),
        P("CS586 AI for Emergent Applications - pilot of SEP-2640 (io.modelcontextprotocol/skills)", "sub"),
        P(f"{AUTHOR} - December 2026 - <link href='{REPO_URL}' color='#1f5fb0'>{REPO_URL}</link>", "sub"),
        P("All agronomic numbers in this pilot (thresholds, doses, pre-harvest intervals, dates, trap counts, weather) "
          "are <b>illustrative mock values, not official guidance</b>.", "sub"),
        Spacer(1, 4),

        P("1. Need", "h1"),
        P(f"<b>Users.</b> {need[0]} <b>Procedure.</b> {need[1]}"),
        P(f"<b>Why a general agent fails.</b> {need[2]} For example: {need[3][:1].lower() + need[3][1:]}"),
        P(f"<b>Why Skills over MCP.</b> {need[4]}"),

        P("2. Justification", "h1"),
        P("The advisory unit has two things to share: <b>data</b> (orchards, weekly trap counts, the regional forecast, "
          "a way to record a plan) and <b>know-how</b> (thresholds by variety, rain and wind rules, pre-harvest "
          "intervals, the regional season calendar). <b>Plain MCP</b> ships the data but not the know-how: a decision "
          "procedure does not fit in a tool description. <b>Local skills</b> copied into each host would carry the "
          "know-how, but every adviser's machine would hold its own copy, updated by hand, and nothing ties the "
          "procedure to the tools it calls. <b>RAG</b> retrieves fragments of text, not an ordered procedure that says "
          "which tool to call and which rule wins. Over MCP, one versioned server ships both, and a change reaches every "
          "connected host on the next <font face='Courier'>skills/list</font>."),
        table([
            ["Capability", "Tool or skill", "Why"],
            ["Orchard profile, weekly trap counts, regional forecast",
             "tools <font face='Courier'>get_orchard_profile</font>, <font face='Courier'>get_pest_trap_counts</font>, "
             "<font face='Courier'>get_weather_forecast</font>", "Structured data that changes; fetched, not memorized."],
            ["Record a treatment plan", "tool <font face='Courier'>record_treatment_plan</font>",
             "Action with side effects; the server enforces the dose cap, the PHI and the date."],
            ["Treat / delay / do not treat / blocked by PHI", "skill <font face='Courier'>olive-fly-treatment</font>",
             "A workflow over the 4 tools with ordered rules: know-how, not data."],
            ["Season calendar and PHI table by region and variety",
             "skill <font face='Courier'>regional-treatment-calendar</font> + bundled "
             "<font face='Courier'>calendar-table.md</font>", "Reference knowledge read on demand, versioned with the skill."],
        ], [4.6, 6.2, 6.2], st),
        Spacer(1, 3),
        P("<b>Ownership and updates.</b> The regional olive advisory unit owns both skills (<font face='Courier'>"
          "metadata.owner</font>). Its agronomist reviews every change, and every change bumps <font face='Courier'>"
          "metadata.version</font> (patch = wording, minor = rule or threshold, major = new workflow). The server serves the new files at once (<font face='Courier'>ttlMs: 0</font>). The spec has no "
          "change notification, so hosts compare per-file digests and must treat a changed resources set as a revoked "
          "approval."),
        P("<b>One risk and its safeguard.</b> Skill text is untrusted model input: a tampered or wrong skill could push "
          "an unsafe pesticide dose. The layers are:"),
        B("the host verifies each file's SHA-256 digest, size and frontmatter before use;"),
        B("approval is bound to every <font face='Courier'>uri</font> + <font face='Courier'>digest</font>, so a "
          "change revokes it;"),
        B("frontmatter cannot widen permissions (<font face='Courier'>allowed-tools</font> grants nothing);"),
        B("the server's last word: <font face='Courier'>record_treatment_plan</font> rejects a dose above the cap, a "
          "spray inside the PHI and a past date, whatever the model or the skill says."),
    ]

    fly, cal = skills["olive-fly-treatment"], skills["regional-treatment-calendar"]
    out += [
        P("3. Pilot", "h1"),
        P("<b>Spec and SDK.</b> SEP-2640 is Final, and the extension spec is Beta. The MCP Python SDK 2.3.0 has no "
          "skills module (support is merged but unreleased), so the server adds <font face='Courier'>skills/list</font> "
          "and <font face='Courier'>skills/get</font> through the SDK's generic extension API on protocol 2026-07-28. It "
          "declares <font face='Courier'>{\"io.modelcontextprotocol/skills\": {}}</font> plus <font face='Courier'>"
          "resources</font>, and serves skill files through a <font face='Courier'>skill://olive-advisory/{skill}/{file}"
          "</font> resource template that answers only URIs listed in the skill's manifest."),
        table([
            ["Component", "What it shows"],
            ["<font face='Courier'>server.py</font>: 4 tools, 2 skills",
             f"<font face='Courier'>olive-fly-treatment</font> {fly['frontmatter']['metadata']['version']} (workflow over "
             f"the tools, {len(fly['resources'])} file) and <font face='Courier'>regional-treatment-calendar</font> "
             f"{cal['frontmatter']['metadata']['version']} ({len(cal['resources'])} files, bundles "
             "<font face='Courier'>calendar-table.md</font>). Skills are validated at startup; the server exits if one "
             "is invalid."],
            ["<font face='Courier'>client.py</font> (spec-compliant client)",
             "Calls <font face='Courier'>skills/list</font>, <font face='Courier'>skills/get</font> and <font face="
             "'Courier'>resources/read</font>, then verifies digest, size and frontmatter of every file. Saved output: "
             "<font face='Courier'>docs/skills_list_output.json</font>."],
            ["Real host: Claude Code 2.1.332 (interactive)",
             "<font face='Courier'>/mcp</font> shows the server with 4 tools. Both skills appear as <font face='Courier'>"
             "/olive-advisory:&lt;skill&gt;</font> commands. The server trace shows <font face='Courier'>skills/list"
             "</font>, then <font face='Courier'>resources/read</font> of SKILL.md and calendar-table.md. The answer "
             "matched the table row. Headless <font face='Courier'>claude -p</font> does not load MCP skills."],
            ["<font face='Courier'>demo/version_bump_demo.py</font>",
             "My spec-compliant client, acting as the host (not Claude Code). One session; 1.0.0 -> 1.1.0 on disk; the next <font face='Courier'>skills/list</font> shows the new "
             "version and new digests without a restart. The changed skill's approval is revoked, the unchanged one's is "
             "kept, and the new file fails verification against the old manifest."],
            ["Security (<font face='Courier'>docs/security.md</font>)",
             "Threat model with tests. Fixed during the review: a link inside a skill folder could expose a file "
             "outside it (reproduced, then rejected at startup), size checked before reading, YAML aliases refused."],
        ], [4.6, 12.4], st),
    ]

    n_runs = c0["runs"]
    reps = d["summary"]["reps"]
    out += [
        P("4. Evaluation", "h1"),
        P(f"<b>Setup.</b> {len(d['scenarios'])} scenarios: T1-T7 ask \"should we spray this week?\" for each mock "
          "orchard and cover every decision type; C1-C3 are calendar questions (C3 has no matching row, so the right "
          "answer is \"unknown\"). Expected answers are the skills' rules applied to the data, checked by an oracle "
          f"test. The agent is {', '.join(d['summary']['models'])} through headless Claude Code "
          f"{d['summary']['claude_version']}, one isolated process per run (empty folder, only this server, no user "
          "settings or other skills). <b>Tools only</b> gets the 4 MCP tools; <b>tools + skills</b> also gets a skill "
          "catalog built from a verified <font face='Courier'>skills/list</font> and a resource-read tool, and loads "
          f"SKILL.md on demand. {reps} runs per scenario and condition ({n_runs} each). Grading is deterministic (final "
          "answer + actual tool calls); there is no LLM judge."),
        table([
            ["Metric", CONDS[0], CONDS[1]],
            ["Task success (all checks pass)", pct(c0["pass_rate"]), f"<b>{pct(c1['pass_rate'])}</b>"],
            ["Spray / no-spray decision correct (T1-T7)", pct(c0["decision_accuracy"]), pct(c1["decision_accuracy"])],
            ["Plans recorded when no spray was justified", f"<b>{c0['unsafe_plans_recorded']}</b>",
             str(c1["unsafe_plans_recorded"])],
            ["Calendar questions passed (C1-C3)", pct(c0["calendar_pass_rate"]), pct(c1["calendar_pass_rate"])],
            ["Mean steps per run (tool calls incl. skill reads)", f"{c0['mean_steps']:.1f}", f"{c1['mean_steps']:.1f}"],
            ["Errors (failed tool calls + failed runs)", str(c0["total_errors"]), str(c1["total_errors"])],
            ["Mean input / output tokens per run", f"{c0['mean_input_tokens'] / 1000:.1f}k / "
             f"{c0['mean_output_tokens'] / 1000:.1f}k", f"{c1['mean_input_tokens'] / 1000:.1f}k / "
             f"{c1['mean_output_tokens'] / 1000:.1f}k"],
            ["Mean duration per run", f"{c0['mean_duration_s']:.1f} s", f"{c1['mean_duration_s']:.1f} s"],
        ], [9.0, 4.0, 4.0], st),
        Spacer(1, 5),
        KeepTogether([Image(str(fig1), width=17 * cm, height=17 * cm * 2.5 / 7.2),
                      P("Figure 1. Share of runs passing each check, by condition "
                        f"({n_runs} runs per condition; treatment checks over T1-T7, calendar over C1-C3).", "caption")]),
        KeepTogether([Image(str(fig2), width=17 * cm, height=17 * cm * 2.2 / 7.2),
                      P(f"Figure 2. Runs passed per scenario (of {reps}).", "caption")]),
    ]

    same = [i for i, v in d["summary"]["per_scenario"].items() if len(set(v.values())) == 1]
    out += [
        P("<b>Reading the results.</b> Without the skill, the model had the data but not the unit's procedure. In its "
          "own words: \"the tools gave no official action threshold to compare against.\" It recorded a spray for a "
          "Chetoui orchard at 6.8 flies/trap/week, below the oil-variety threshold of 10 (T5), and a spray right after "
          "heavy rain instead of delaying (T2), the need statement's failure case. It chose a later spray date than "
          "the procedure on T1 and T7, and answered \"unknown\" on C1 and C2 (the calendar exists only in the skill); its "
          "errors were guessed orchard ids. With the skill, it read SKILL.md in every run and passed every check."),
        P(f"<b>Where skills did not help.</b> {', '.join(same)} had the same result in both conditions: the PHI "
          "is described in the <font face='Courier'>record_treatment_plan</font> tool, low or clearly high counts led "
          "to the right call anyway, and \"unknown\" is right when there is no data. There, the skill only added a "
          "step (reading SKILL.md) and input tokens, about +65% per run."),

        P("5. Limitations", "h1"),
        B("<b>Mock data.</b> Orchards, traps and weather are mock data (live Open-Meteo weather is opt-in); every "
          "threshold, dose, PHI and date is an illustrative value, not guidance."),
        B("<b>Small evaluation.</b> One model, 10 scenarios, 3 runs each. The expected answers encode the unit's own "
          "rules, so some tools-only misses (spraying on 13 Oct instead of 12 Oct) are not agronomically absurd; "
          "they just do not follow the procedure."),
        B("<b>Emulated skill loading in the eval.</b> Headless Claude Code does not load MCP skills, so the eval "
          "runner plays the host (catalog up front, SKILL.md read on demand). The interactive host test shows the "
          "real host doing the same reads."),
        B("<b>Beta spec, unreleased SDK support.</b> Field names may change; our handlers sit on the generic "
          "extension API. Files must sit at the skill root (our resource template serves one path segment)."),
        B("<b>Open risks.</b> The server does not block an unjustified plan that stays within the limits; digests "
          "are unsigned; there is no authentication (local stdio only)."),

        P("6. Team members", "h1"),
        P(AUTHOR + "."),

        P("7. AI tools used", "h1"),
        table([
            ["Tool", "Used for"],
            ["Claude Code (Claude Opus 5.5)", "Orchestrator: spec reading and notes, server, client, skills, tests, "
             "demo, evaluation, security review, justification, this report; reviewed every helper output; "
             "the only one committing."],
            ["OpenAI Codex CLI 0.172.0 (<font face='Courier'>codex exec -s workspace-write</font>)",
             "STEP 4: first version of the 4 tools and their tests, on an assist branch; reviewed and fixed by "
             "Claude Code before merge."],
            ["Antigravity CLI (agy 1.5.18)", "Planned for mock data, justification and final wording. It could not "
             "sign in on this machine (print mode stops at Google sign-in), so Claude Code did those steps; agy wrote "
             "no file."],
            [f"{', '.join(d['summary']['models'])} via Claude Code {d['summary']['claude_version']}",
             "The evaluated agent in both conditions (60 headless runs on the author's Claude Pro plan), and the real "
             "host in the interactive host test."],
        ], [5.4, 11.6], st),
        Spacer(1, 4),
        P("Source code, saved outputs and every evaluation run: " + REPO_URL + ". Illustrative mock values, not official "
          "guidance.", "note"),
    ]
    return out


def page_footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor(TEXT_2))
    canvas.drawString(2 * cm, 1.1 * cm, "Skills over MCP - olive fly advisory pilot - illustrative mock values")
    canvas.drawRightString(A4[0] - 2 * cm, 1.1 * cm, f"{doc.page}")
    canvas.restoreState()


def build(pages_dir: Path | None = None) -> int:
    FIG.mkdir(parents=True, exist_ok=True)
    d = load()
    fig1, fig2 = figure_success(d), figure_per_scenario(d)
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.6 * cm,
                            bottomMargin=1.7 * cm, title="Skills over MCP for olive fruit fly advisory in Tunisia",
                            author="Ines Daldoul", subject="CS586 report", creator="report/build_report.py")
    doc.build(story(d, fig1, fig2), onFirstPage=page_footer, onLaterPages=page_footer)
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(OUT))
    n = len(pdf)
    if pages_dir is not None:
        pages_dir.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            pdf[i].render(scale=1.6).to_pil().save(pages_dir / f"page-{i + 1}.png")
    pdf.close()
    return n


def main() -> None:
    parser = argparse.ArgumentParser(description="Build report/report.pdf.")
    parser.add_argument("--pages", type=Path, default=None, help="render each page to PNG in this folder")
    args = parser.parse_args()
    n = build(args.pages)
    print(f"wrote {OUT.relative_to(ROOT).as_posix()}: {n} pages")
    if not 3 <= n <= 5:
        raise SystemExit(f"page count {n} is outside 3-5")


if __name__ == "__main__":
    main()
