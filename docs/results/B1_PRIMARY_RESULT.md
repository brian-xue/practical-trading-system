# B-1 primary family result: B-1a disclosure similarity and B-1b new risk factors (2017-2021)

Run 2026-12-19 by Brian on his Mac, the single registered historical look under the frozen
pre-registrations, revision 3.1:

- `docs/prereg/B1A_DISCLOSURE_SIMILARITY_DRAFT.md`, SHA-256 `520a30a3618d982e83ebf67e66791726cf543a58eb90f7d4e3feb92b3b06a448`
- `docs/prereg/B1B_NEW_RISK_FACTORS_DRAFT.md`, SHA-256 `1aa96467aca54a3715224b814d7b20c7b9f2911420d006d4cbaeee822c845ac2`
- config sha256 `5325cc99621805b23280e3bb6bc69e5a3c8ef15c8c05fb8bf895e64942150699`; freeze commit
  0582ef9, ledger `B1-freeze-0001`.

Ledger: attempt `B1-0001` failed before any result (a crash in a sensitivity; see
`docs/results/B1_ATTEMPT_0001_FAILURE.md`); repeat `B1-0002` (repeat of B1-0001, git deda821,
clean tree), outcome `B1-outcome-0002` `completed`. Report
`reports/b1/b1_primary__20261219-9937b0a1a223__520a30a31aa96467.json`, SHA-256
`9790994c3c3157157b3d236c47787988a630013bc5708e53d7b4158996bd9ea6` (matches the outcome row).
Preflight inside the run: ok, no problems, nothing pending; signal-set, event-set and pinned-file
hashes equal the frozen bindings. Snapshots: text corpus `20261219-9937b0a1a223`, prices
`20261218-9f8669cb0850`, facts `20261216-5cad21be81a9`, aux `20261216-68454a05e4e7`. 10,000
bootstrap draws, 6-month blocks, seed 20261219 (the frozen values).

Everything below is measured from that report except where a line says otherwise.

## Outcome

| | B-1a similarity → next-month return | B-1b new risk-factor share → 63-session volatility |
|---|---|---|
| Frozen outcome | **stop_equivalent** | **stop_insufficient** |
| Evidence level | 0 (effect inside the equivalence margin) | 0 (not enough evidence either way) |
| Prospective eligibility | no | no |

