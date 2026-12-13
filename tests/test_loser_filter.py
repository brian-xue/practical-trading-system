"""H-8: equal weight minus the lowest-ranked names."""

import numpy as np
import pandas as pd

from pts.strategies.cross_section import equal_weight_eligible, exclude_with_buffer


def _frame(n_dates=4, n=10, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2020-01-31", periods=n_dates, freq="ME")
    cols = [f"S{i}" for i in range(n)]
    scores = pd.DataFrame(rng.normal(size=(n_dates, n)), index=dates, columns=cols)
    eligible = pd.DataFrame(True, index=dates, columns=cols)
    return scores, eligible, dates


def test_drop_zero_is_the_equal_weight_benchmark():
    scores, eligible, dates = _frame()
    w = exclude_with_buffer(scores, eligible, dates, drop=0.0)
    ew = equal_weight_eligible(eligible.set_axis(dates))
    pd.testing.assert_frame_equal(w, ew.reindex(columns=w.columns), check_freq=False)


def test_lowest_scores_are_dropped_and_rest_equal_weight():
    scores, eligible, dates = _frame(n_dates=1)
    w = exclude_with_buffer(scores, eligible, dates, drop=0.2, keep_out=0.2)
    t = dates[0]
    lowest = scores.loc[t].nsmallest(2).index
    assert (w.loc[t, lowest] == 0).all()
    held = w.loc[t][w.loc[t] > 0]
    assert len(held) == 8 and np.allclose(held, 1 / 8)


def test_unscored_eligible_names_are_held_and_ineligible_are_not():
    scores, eligible, dates = _frame(n_dates=1)
    t = dates[0]
    scores.loc[t, "S0"] = np.nan
    eligible.loc[t, "S1"] = False
    w = exclude_with_buffer(scores, eligible, dates, drop=0.2, keep_out=0.2)
    assert w.loc[t, "S0"] > 0
    assert w.loc[t, "S1"] == 0
    assert np.isclose(w.loc[t].sum(), 1.0)


def test_excluded_name_stays_out_inside_the_buffer():
    dates = pd.date_range("2020-01-31", periods=2, freq="ME")
    cols = [f"S{i}" for i in range(10)]
    s0 = np.arange(10.0)  # S0 lowest
    s1 = np.arange(10.0)
    s1[0], s1[2] = 2.5, 0.0  # S0 moves to 4th lowest (inside bottom 30%), S2 now lowest
    scores = pd.DataFrame([s0, s1], index=dates, columns=cols)
    eligible = pd.DataFrame(True, index=dates, columns=cols)
    w = exclude_with_buffer(scores, eligible, dates, drop=0.1, keep_out=0.3)
    assert w.loc[dates[0], "S0"] == 0
    assert w.loc[dates[1], "S0"] == 0 and w.loc[dates[1], "S2"] > 0
