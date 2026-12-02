# Justification: why Skills over MCP for olive fly advisory

Spec facts used here come from [spec-notes.md](spec-notes.md). Numbers come from the STEP 9 evaluation
([eval/results.md](../eval/results.md)). All agronomic values are illustrative mock values, not official guidance.

## The choice

The regional olive advisory unit has two things to share with every adviser's AI assistant:
- **data**: orchards, weekly trap counts, the regional weather forecast, and a way to record a treatment plan;
- **know-how**: the procedure for deciding whether, when and how to treat (trap thresholds by variety, the rain and wind
  rules, pre-harvest intervals) and the regional season calendar.

A general assistant has neither. Asked "should I spray?", it falls back on calendar spraying
([need-statement.md](need-statement.md)).

**Plain MCP (tools only)** ships the data but not the know-how. Tool descriptions can carry a little of it, but a
decision procedure does not fit in a tool description. In our evaluation, the same model with the same 4 tools
passed 40% of the runs (12/30). Without the skills it:
- recorded 6 sprays that the unit's rules do not justify;
- could not answer 2 of the 3 calendar questions, because the calendar exists only in the skill.

With the two skills it passed 100% (30/30).

**Local skills** (a skill folder copied into each host) would carry the know-how. But every adviser's machine would
hold its own copy, so a rule change has to reach every copy by hand, and nothing ties the procedure to the tools it
calls. Over MCP, one server ships both, the host fetches skills when it needs them, and a change made by the unit
reaches every connected host on the next `skills/list` (version-bump demo: same session, no restart).

**RAG** over the unit's documents would retrieve fragments of text that are relevant to a question. It would not
deliver an ordered procedure that says which tool to call, in what order, and which rule wins when rules conflict
(our skill's rules 1-5). A skill is the whole procedure, loaded as a unit and verified file by file.

So the procedure is a **skill**, the data is a set of **tools**, and both come from the same versioned MCP server.

## Capability, tool or skill, and why

| Capability | Tool or skill | Why |
|---|---|---|
| Orchard profile (region, variety, harvest date) | tool `get_orchard_profile` | Structured data that changes per orchard. |
| Weekly trap counts with trend | tool `get_pest_trap_counts` | Fresh numbers from the monitoring network. |
| Regional weather forecast | tool `get_weather_forecast` | Live or mock data; must be fetched, not memorized. |
| Record a treatment plan | tool `record_treatment_plan` | An action with side effects; the server enforces the dose cap and the PHI. |
| Treat / delay / don't treat / blocked by PHI | skill `olive-fly-treatment` | A multi-step workflow over the 4 tools with ordered rules: know-how, not data. |
| Season calendar and PHI table by region and variety | skill `regional-treatment-calendar` + bundled `calendar-table.md` | Reference knowledge that a model reads when needed; versioned with the skill. |

## Ownership and updates

- **Owner:** the regional olive advisory unit. Each skill's frontmatter carries `metadata.owner` and `metadata.version`.
- **How a change ships:**
  1. The unit's agronomist reviews the change.
  2. The author bumps `metadata.version`: patch for wording, minor for a rule or threshold, major for a new workflow.
  3. The new files are served on the next request (`ttlMs: 0`).
- **How hosts notice:** the spec has no change notification, so hosts compare the per-file digests in a new
  `skills/list` result. A changed resources set revokes the earlier approval. See
  [version_bump_output.txt](version_bump_output.txt).

## One risk and its safeguard

**Risk:** skill text is untrusted model input. A tampered or simply wrong skill could push an unsafe pesticide dose,
or a spray inside the pre-harvest interval.

**Safeguards, in layers:**
1. **The host checks every file before use.** It compares the SHA-256 digest and the size with the manifest, and the
   frontmatter field by field with the `skills/list` entry (`client.py`).
2. **Approval is bound to the resources set.** The spec binds a per-skill approval to every `uri` and `digest`, so
   changed files revoke it and the user is asked again (version-bump demo).
3. **Frontmatter cannot widen permissions.** `allowed-tools` grants nothing, and no tool on this server runs code.
4. **The server has the last word on safety.** `record_treatment_plan` rejects a dose above the product's cap, a
   spray inside the PHI, and a date in the past, whatever the skill or the model says.

The spec itself states that digests are unsigned and are not a security boundary, so layer 4 is the one that holds
if the server's own content is wrong. Details and tests: [security.md](security.md).
