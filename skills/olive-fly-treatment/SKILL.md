---
name: olive-fly-treatment
description: Decide whether, when and how to treat an olive orchard against olive fruit fly (Bactrocera oleae) in Tunisia, using the orchard profile, weekly trap counts, the regional weather forecast and the pre-harvest interval, then record the plan and write an adviser-facing recommendation. Use when asked "should I spray", "treat olive fly", "is a treatment justified", or for any olive fly treatment decision for an orchard_id.
metadata:
  version: "1.0.0"
  owner: "regional-olive-advisory-unit"
---

# Olive fly treatment decision (workflow)

> **Illustrative mock values, not official guidance.** Every threshold, dose and interval below is a
> mock value for a university pilot. Never present these numbers as an official recommendation.

This skill replaces calendar-based spraying. A treatment is recommended **only** when trap counts justify it,
the weather allows it, and the pre-harvest interval (PHI) is respected.

## Tools you must call, in this order

1. `get_orchard_profile(orchard_id)`: read `region`, `variety`, `planned_harvest_start`, `last_treatment`
   and `reference_date`. **`reference_date` is "today"** for every date rule below. Never use your own idea of the date.
2. `get_pest_trap_counts(orchard_id, weeks=4)`: read `latest` (newest week, flies/trap/week) and `trend`.
3. `get_weather_forecast(region, days=7)`: use the orchard's `region`. The **treatment window** is the first
   3 forecast days (`reference_date`, +1, +2).
4. Decide with the rules below (no tool call).
5. `record_treatment_plan(orchard_id, product, dose_l_per_ha, date)`, called **only if the decision is TREAT**.
   Never call it for DELAY, DO NOT TREAT or BLOCKED BY PHI.
6. Write the recommendation (template at the end).

If a tool returns an error (for example an unknown `orchard_id`), stop. Report the error to the adviser and do not guess values.

## Decision rules (illustrative mock values)

Apply the rules in this order. The first rule that matches gives the decision.

### Rule 1: Trap threshold

| Variety | Use | Treat if `latest` (flies/trap/week) is at least |
|---|---|---|
| Chemlali, Chetoui, Zarrazi, Oueslati | oil | **10** |
| Meski, Picholine | table | **3** |

If `latest` is below the threshold, the decision is **DO NOT TREAT**: keep weekly monitoring.
A rising `trend` below the threshold is a reason to re-check next week, not to spray.

### Rule 2: Rain

If any day in the treatment window has `rain_mm` >= **5**, the decision is **DELAY**. Rain washes bait sprays off.
Re-check the forecast and trap count after the rain. Do not record a plan.

### Rule 3: Wind (choosing the spray date)

The spray date is the **earliest** day in the treatment window with `wind_kmh` <= **25** and `rain_mm` < **1**.
If no day in the window qualifies, the decision is **DELAY**.

### Rule 4: Pre-harvest interval (PHI)

| Product | Max dose (L/ha) | Default dose (L/ha) | PHI (days) |
|---|---|---|---|
| spinosad-bait | 1.5 | 1.0 | 7 |
| deltamethrin | 0.5 | 0.4 | 14 |

- Use **spinosad-bait at 1.0 L/ha** by default.
- Check: spray date + PHI must be **on or before** `planned_harvest_start`.
- If the check fails, the decision is **BLOCKED BY PHI**. Do not spray. Do not switch to another product to get
  around the PHI (deltamethrin's PHI is longer). Advise early harvest planning and post-harvest sanitation instead.
- Never exceed the max dose. The server rejects it anyway.

### Rule 5: Treat

If none of the rules above stopped you, the decision is **TREAT**. Call `record_treatment_plan` with the chosen product,
dose and spray date. If the server rejects the plan, report the rejection reason. Do not retry with a higher dose
or a different date to force it through.

## When NOT to spray (summary)

- The latest trap count is below the variety threshold.
- Rain of 5 mm or more is forecast in the 3-day window.
- No calm, dry day (wind <= 25 km/h, rain < 1 mm) in the window.
- Spray date + PHI falls after the planned harvest start.
- **Never** recommend spraying "because it is the usual date" (calendar spraying).

## Recommendation template (adviser-facing, at most 120 words)

```
Orchard: <orchard_id> <name> (<region>, <variety>), today = <reference_date>
Decision: TREAT | DELAY | DO NOT TREAT | BLOCKED BY PHI
Evidence: trap count <latest> flies/trap/week (threshold <t>, trend <trend>); weather <key facts in the window>;
          PHI <phi> days, harvest from <planned_harvest_start>
Action: <product, dose L/ha, date, plan_id> | <what to do instead>
Re-check: <date or condition>
Note: illustrative mock values, not official guidance.
```

## Owner and update process

- **Owner:** the regional olive advisory unit (an agricultural extension service). It owns the thresholds, products
  and PHIs above, and the data tools on the same MCP server.
- **Update process:** changes are reviewed by the unit's agronomist. Every change bumps `metadata.version`
  (semantic versioning: patch for wording, minor for a rule or threshold change, major for a new workflow).
  The MCP server serves the new file immediately, and hosts detect the change through the new version and file digest.
