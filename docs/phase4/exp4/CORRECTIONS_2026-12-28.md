# Experiment 4 corrections, 2026-12-28

Documentation only. No simulation was rerun, the frozen protocol (`PROTOCOL.md`, `protocol.json`)
and all results files are unchanged, and no verdict or recommendation changes. Found in a review
of commit cecb4fd.

1. **Units of the Q1 "expected wealth" column (`FINAL_REPORT.md` section 3).** The column showed
   −0.6%, −3.1% and −6.1% for 3, 12 and 24 months. Those numbers were the difference in mean
   terminal wealth in points of contributed capital (`d_mean_W_over_contrib`; the 12-month value
   came from `confirm.json` H1a, the others from `explore_delay.json`). As a percent of the
   invest-now mean wealth the changes are −0.4%, −2.2% and −4.6% (`mech_dist.json`, A1, 5 years:
   mean wealth 1.416 now, 1.411, 1.385 and 1.351 per $1 deposited). The column is relabelled and
   the values replaced. The 12-month figure agrees with the analytic 2.26% (`MATH_FOUNDATIONS.md`
   section 3). The headline "1.2% of terminal wealth" in the memo, confirmation report and roadmap
   is the protocol's log measure; it now reads "1.2 log points (about 2.2% of mean wealth)".
   `EXPLORATION_RESULTS.md` already defines its EW column as percent of contributions and is
   unchanged. No figure plotted this quantity.

2. **Bottom line of `RECOMMENDATION_MEMO.md` (and the one-line result in `README.md`).** It said
   every wait, reserve or dip rule "lowered expected wealth by more than it lowered risk compared
   with simply holding a lower allocation". The evidence does not show that they were worse than
   holding the same lower exposure: the 12-month schedule (H1b, +0.275) and the 10% reserve (H3b,
   +0.254) were slightly ahead of their exposure-matched glides, inside the 0.5 margin
   (Equivalent). The sentence now says they lowered expected wealth with no meaningful advantage
   over holding the same lower exposure.

   *Later note (revision v2):* the +0.275 and +0.254 above came from a glide that lagged the
   schedule by one month. With the lag removed they are +0.003 and +0.011 (`CORRECTIONS_V2.md`
   section 1).

3. **H6b wording.** Summaries now say the same thing everywhere: with contribution-led rebalancing,
   H6a needed no sales and realised no gain; H6b sold about 80% less (0.33 against 1.65 of
   contributions) and realised about 60% less gain (0.117 against 0.287); trading cost was about
   80% lower in both. Files: `FINAL_REPORT.md`, `RECOMMENDATION_MEMO.md`,
   `CONFIRMATION_RESULTS.md`, `../ROADMAP.md`.
