# B-1 validation tables (generated)

Config SHA-256 at summary: `9f336285c1b4097399449c5e94b207495a49146e5fc362f528f366b9246ea584`

## Null and partial-null scenarios (rate, Clopper-Pearson 95% interval)

| Scenario | n | B-1a supported | B-1b supported | Family (locked rev 3.1) | rev 2 rule family | rev 3 pooled-cluster family | analytic only family |
|---|---|---|---|---|---|---|---|
| S0_baseline_null | 1000 | 1.9% (1.1-2.9) | 1.4% (0.8-2.3) | 3.1% (2.1-4.4) | 5.4% (4.1-7.0) | 3.2% (2.2-4.5) | 8.9% (7.2-10.8) |
| S1_partial_b1a_effect | 400 | 67.0% (62.2-71.6) | 2.2% (1.0-4.2) | 67.2% (62.4-71.8) | 71.8% (67.1-76.1) | 67.0% (62.2-71.6) | 75.8% (71.2-79.9) |
| S2_partial_b1b_effect | 400 | 2.2% (1.0-4.2) | 15.2% (11.9-19.1) | 16.8% (13.2-20.8) | 25.5% (21.3-30.1) | 16.8% (13.2-20.8) | 35.0% (30.3-39.9) |
| S3_weak_issuer_null | 300 | 2.0% (0.7-4.3) | 1.3% (0.4-3.4) | 3.3% (1.6-6.0) | 6.3% (3.9-9.7) | 2.7% (1.2-5.2) | 10.3% (7.1-14.3) |
| S4_strong_issuer_null | 300 | 3.3% (1.6-6.0) | 2.7% (1.2-5.2) | 5.7% (3.3-8.9) | 10.7% (7.4-14.7) | 5.0% (2.8-8.1) | 13.0% (9.4-17.3) |
| S5_industry_null | 300 | 1.3% (0.4-3.4) | 5.0% (2.8-8.1) | 6.3% (3.9-9.7) | 9.7% (6.6-13.6) | 6.7% (4.1-10.1) | 12.7% (9.1-17.0) |
| S6_timevarying_vol_null | 300 | 2.7% (1.2-5.2) | 2.0% (0.7-4.3) | 4.7% (2.6-7.7) | 9.0% (6.0-12.8) | 4.0% (2.1-6.9) | 11.3% (8.0-15.5) |
| S7_unbalanced_null | 300 | 2.3% (0.9-4.8) | 2.0% (0.7-4.3) | 4.3% (2.3-7.3) | 6.3% (3.9-9.7) | 4.3% (2.3-7.3) | 9.7% (6.6-13.6) |
| S8_correlated_null | 300 | 1.3% (0.4-3.4) | 2.0% (0.7-4.3) | 3.3% (1.6-6.0) | 8.0% (5.2-11.7) | 3.3% (1.6-6.0) | 10.3% (7.1-14.3) |
| S9_correlated_partial_b1b | 300 | 2.0% (0.7-4.3) | 11.7% (8.3-15.8) | 13.3% (9.7-17.7) | 21.3% (16.8-26.4) | 13.3% (9.7-17.7) | 29.3% (24.2-34.8) |

S1 and S2 carry a real effect in one hypothesis; their family rate is not an error rate.

## Per-hypothesis rules under the baseline null (S0)

| Rule | B-1a | B-1b |
|---|---|---|
| analytic_only | 3.5% (2.5-4.8) | 6.0% (4.6-7.7) |
| rev2_analytic_bootstrap | 3.0% (2.0-4.3) | 2.8% (1.9-4.0) |
| rev3_pooled_cluster | 2.0% (1.2-3.1) | 1.5% (0.8-2.5) |
| rev3_1_locked | 1.9% (1.1-2.9) | 1.4% (0.8-2.3) |

## Equivalence (stop_equivalent) at and beyond the margins

