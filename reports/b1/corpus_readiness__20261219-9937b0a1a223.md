# B-1 corpus readiness, snapshot 20261219-9937b0a1a223

Text only: no price, return or volatility was read. Parser v3 frozen sha256 `ec8181f5a36d540f4827c2e744a208b5932b9d24295465c245439c060c4df076` (matches freeze: True).

## Scale
- companies 627, filings listed 23706, originals 23114
- fetch status {'cached': 23114, 'skipped_amendment': 592}
- stored GB 5.57 (budget 50.0), hours 0.64 (budget 12.0); within budget: True

## Pair outcomes (reason counts)
- 10-K:mdna: {'ok': 4637, 'no_comparable_prior': 638, 'section_missing_current': 448, 'section_missing_prior': 41}
- 10-K:risk_factors: {'ok': 4952, 'no_comparable_prior': 638, 'section_missing_current': 161, 'section_missing_prior': 13}
- 10-Q:mdna: {'ok': 14575, 'no_comparable_prior': 1898, 'section_missing_current': 761, 'section_missing_prior': 52}

## Point in time versus retrospective boilerplate (median rank correlation by cohort)
- cosine_nostop: 0.9997 (mean abs diff 0.00024)
- new_share: 0.9999 (mean abs diff 0.00068)

## Distributions
- sim: {'n': 19556, 'p1': 0.7947, 'p5': 0.8763, 'p25': 0.937, 'p50': 0.9611, 'p75': 0.9768, 'p95': 0.9889, 'p99': 0.9936, 'share_at_or_above_0_999': 0.0006, 'share_at_or_below_0_001': 0.0}
- rf_new_share: {'n': 4952, 'p1': 0.0441, 'p5': 0.097, 'p25': 0.1906, 'p50': 0.2799, 'p75': 0.3891, 'p95': 0.6065, 'p99': 0.8374, 'share_at_or_above_0_999': 0.0002, 'share_at_or_below_0_001': 0.0}
- sim_tfidf: {'n': 19556, 'p1': 0.5977, 'p5': 0.7407, 'p25': 0.8678, 'p50': 0.9221, 'p75': 0.9561, 'p95': 0.9821, 'p99': 0.9907, 'share_at_or_above_0_999': 0.0007, 'share_at_or_below_0_001': 0.0}
- sim_v2: {'n': 19548, 'p1': 0.7939, 'p5': 0.8761, 'p25': 0.9369, 'p50': 0.9611, 'p75': 0.9768, 'p95': 0.9889, 'p99': 0.9936, 'share_at_or_above_0_999': 0.0006, 'share_at_or_below_0_001': 0.0}
- full_cosine_nostop: {'n': 20514, 'p1': 0.8576, 'p5': 0.919, 'p25': 0.962, 'p50': 0.9773, 'p75': 0.9871, 'p95': 0.9944, 'p99': 0.9967, 'share_at_or_above_0_999': 0.0001, 'share_at_or_below_0_001': 0.0}

Full detail in the JSON beside this file.
