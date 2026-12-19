# B-1 corpus readiness, snapshot 20261219-4e7af163d63f

Text only: no price, return or volatility was read. Parser v3 frozen sha256 `ec8181f5a36d540f4827c2e744a208b5932b9d24295465c245439c060c4df076` (matches freeze: True).

## Scale
- companies 20, filings listed 829, originals 800
- fetch status {'fetched': 720, 'cached': 80, 'skipped_amendment': 29}
- stored GB 1.34 (budget 50.0), hours 0.11 (budget 12.0); within budget: True

## Pair outcomes (reason counts)
- 10-K:mdna: {'ok': 148, 'section_missing_current': 30, 'no_comparable_prior': 21, 'section_missing_prior': 1}
- 10-K:risk_factors: {'ok': 172, 'no_comparable_prior': 21, 'section_missing_current': 7}
- 10-Q:mdna: {'ok': 476, 'no_comparable_prior': 61, 'section_missing_current': 57, 'section_missing_prior': 6}

## Point in time versus retrospective boilerplate (median rank correlation by cohort)
- cosine_nostop: 0.9999 (mean abs diff 9e-05)
- new_share: 1.0 (mean abs diff 7e-05)

## Distributions
- sim: {'n': 648, 'p1': 0.7273, 'p5': 0.8709, 'p25': 0.9281, 'p50': 0.9569, 'p75': 0.9747, 'p95': 0.9876, 'p99': 0.9928, 'share_at_or_above_0_999': 0.0, 'share_at_or_below_0_001': 0.0}
- rf_new_share: {'n': 172, 'p1': 0.0623, 'p5': 0.0969, 'p25': 0.1964, 'p50': 0.2819, 'p75': 0.3908, 'p95': 0.7094, 'p99': 0.9047, 'share_at_or_above_0_999': 0.0058, 'share_at_or_below_0_001': 0.0}
- sim_tfidf: {'n': 648, 'p1': 0.6219, 'p5': 0.7919, 'p25': 0.8773, 'p50': 0.9196, 'p75': 0.9606, 'p95': 0.9824, 'p99': 0.988, 'share_at_or_above_0_999': 0.0, 'share_at_or_below_0_001': 0.0}
- sim_v2: {'n': 648, 'p1': 0.7006, 'p5': 0.869, 'p25': 0.927, 'p50': 0.9569, 'p75': 0.9747, 'p95': 0.9876, 'p99': 0.9928, 'share_at_or_above_0_999': 0.0, 'share_at_or_below_0_001': 0.0}
- full_cosine_nostop: {'n': 718, 'p1': 0.8372, 'p5': 0.9174, 'p25': 0.9581, 'p50': 0.975, 'p75': 0.9878, 'p95': 0.9943, 'p99': 0.9969, 'share_at_or_above_0_999': 0.0, 'share_at_or_below_0_001': 0.0}

Full detail in the JSON beside this file.