| Scenario | Hypothesis | True effect | Robust TOST, stop_equivalent | NW/DK-only TOST and t < 1 |
|---|---|---|---|---|
| S0_baseline_null | B-1a | 0 (inside) | 56.7% (53.6-59.8) | 61.8% (58.7-64.8) |
| S0_baseline_null | B-1b | 0 (inside) | 0.0% (0.0-0.4) | 7.5% (5.9-9.3) |
| S1_partial_b1a_effect | B-1a | IC +0.02 (upper margin) | 4.8% (2.9-7.3) | 5.0% (3.1-7.6) |
| P4_b1a_ic_0.030 | B-1a | IC +0.03 (beyond) | 0.0% (0.0-1.8) | 0.0% (0.0-1.8) |
| T1_lower_boundary | B-1a | IC -0.02 (lower margin) | 4.0% (2.1-6.9) | 5.0% (2.8-8.1) |
| T2_beyond_lower_boundary | B-1a | IC -0.025 (beyond) | 0.0% (0.0-1.2) | 0.7% (0.1-2.4) |
| T3_lower_boundary_strong_issuer | B-1a | IC -0.02, strong issuer effects | 4.3% (2.3-7.3) | 10.0% (6.9-14.0) |
| S2_partial_b1b_effect | B-1b | beta +0.10 (upper margin) | 0.0% (0.0-0.9) | 4.0% (2.3-6.4) |
| P6_b1b_beta_0.15 | B-1b | beta +0.15 (beyond) | 0.0% (0.0-1.8) | 0.5% (0.0-2.8) |
| T1_lower_boundary | B-1b | beta -0.10 (lower margin) | 0.0% (0.0-1.2) | 4.3% (2.3-7.3) |
| T2_beyond_lower_boundary | B-1b | beta -0.125 (beyond) | 0.0% (0.0-1.2) | 2.3% (0.9-4.8) |
| T3_lower_boundary_strong_issuer | B-1b | beta -0.10, strong issuer effects | 0.0% (0.0-1.2) | 3.3% (1.6-6.0) |

## Power of the complete locked rule (Holm, all three tests, gates)

| Scenario | Target | Achieved mean estimate | Statistical support | Economic threshold | Eligible prospective | Inconclusive | Any stop (wrong here) | stop_equivalent |
|---|---|---|---|---|---|---|---|---|
| P1_b1a_ic_0.005 | IC 0.005 | IC 0.0053, net 0.073%/mo | 16.0% (11.2-21.8) | 12.0% (7.8-17.3) | 1.0% (0.1-3.6) | 27.5% (21.4-34.2) | 56.5% (49.3-63.5) | 54.0% (46.8-61.1) |
| P2_b1a_ic_0.010 | IC 0.01 | IC 0.0100, net 0.134%/mo | 31.0% (24.7-37.9) | 26.5% (20.5-33.2) | 3.5% (1.4-7.1) | 44.0% (37.0-51.2) | 25.0% (19.2-31.6) | 24.5% (18.7-31.1) |
| P3_b1a_ic_0.015 | IC 0.015 | IC 0.0165, net 0.224%/mo | 69.5% (62.6-75.8) | 67.0% (60.0-73.5) | 25.0% (19.2-31.6) | 25.5% (19.6-32.1) | 5.0% (2.4-9.0) | 5.0% (2.4-9.0) |
| S1_partial_b1a_effect | IC 0.02 | IC 0.0204, net 0.291%/mo | 67.0% (62.2-71.6) | 65.2% (60.4-69.9) | 34.8% (30.1-39.6) | 26.8% (22.5-31.4) | 6.2% (4.1-9.1) | 4.8% (2.9-7.3) |
| P4_b1a_ic_0.030 | IC 0.03 | IC 0.0311, net 0.449%/mo | 99.5% (97.2-100.0) | 99.5% (97.2-100.0) | 94.5% (90.4-97.2) | 0.5% (0.0-2.8) | 0.0% (0.0-1.8) | 0.0% (0.0-1.8) |
| P5_b1b_beta_0.05 | beta 0.05 | beta 0.037 | 8.0% (4.6-12.7) | 8.0% (4.6-12.7) | 2.0% (0.5-5.0) | 34.0% (27.5-41.0) | 58.0% (50.8-64.9) | 0.0% (0.0-1.8) |
| S2_partial_b1b_effect | beta 0.1 | beta 0.094 | 15.2% (11.9-19.1) | 15.2% (11.9-19.1) | 2.0% (0.9-3.9) | 46.8% (41.8-51.8) | 38.0% (33.2-43.0) | 0.0% (0.0-0.9) |
| P6_b1b_beta_0.15 | beta 0.15 | beta 0.138 | 42.5% (35.6-49.7) | 42.5% (35.6-49.7) | 5.5% (2.8-9.6) | 48.0% (40.9-55.2) | 9.5% (5.8-14.4) | 0.0% (0.0-1.8) |

## Bootstrap draw count (S0 seeds, 1,999 against 10,000 draws)

- pairs: 200; both outcomes agree: 100.0% (98.2-100.0)
- family rate at 1,999: 3.0% (1.1-6.4); at 10,000: 3.0% (1.1-6.4)
- largest bootstrap p difference: 0.0313

## Pre-registered acceptance criteria

