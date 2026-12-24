# Experiment 1 — Frozen confirmation protocol

Protocol version: `exp1-confirmation-v1`. Written 2026-12-24 after the Stage B exploration
(`results/exploration.json`, seed 20261227, 300 paths per cell) and before any confirmation path
was simulated. The runner is `scripts/p4e1_confirm.py`; every constant that decides the outcome
is in that file and is committed together with this document. A smoke test on 40 paths was run
only to check that the script executes; its output was discarded and is not evidence.

Changing anything below after the run requires a new protocol version and new seeds. If the run
fails for a technical reason, it may be repeated with the same seeds only for a fix that does
not change any policy, metric, cell or rule, and the repeat is recorded in the results document.

## 1. What is being confirmed

The exploration suggested four claims. Confirmation tests them on fresh paths.

1. **Daily immediate following of a noisy target is expensive.** At 5 bp and above, rebalancing
   the capped-linear target every session loses to the Phase 3 weekly policy by several
   percentage points a year, because most of its turnover follows forecast noise.
2. **Slower trading helps only above some cost level, and the right speed depends on cost.**
   At 5 bp weekly full rebalancing was best among pure position rules; at 20 bp monthly
   rebalancing and partial adjustment with alpha 0.05–0.1 were better. A pre-specified
   cost-scaled partial rule (alpha = 0.2·√(5 bp / ĉ)) is tested as a rule that needs only the
   cost estimate.
3. **No-trade bands do not help when the target itself is noisy.** Bands were designed for
   drift around a stable target; here about 70% of turnover comes from names entering and
   leaving the target, which a band cannot absorb.
4. **Smoothing the forecast before sizing captures more of the signal at lower turnover than
   any rule applied to the finished target.** This is a forecasting-layer change. It is
   reported separately from position management, and its size depends on how short-lived the
   forecast errors are (cell C4 tests the case where errors persist).

## 2. Cells

Seed 20261228, path ids 0–3999 in every cell (4,000 paired paths). Ten assets, 1,008 sessions,
252-session warm-up, capped linear target at 70% requested gross with a 25% cap, eligibility
f > 0, next-open execution, sells before buys, buys scaled to available cash, $100,000 capital
and fractional shares unless stated.

| Cell | Environment | Cost (bp, one way) | Role |
|---|---|---:|---|
| C0 | base | 0 | diagnostic: frictionless reference, not tested |
| C1 | base | 5 | **primary** |
| C2 | base | 20 | **primary** |
| C3 | base, forecast one session stale | 5 | robustness |
| C4 | persistent forecast errors (AR 0.9) | 5 | conditional |
| C5 | zero predictive information | 5 | negative control |
| C6 | signal vanishes at session 630 | 20 | deterioration; window after the break |
| C7 | signal inverts for sessions 630–755 | 5 | deterioration; windows during and after |
| C8 | slow signal, half-life 60 sessions | 20 | slow signal |
| C9 | base, whole shares, $10,000, $1 minimum fee | 5 | small account |

Environment definitions are the `env()` table in `scripts/p4e1_explore.py`, copied into the
results file in full.

Secondary family (Phase 3 ranking): seed 20261229, 2,000 paths, base environment at 5 bp (R1)
and 20 bp (R2), targets equal-eligible, capped linear, top-3 and fixed fractional, each run
under weekly immediate, monthly immediate and forecast EWMA 5 + partial 0.5.

## 3. Policies (parameters frozen)

| Policy | Layer | Parameters | Why it is here |
|---|---|---|---|
| A5 immediate weekly | position | full move to target every 5th session; path p trades on offset p mod 5 | **Baseline**: the Phase 3 policy. The per-path offset is an implementable control for timing luck. |
| A1 immediate daily | position | full move every session | Confirms claim 1. |
| A21 immediate monthly | position | full move every 21st session; offset p mod 21 | Lower-frequency benchmark. |
| B partial 0.2 | position | alpha 0.2 every session | The simple partial rule; best region at 5 bp in exploration. |
| B partial, cost-scaled | position | alpha = clip(0.2·√(5 bp / ĉ), 0.02, 1), ĉ = the policy's cost estimate | Tests whether a theory-shaped speed rule beats one fixed speed. Gives 0.2 at 5 bp and 0.1 at 20 bp. |
| D band 0.05 to boundary, zero exit | position | absolute band 5 pp, trade to the nearest edge, exit fully when the target is zero | Band representative (best band in exploration). |
| A5 weekly, exposure-matched to the band | benchmark | weekly, target gross 0.58 | The band holds less (mean intraday gross 0.57 vs 0.69 in exploration); this benchmark removes the exposure difference. Calibrated on exploration paths only. |
| F forecast EWMA 10 | forecasting | EWMA of each forecast with a 10-session half-life, then immediate daily | Smoothing alone. |
| F forecast EWMA 5 + B partial 0.5 | forecasting + position | 5-session forecast EWMA, then alpha 0.5 | Best combined rule in exploration at both costs. |
| F forecast Kalman + B partial 0.5 | forecasting + position | steady-state Kalman filter with persistence and noise share estimated from the forecast's own lag-1 and lag-2 autocorrelations, then alpha 0.5 | The informed, estimated-parameter version of smoothing. |

Removed after exploration, with the reason:

