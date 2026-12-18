# C-1 readiness report (2026-12-18)

Answer to Brian's 04:02Z brief. No predictive return has been read. Code: commit 131c6f1
(C-0 Amendment 7, overlap report, zero-bar check). Pre-registrations:
`docs/prereg/C1_PRIMARY_FAMILY.md` (H-E1, H-N2) and `docs/prereg/H_E2_FORWARD_SPEC.md`.

## 1. Where each concern stands

| Concern | Finding | Resolution |
|---|---|---|
| Exit-price requirement (Amendment 6) | Correct: requiring an exit bar is look-ahead and removes events whose stock disappears, often by merger | C-0 Amendment 7: entry needs only the entry bar; exits classified and valued, never dropped; regression test added |
| Earnings exclusion | Look-ahead confirmed earlier and fixed (Amendment 5); still in force | No change |
| 2017-2021 removal gap | Failed (27.3 against 20), threshold unchanged | Retained with the caveat (PANEL_COVERAGE section 9) |
| IR identity | Gardner Denver bars under IR before 2020-03-02 | Kept absent; IR events in that span are not entered |
| BK, IP, MMC | Checked (2026-12-18): Alpaca returns full 2017-2021 history for BK, IP, MMC, BLL, WLTW, JEC and BHGE now; the snapshot lacks it. My ticker-change guess was wrong. STI needs `asof`; AABA and WYND are listed under later tickers | Targeted patch written (`scripts/patch_missing_bars.py`), new snapshot, no row changed; needs Brian's yes |
| Missingness by category | No entry bar: H-E1 2.5%, H-N2 1.7%, departures 2.3%, completed acquisitions 13% (7 of 52) | Reported; only 2.01 is concentrated, and it is not a C-1 hypothesis |
| H-E1 / H-N2 overlap | 0 shared filings; 348 shared issuers; 357 H-E1 events (26%) overlap an H-N2 window of the same issuer; monthly count correlation 0.47 | Joint block bootstrap keeps the dependence; Bonferroni planning bound stays valid |

Points where my reading differs slightly from the brief: none that change the design. Two notes.
The H-E1 and H-N2 counts quoted in the brief (1,389 and 2,118) are the Amendment 6 counts, which
the brief itself shows are biased low; the binding counts come from the Amendment 7 rerun and will
lie between those and the Amendment 5 counts (1,431 and 2,157). And for stock-for-stock mergers the
panel has no target-to-acquirer link, so those positions are valued at the target's last close;
the error has mean zero under the null, and a robustness check drops them.

## 2. Sample counts and power

| Hypothesis | Amendment 6 (superseded) | Amendment 7 (binding) | Needed for 1.0% at k = 2 |
|---|---|---|---|
| H-E1 core mean | 1,389 / 0.90% (0.99%) | **1,395 / 0.90% (0.99%)** | 1,366 |
| H-N2 2.03 mean | 2,118 / 0.73% (0.80%) | **2,120 / 0.73% (0.80%)** | 1,366 |

H-E1 passes at k = 2 with a margin of 29 events and is not comfortably powered. H-N2 has room.
The patch below can only add events.

## 3. Remaining material limitations

1. Removal-selection gap failed; mergers and acquisitions may relate to both families.
2. Delisting returns are heuristic (no free source); sensitivity scenarios are pre-specified.
3. No exhibit or text split: H-E1 mixes good and bad agreements, H-N2 mixes certification and
   distress. Both are two-sided means with weak sign predictions.
4. Power is planned at sigma 8%; a higher realized sigma lowers H-E1's power below 80%.
5. Historical admission is eligibility for a historical test, not confirmation (forward-only).

## 4. Track B

The 150-company text audit is accepted as sufficient. Waiting on the 30-section hand read
(`reports/b0/spot_check__20261216-5cad21be81a9.md`, labels in the matching CSV, pass at 27 of 30;
score with `scripts/b0_score_spot_check.py`). After it passes I draft the B-1a and B-1b
pre-registrations. The item 5.02 blind read stays optional and blocks nothing.

## 5. Stopping rule for infrastructure work

After the two Mac runs below and one data correction if the BK/MMC hypothesis is confirmed, the
infrastructure and feasibility audit is closed. New issues are classified by what they could affect:

| Issue | Affects | Material? | Status |
|---|---|---|---|
| Exit-bar look-ahead | point-in-time validity, sample selection | yes | fixed (Amendment 7) |
| Earnings look-ahead | point-in-time validity | yes | fixed (Amendment 5) |
| IR wrong company | security identity | yes, for its events | fixed (Amendment 6) |
| BK, MMC and eight other members without bars | sample selection | yes, for C-1 counts | one targeted patch, then one rerun (awaiting yes) |
| Removal gap | sample selection | limitation | accepted with caveat |
| Heuristic delisting returns | economic conclusions | limitation | sensitivity scenarios |
| No acquirer link for stock mergers | interpretation | minor | robustness (f) |
| Current-day CIK map for history | identity | minor (99.2% matched) | backlog |
| Exhibit-type split | interpretation | not for this family | backlog (H-N3) |
| CLI flag mismatches in probe scripts | engineering | no | fixed |

Required before execution, but not infrastructure: the run script `scripts/c1_primary.py`
(written and tested on synthetic data before any return is read), and, before H-E2 activates, a
forward 8-K collector.

## 6. Decisions and commands still needed from Brian

Update 2026-12-18 05:30Z: the Amendment 7 rerun is in (4c9d4d7). Remaining:

1. Yes or no to the targeted patch. If yes (Mac):

```
git pull
uv run python scripts/patch_missing_bars.py
uv run python scripts/missing_history_check.py --snapshot latest:sp500_daily_v1_patch1
uv run python scripts/panel_coverage.py --snapshot latest:sp500_daily_v1_patch1
uv run python scripts/c0_eligible_power.py --panel latest:sp500_daily_v1_patch1
git add reports && git commit -m "Bar patch and C-1 power rerun" && git push
```

2. Review `C1_PRIMARY_FAMILY.md` (counts now filled in) and `H_E2_FORWARD_SPEC.md` (activation
   proposed for 2027-02-01).
3. The B-0 hand read (27 of 30). The 5.02 blind read is optional.

After item 1 the infrastructure audit is closed.
