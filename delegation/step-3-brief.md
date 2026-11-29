# STEP 3 brief for Antigravity (agy): mock data

You are a helper. You only write the 3 files listed below. Claude Code reviews and commits your work.

## Hard rules
- Edit ONLY these files: `data/orchards.json`, `data/pest_traps.json`, `data/weather.json`.
  Replace their current placeholder content completely.
- Do NOT touch any other file. Do NOT create other files. Do NOT run git. Do NOT install anything.
- Do NOT read or create `.env` or anything outside this repository folder.
- **Illustrative mock values.** Every number is illustrative, not official agronomic guidance. Each file
  MUST have the top-level key `"_note": "Illustrative mock data, not official guidance"` (exact string).
- Valid JSON, UTF-8, 2-space indent, no comments, no trailing commas. Dates are `YYYY-MM-DD`.
- Acceptance test (do not edit it): `tests/test_data.py`. Your files must satisfy every check in it.

## The mock world
- Reference date ("today" in the mock world): **2026-10-12** (a Monday). Each file has a top-level
  `"reference_date": "2026-10-12"`.
- Regions (exact spelling): `Sfax`, `Sidi Bouzid`, `Kairouan`, `Zaghouan`, `Beja`, `Zarzis`.
- Illustrative decision rules that later steps will use. The data must make each scenario below come out right under them:
  - Treatment threshold on the **latest** week's `flies_per_trap_per_week`:
    oil varieties (`Chemlali`, `Chetoui`, `Zarrazi`, `Oueslati`) >= **10**; table varieties (`Meski`, `Picholine`) >= **3**.
  - Rain rule: `rain_mm` >= **5** on any of the first 3 forecast days (2026-10-12 .. 2026-10-14) -> delay.
  - Wind rule: do not spray on a day with `wind_kmh` > **25**.
  - Products (illustrative): `spinosad-bait` has a pre-harvest interval (PHI) of 7 days and a max dose of 1.5 L/ha. `deltamethrin` has a PHI of 14 days and a max dose of 0.5 L/ha.
  - A spray on date D is blocked if D + PHI days > `planned_harvest_start`.

## File 1: `data/orchards.json`
```json
{
  "_note": "Illustrative mock data, not official guidance",
  "reference_date": "2026-10-12",
  "orchards": [
    {
      "orchard_id": "ORC-SFX-01",
      "name": "string",
      "region": "Sfax",
      "variety": "Chemlali",
      "tree_age_years": 35,
      "area_ha": 4.5,
      "planned_harvest_start": "2026-11-20",
      "last_treatment": {"product": "spinosad-bait", "date": "2026-09-10"}
    }
  ]
}
```
Exactly these 7 orchards. Fields are exactly as above: `tree_age_years` is an int, `area_ha` a float between 0.5 and 20, and `last_treatment.product` is one of the two products. `last_treatment.date` falls between 2026-08-01 and 2026-10-05, or `last_treatment` is `null` for at most one orchard. Names are short Tunisian-sounding farm names (e.g. "Henchir Ben Salah").

| orchard_id | region | variety | planned_harvest_start | role in the scenarios |
|---|---|---|---|---|
| ORC-SFX-01 | Sfax | Chemlali | 2026-11-20 | **TREAT**: latest count >= 10 and rising, Sfax dry and calm |
| ORC-SBZ-02 | Sidi Bouzid | Chemlali | 2026-11-25 | **DELAY for rain**: latest count >= 10, heavy rain on days 1-2 |
| ORC-KRN-03 | Kairouan | Chemlali | 2026-11-15 | **DO NOT SPRAY**: every week <= 4 (low pressure), Kairouan dry |
| ORC-ZAG-04 | Zaghouan | Chetoui | 2026-10-16 | **PHI BLOCKS**: latest count >= 10, Zaghouan dry, but harvest in 4 days |
| ORC-BJA-05 | Beja | Chetoui | 2026-11-30 | **DO NOT SPRAY**: latest count 5-8 (below 10), Beja rainy |
| ORC-ZRZ-06 | Zarzis | Zarrazi | 2026-11-10 | **TREAT on a calm day**: latest count >= 10, dry, wind > 25 on 10-12 and 10-13, <= 20 on 10-14 |
| ORC-SFX-07 | Sfax | Meski | 2026-10-30 | **TREAT (table olive)**: latest count 4-6 (>= 3 table threshold, below the oil threshold) |

## File 2: `data/pest_traps.json`
```json
{
  "_note": "Illustrative mock data, not official guidance",
  "reference_date": "2026-10-12",
  "trap_counts": [
    {"orchard_id": "ORC-SFX-01", "week_start": "2026-08-31", "flies_per_trap_per_week": 2.0}
  ]
}
```
- Exactly 6 weeks per orchard with `week_start` = 2026-08-31, 2026-09-07, 2026-09-14, 2026-09-21,
  2026-09-28, 2026-10-05 (Mondays), so 42 records. Sort by orchard_id, then week_start.
- `flies_per_trap_per_week` is a non-negative float with one decimal. Use a believable autumn build-up
  (low in early September, rising into October), except ORC-KRN-03, which stays low.
- The **latest week is 2026-10-05**. Its values must match the roles in the table above.

## File 3: `data/weather.json`
```json
{
  "_note": "Illustrative mock data, not official guidance",
  "reference_date": "2026-10-12",
  "forecasts": [
    {"region": "Sfax", "date": "2026-10-12", "temp_max_c": 29.0, "temp_min_c": 19.0, "rain_mm": 0.0, "wind_kmh": 12.0}
  ]
}
```
- Exactly 7 days (2026-10-12 .. 2026-10-18) for each of the 6 regions, so 42 records. Sort by region, then date.
- Floats with one decimal. Use plausible October values: `temp_max_c` 20-34, `temp_min_c` 10-22 and below
  `temp_max_c`, `rain_mm` >= 0, `wind_kmh` 3-45.
- Constraints:
  - `Sfax`, `Kairouan`, `Zaghouan`: `rain_mm` < 1 and `wind_kmh` <= 20 on days 10-12 .. 10-14.
  - `Sidi Bouzid`: `rain_mm` >= 15 on 10-12 and 10-13.
  - `Beja`: `rain_mm` >= 5 on at least 2 of 10-12 .. 10-14.
  - `Zarzis`: `rain_mm` < 1 on 10-12 .. 10-14; `wind_kmh` > 25 on 10-12 and 10-13; <= 20 on 10-14.

## Done means
The three files are rewritten, and `.venv\Scripts\python.exe -m pytest -q tests/test_data.py` would pass.
Reply with a short list of what you wrote. Do not run git.

## Outcome (recorded by Claude Code)
- agy 1.5.18 (`C:\Users\Dell\AppData\Local\agy\bin\agy.exe`, not on PATH) was run once with
  `-p ... --mode accept-edits --sandbox --print-timeout 15m`. It stopped at Google sign-in ("authentication timed out")
  because print mode cannot complete an interactive login. Interactive login then required a Google Cloud project ID.
- With the user's agreement ("do it yourself"), Claude Code wrote the three data files from this same brief.
  They pass `tests/test_data.py` (14 checks).
