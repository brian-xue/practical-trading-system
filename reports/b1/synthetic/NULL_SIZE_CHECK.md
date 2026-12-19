# B-1 null size check (synthetic only, 2026-12-19)

> **Correction (2026-12-19, later the same day).** The explanation in "Why longer lags do not fix
> it" below is not supported. A follow-up on the same 200 seeds (`reports/b1/validation/REV2_DIAGNOSIS.md`)
> found the same over-dispersion with the issuer effect set to zero, no persistent signal, and a
> reused random stream in this harness. On 1,000 fresh worlds (`reports/b1/validation/VALIDATION_REPORT.md`)
> revision 2's family-wise rate is 5.4%, so the 10% here was mostly Monte Carlo noise in 200 worlds.
> Revision 2 does over-reject when issuer effects are strong (10.7% in scenario S4), which is the
> case the issuer-aware test is kept for. The text below is left as written.

No real outcome was read. Every number below comes from simulated worlds built by
`src/pts/text/b1_synthetic.py`.

## What was run

- `uv run python scripts/b1_run.py synthetic --seed 101 --draws 199 --replications 200`
  -> `b1_primary__synthetic__seed101.json`. 200 null worlds and 200 planted worlds (seeds
  1101-1300), the full B-1a and B-1b tests, Holm at family-wise 0.05 over {B-1a, B-1b}.
- `scripts/b1_null_diagnostic.py` on the same 200 null seeds -> `null_diagnostic__seed1101-1300.json`
  (Newey-West lags, IC autocorrelation, issuer-clustered t).

The synthetic B-1a world has a persistent issuer return effect (sd 0.4% a month, about 1/20 of the
idiosyncratic noise) that is independent of the signal, and a signal that persists for months per
issuer. B-1b has persistent issuer volatility levels.

## Result

Rejection rates after Holm at family-wise 0.05 (200 worlds each):

| Rule | Null B-1a | Null B-1b | Null family (nominal 0.05) | Planted B-1a | Planted B-1b |
|---|---|---|---|---|---|
| analytic test alone | 0.060 | 0.070 | 0.125 | 0.950 | 1.000 |
| analytic and bootstrap (draft revision 2) | 0.060 | 0.040 | 0.100 | 0.930 | 1.000 |
| analytic, bootstrap and issuer-clustered (draft revision 3) | 0.040 | 0.010 | 0.050 | 0.915 | 1.000 |

- Revision 2's rule falsely supported at least one primary in 20 of 200 null worlds (binomial 95%
  interval about 6% to 15%), twice the nominal 5%. That is a material size problem for a rule that
  is meant to be used once.
- Revision 3's rule: 10 of 200 (5.0%). Cost in the planted world: B-1a 0.930 to 0.915.

## Why longer lags do not fix it

| B-1a null, raw one-sided p < 0.025 | Rate |
|---|---|
| Newey-West lag 3 | 0.060 |
| Newey-West lag 6 | 0.075 |
| Newey-West lag 12 | 0.085 |
| block bootstrap, 6-month blocks | 0.075 |
| issuer-clustered t > 1.96 | 0.045 |

Mean null IC autocorrelation: −0.03, −0.02, −0.02, −0.02 at lags 1, 2, 3, 6. There is no serial
correlation to correct. A fixed issuer effect that happens to correlate with a persistent signal
shifts every month's IC by the same amount in a given world. Demeaning removes that constant from
any time-series variance estimate, so Newey-West and month-block bootstraps cannot see it. The
issuer-clustered test sees it because it treats all months of an issuer as one cluster.

The issuer-clustered t is not perfect on its own (B-1a standard deviation 1.15 across null worlds
instead of 1.0), which is why it is added as a third agreeing inference and not used alone.

## Limits

- One dependence model. Real issuer effects may be larger or smaller; the check shows that the
  revision 2 rule can be oversized and that revision 3 is not, under this model.
- 199 bootstrap draws (the real run uses 10,000); the smallest bootstrap p is 0.005, below every
  threshold used here.
- The planted effects are much larger than realistic ones, so the planted columns show that the
  rule can detect a strong effect, not the real power. Power is in the drafts' analytic tables.