**B-1a.** The mean monthly partial rank IC is +0.0027 (t 0.34). The robust TOST, which uses the
largest of the three standard errors (here the block bootstrap's), places the IC inside ±0.02:
90% interval −0.011 to +0.017, TOST p 0.023. Under the frozen rule this is a stop with
equivalence. What it shows is that the IC is smaller than 0.02 in absolute value. It does not
show that the IC is zero: the realistic effect sizes written down before the run (0.01 to 0.015)
are inside the interval and were never within reach of this sample (simulated power 31% at 0.01).

**B-1b.** The coefficient on the new-sentence rank is −0.031 log variance per unit of rank, the
opposite of the registered sign (t −0.85, not beyond −1.645). The robust TOST uses the
issuer-clustered standard error, 0.048, and fails (p 0.077; 90% interval about −0.111 to +0.049
against a margin of ±0.10). This is stop_insufficient: a stop for the registered direction, not
evidence that the feature carries no volatility information. The Driscoll-Kraay-only TOST would
have passed (p 0.033). That is exactly the case revision 3.1 was written for: the time-only
standard error understates the uncertainty when issuers repeat, so no equivalence claim is made.

## Primary family (Holm, one-sided, all three legs must pass)

| | B-1a | B-1b |
|---|---|---|
| Primary test: estimate, t, raw p | IC 0.0027, t 0.34, p 0.37 (Newey-West lag 3, df 58) | β −0.031, t −0.85, p 0.80 (Driscoll-Kraay lag 4, df 56) |
| Holm, primary | 0.74 | 0.80 |
| Holm, block bootstrap | 0.48 (raw 0.24) | 0.84 (raw 0.84) |
| Holm, issuer leg | 0.71 (two-way issuer × month, t 0.37) | 0.74 (issuer-clustered, t −0.65) |
| Support | no | no |

No p was missing in any family.

## Secondary family (Benjamini-Hochberg, q 0.10)

| Secondary | Estimate | BH q | Pass |
|---|---|---|---|
| B-1b return (more new risk text → lower return) | IC 0.0086, t 1.25, raw p 0.11 | 0.33 | no |
| B-1b out-of-sample forecast vs HAR (squared error) | augmented model worse, t −2.47 | 0.99 | no |
| B-1a net return above 0.10% a month | net 0.056% a month, t −0.39 vs threshold | 0.98 | no |

A secondary cannot rescue a failed primary, and none passed.

## B-1a economics (top fifth minus all, net of 3 bp half-spread)

- Gross 0.067% a month, net 0.056% a month (about 0.67% a year), t 0.50 against zero. The frozen
  economic threshold is 0.10% a month net; the one-sided p of exceeding it is 0.65.
- Mean monthly turnover 36%, mean cost 0.011% a month. Break-even half-spread 0.19%.
- These are paper figures on a model of costs; no trading.

## B-1b forecasting against HAR (pre-registered secondary and diagnostics)

Expanding-window, strictly causal forecasts, 1,894 forecasts over 52 months from 2017-06-01.

| Loss | HAR | HAR + feature | Difference (augmented minus HAR, per forecast), t |
|---|---|---|---|
| MSE of log variance | 1.5811 | 1.5821 | worse by 0.0010, t −2.47 |
| MAE of log variance | 0.8771 | 0.8779 | worse by 0.0008, t −2.18 |
| QLIKE | 1.8475 | 1.8488 | worse by 0.0013, t −2.74 |

- Out-of-sample R² of the augmented model relative to HAR: −0.07%. The augmented model is
  slightly worse in every year (2017-2021), as expected when a parameter with no information is
  estimated. The four claims of section 6 of the B-1b pre-registration stand as: (1) no
  statistically significant incremental predictor; (2) no better out-of-sample forecasts;
  (3) no basis for risk-management use; (4) not tested (Stage 3).
- Calibration diagnostic of the baseline itself (same in both models): realised log variance is
  on average 0.46 above the HAR forecast, and the Mincer-Zarnowitz slope is 0.58. This is a
  property of the HAR baseline on this target, worth knowing before any Stage 3 volatility work;
  it is not a B-1 finding and does not change either model comparison.

## Stability and sensitivities (not tested, not corrected)

B-1a IC by year: 2017 +0.004, 2018 −0.023, 2019 −0.012, 2020 +0.009, 2021 +0.039 (3 of 5 positive).

| B-1a sensitivity | IC | t |
|---|---|---|
| raw term-frequency cosine | 0.0028 | 0.38 |
| point-in-time TF-IDF cosine | 0.0016 | 0.22 |
| full document | 0.0006 | 0.07 |
| MD&A only | −0.0003 | −0.03 |
| Item 1A only | 0.0102 | 1.69 |
| parser v2 | 0.0030 | 0.37 |
| fresh filings only (55 months) | −0.0073 | −0.54 |
| fiscal-change pairs dropped | 0.0027 | 0.33 |
| non-financial, complete fundamentals | 0.0151 | 1.45 |
| sector-neutral ranks | 0.0038 | 0.50 |

B-1b yearly February-April slopes: −0.077, +0.011, +0.041, −0.215, −0.081 (2 of 5 positive).

| B-1b sensitivity | β | t (Driscoll-Kraay) |
|---|---|---|
| removed-sentence share | −0.008 | −0.18 |
| 1 − Jaccard similarity | −0.027 | −0.83 |
| no boilerplate removal | −0.049 | −1.33 |
| parser v2 | −0.025 | −0.69 |
| fiscal-change pairs dropped | −0.031 | −0.84 |
| before the November 2020 Regulation S-K change (47 months) | −0.034 | −0.72 |
| after it (11 months) | −0.078 | −1.58 |

Read plainly: no sensitivity reverses the reading. Parser v2 against v3 changes nothing material,
which is what the B-0 ranking-stability work predicted. Two B-1a sensitivities (Item 1A only, and
non-financial complete-case) have larger point estimates. They are two of ten untested,
uncorrected views chosen before the run, the largest of ten such numbers is expected to look like
this by chance, and neither may be promoted. Any use of them would need a new pre-registration and
prospective data only, never this window again. Every B-1b sensitivity has the opposite sign to the
hypothesis, none beyond the critical value.

## What this result does and does not establish

- Historical discovery evidence only. Neither hypothesis reached level 1, so neither is a
  candidate for a forward specification, and the forward-only confirmation policy has nothing to
  act on.
- B-1a: within 2017-2021 the year-over-year similarity of S&P 500 periodic filings did not predict
  next-month returns beyond the price and fundamental controls by as much as 0.02 IC, and the
  paper net return was below the 0.10% a month bar. Smaller effects (0.01) are neither shown nor
  ruled out.
- B-1b: no evidence that a higher share of new Item 1A sentences predicts higher 63-session
  volatility beyond HAR, and adding it made out-of-sample forecasts very slightly worse. The design
  could not have shown absence (power about 15% at the threshold), so the volatility idea is not
  disproved.
- The 2017-2021 window is now used for these two estimands. No rerun under changed settings, no
  threshold change, and no reversed (opposite-sign) strategy follows from this result.
