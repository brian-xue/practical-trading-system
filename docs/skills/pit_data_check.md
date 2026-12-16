# Skill: point-in-time data check

1. Run `uv run python scripts/s2_0_availability.py --snapshot <id>`: every dataset needs a
   rule (`missing_rule` empty), no missing public times, no negative lags.
2. A new dataset gets a rule in `pts.data.availability.AVAILABILITY_RULES` first, with its
   status (exact, date_only, assumed, effective).
3. Fund-holdings universes use `availability: filing_date` with
   `reports/audit/nport_filing_dates.json`.
4. Use `lookahead_violations(public_from, used_at)` in tests of any new feature.
5. Delistings: set `delisting_resolution_file` to the snapshot's
   `reports/s2_0/delisting_sec__<id>.json` and report `imputed_share`.
