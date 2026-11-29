---
name: regional-treatment-calendar
description: Answer olive fruit fly calendar questions for Tunisian olive regions (Sfax, Sidi Bouzid, Kairouan, Zaghouan, Beja, Zarzis) by variety, such as when to install traps and start monitoring, when the main fly-risk window is, and when the typical harvest window starts, using the bundled calendar-table.md. Use for "when should I start monitoring", "when is the risk period", "when is harvest" or "latest spray date before harvest" questions.
metadata:
  version: "1.0.0"
  owner: "regional-olive-advisory-unit"
---

# Regional olive fly calendar

> **Illustrative mock values, not official guidance.** The dates in the bundled table are mock values for a
> university pilot.

## How to use this skill

1. Read the bundled file **[calendar-table.md](calendar-table.md)**. Its resource URI sits next to this
   `SKILL.md`: `.../regional-treatment-calendar/calendar-table.md`. Answer **only** from that table.
2. Find the row for the asked **region and variety**. If the user gives an `orchard_id` and not a region or variety,
   call `get_orchard_profile(orchard_id)` to get them.
3. Answer with the exact dates from the row (monitoring start, main fly-risk window, typical harvest window)
   and quote the row's note if it has one.
4. For "latest spray date before harvest", compute **harvest window start minus the product's PHI**, using the PHI
   table in calendar-table.md. If the orchard has its own `planned_harvest_start`, that date takes priority over
   the regional window.
5. If the region and variety pair is **not in the table**, say so plainly. Do not guess and do not borrow another
   region's row without saying so. Suggest contacting the regional advisory unit.

## Rules

- The calendar tells you **when to watch**, not **when to spray**. Never recommend a spray only because a date in the
  calendar has arrived. Treatment decisions need trap counts, weather and the PHI (see the `olive-fly-treatment` skill).
- Give dates as day and month (e.g. "15 Sep"). Windows repeat every season.
- End the answer with: "Illustrative mock values, not official guidance."

## Owner and update process

- **Owner:** the regional olive advisory unit (an agricultural extension service). It maintains `calendar-table.md`
  from its regional monitoring network.
- **Update process:** the unit reviews the table before each season. Any change to the table or to this file bumps
  `metadata.version`. The bundled file is listed in the skill's resources with its own digest, so hosts see the change.