```
{
 "A1_baseline_fwer": {
  "pass": true,
  "count": 31,
  "n": 1000,
  "rate": 0.031,
  "ci95": [
   0.0212,
   0.0437
  ]
 },
 "A2_baseline_each": {
  "pass": true,
  "B-1a": {
   "count": 19,
   "n": 1000,
   "rate": 0.019,
   "ci95": [
    0.0115,
    0.0295
   ]
  },
  "B-1b": {
   "count": 14,
   "n": 1000,
   "rate": 0.014,
   "ci95": [
    0.0077,
    0.0234
   ]
  }
 },
 "A3_partial_nulls": {
  "S1_partial_b1a_effect": {
   "true_null": "B-1b",
   "count": 9,
   "n": 400,
   "rate": 0.0225,
   "ci95": [
    0.0103,
    0.0423
   ],
   "pass": true
  },
  "S2_partial_b1b_effect": {
   "true_null": "B-1a",
   "count": 9,
   "n": 400,
   "rate": 0.0225,
   "ci95": [
    0.0103,
    0.0423
   ],
   "pass": true
  },
  "S9_correlated_partial_b1b": {
   "true_null": "B-1a",
   "count": 6,
   "n": 300,
   "rate": 0.02,
   "ci95": [
    0.0074,
    0.043
   ],
   "pass": true
  }
 },
 "A4_alternative_dependence": {
  "S3_weak_issuer_null": {
   "count": 10,
   "n": 300,
   "rate": 0.0333,
   "ci95": [
    0.0161,
    0.0604
   ],
   "pass": true,
   "caution": false
  },
  "S4_strong_issuer_null": {
   "count": 17,
   "n": 300,
   "rate": 0.0567,
   "ci95": [
    0.0334,
    0.0892
   ],
   "pass": true,
   "caution": false
  },
  "S5_industry_null": {
   "count": 19,
   "n": 300,
   "rate": 0.0633,
   "ci95": [
    0.0386,
    0.0971
   ],
   "pass": true,
   "caution": false
  },
  "S6_timevarying_vol_null": {
   "count": 14,
   "n": 300,
   "rate": 0.0467,
   "ci95": [
    0.0257,
    0.0771
   ],
   "pass": true,
   "caution": false
  },
  "S7_unbalanced_null": {
   "count": 13,
   "n": 300,
   "rate": 0.0433,
   "ci95": [
    0.0233,
    0.073
   ],
   "pass": true,
   "caution": false
  },
  "S8_correlated_null": {
   "count": 10,
   "n": 300,
   "rate": 0.0333,
   "ci95": [
    0.0161,
    0.0604
   ],
   "pass": true,
   "caution": false
  }
 },
 "A5_false_equivalence": {
  "S1_partial_b1a_effect:B-1a": {
   "count": 19,
   "n": 400,
   "rate": 0.0475,
   "ci95": [
    0.0288,
    0.0732
   ],
   "pass": true
  },
  "T1_lower_boundary:B-1a": {
   "count": 12,
   "n": 300,
   "rate": 0.04,
   "ci95": [
    0.0208,
    0.0688
   ],
   "pass": true
  },
  "T1_lower_boundary:B-1b": {
   "count": 0,
   "n": 300,
   "rate": 0.0,
   "ci95": [
    0.0,
    0.0122
   ],
   "pass": true
  },
  "T2_beyond_lower_boundary:B-1a": {
   "count": 0,
   "n": 300,
   "rate": 0.0,
   "ci95": [
    0.0,
    0.0122
   ],
   "pass": true
  },
  "T2_beyond_lower_boundary:B-1b": {
   "count": 0,
   "n": 300,
   "rate": 0.0,
   "ci95": [
    0.0,
    0.0122
   ],
   "pass": true
  },
  "T3_lower_boundary_strong_issuer:B-1a": {
   "count": 13,
   "n": 300,
   "rate": 0.0433,
   "ci95": [
    0.0233,
    0.073
   ],
   "pass": true
  },
  "T3_lower_boundary_strong_issuer:B-1b": {
   "count": 0,
   "n": 300,
   "rate": 0.0,
   "ci95": [
    0.0,
    0.0122
   ],
   "pass": true
  },
  "S2_partial_b1b_effect:B-1b": {
   "count": 0,
   "n": 400,
   "rate": 0.0,
   "ci95": [
    0.0,
    0.0092
   ],
   "pass": true
  }
 },
 "A6_draw_count": {
  "pass": true,
  "pairs": 200,
  "both_outcomes_agree": {
   "count": 200,
   "n": 200,
   "rate": 1.0,
   "ci95": [
    0.9817,
    1.0
   ]
  },
  "family_1999": {
   "count": 6,
   "n": 200,
   "rate": 0.03,
   "ci95": [
    0.0111,
    0.0642
   ]
  },
  "family_10000": {
   "count": 6,
   "n": 200,
   "rate": 0.03,
   "ci95": [
    0.0111,
    0.0642
   ]
  },
  "max_abs_bootstrap_p_diff": 0.0313
 },
 "all_pass": true
}
```

Replications with a missing p: none