- Fixed and relative bands to target, cost-aware bands, the minimum-benefit rule (observable
  and oracle persistence) and band-then-partial: all lost to weekly immediate by 3–29 pp at
  5–20 bp; the band and benefit rules also drifted to 0.85–1.0 gross unless forced to exit at
  a zero target. One band is kept to confirm the negative result.
- Eligibility hysteresis: raised turnover in some settings and lost 2.5–4 pp at 5 bp; its
  combination with partial 0.2 was within 0.2 pp of weekly at 5 bp.
- Asymmetric speeds: changed exposure (0.26 to 1.0 gross), so any return difference is an
  exposure effect; no version was close at matched exposure.
- Target smoothing (EWMA, moving average, tranching): moving average 5 ≈ weekly rebalancing
  (8.58% vs 8.55% at 5 bp); target EWMA ≈ partial adjustment, as the algebra predicts. Kept
  out as duplicates.
- Partial alpha outside 0.1–0.33: dominated at every tested cost except 0 and 1 bp (where
  daily full adjustment wins) and 50 bp (where alpha 0.05 or monthly wins).
- Forecast EWMA 3 and 20, Kalman alone, Kalman weekly: bracketed by the kept versions.
- A linear-quadratic controller (policy J): with one decay rate and renormalisation to fixed
  gross it reduces to partial adjustment (architecture §8), so it adds nothing here.

## 4. Metrics

Primary: annualised log growth of marked-to-market wealth, per path; comparisons are paired
differences on identical paths.

Reported for every policy and cell: arithmetic return, volatility, maximum drawdown, share of
paths with drawdown above 20%, daily 5% expected shortfall, terminal wealth quantiles,
probability of loss, turnover, cost drag, gross return before costs, forecast capture
(attribution of return to the predictable component), realised intraday gross, orders,
reversals, unfilled events, holding period, Sharpe ratio (supplementary). Cells C6 and C7 add
annualised log growth inside the stated windows.

## 5. Hypothesis tests and multiple comparisons

Primary family, 20 tests, Holm–Bonferroni at familywise alpha 0.05:

- In each of C1 and C2, each of the eight candidates against A5, one-sided (candidate better):
  A1, A21, B partial 0.2, B cost-scaled, band, forecast EWMA 10, EWMA 5 + partial 0.5,
  Kalman + partial 0.5. (16 tests)
- In each of C1 and C2, Kalman + partial 0.5 against EWMA 5 + partial 0.5, two-sided. (2)
- In each of C1 and C2, the band against the exposure-matched weekly benchmark, two-sided. (2)

Everything else (cells C3–C9, all windows, the ranking family) is secondary and reported with
unadjusted 95% intervals, labelled as such. Standard errors are cross-path standard errors of
paired differences; p-values use the normal approximation (n = 4,000).

## 6. Classification (brief §15), per candidate and cell, against A5

Margin m = 0.5 pp a year of log growth (the minimum economically meaningful effect).

- **A Economic improvement**: Holm-adjusted p < 0.05 (unadjusted in secondary cells),
  difference ≥ m, realised gross within 5% of A5, and mean maximum drawdown not worse by more
  than 2 pp. If the first two hold but exposure or drawdown differs, the label says so.
- **B Operational improvement**: turnover at most 75% of A5's and the lower 95% bound of the
  difference ≥ −m (non-inferior).
- **C Risk improvement**: mean maximum drawdown at least 2 pp lower; the growth cost is
  reported.
- **E**: otherwise. Sub-labels: *inferior* if the upper 95% bound is below −m; *equivalent*
  only if the whole 90% interval lies inside ±m (an insignificant difference alone is never
  called equivalence); *no robust improvement* otherwise.
- Across the two primary cells: **robust** if A or B in both; **D conditional** if A or B in
  one and inferior in the other (whether the condition is observable at decision time is
  discussed in the results); otherwise as above.

Forecasting-layer policies are classified with the same rules and labelled as forecasting
findings, not position-management findings.

## 7. Sample size

Exploration paired standard deviations of the per-path log-growth difference against A5 were
2.8–4.4 pp (largest for monthly rebalancing). With 4,000 paths the standard error is at most
0.07 pp. For a one-sided test at the strictest Holm level (0.05/20) with 80% power, the
detectable difference is about (2.81 + 0.84) × 0.07 ≈ 0.26 pp, below the 0.5 pp margin. The
ranking family at 2,000 paths has standard errors of about 0.1 pp.

## 8. Predictions written before the run

From exploration (not acceptance criteria; recorded to make surprises visible): A1 inferior in
C1 and C2; A21 inferior in C1 and better in C2 (conditional on cost); B partial 0.2 slightly
worse than A5 in C1 and close in C2; cost-scaled partial equal to B 0.2 in C1 and better than
A5 in C2; the band inferior in both, also against its exposure-matched benchmark; all three
forecasting-layer rules better by 3–6 pp in both; Kalman + partial worse than EWMA 5 +
partial, more so at 20 bp; forecasting gains much smaller in C4; in C5 every policy's
forecast capture near zero and the cheaper policies ahead only by costs saved.

## 9. Runtime

Measured: 23 s per 400-path chunk per cell for all ten policies on one core. Ten cells × ten
chunks plus the ranking family ≈ 2,600 CPU seconds, about 12–15 minutes on four workers.
