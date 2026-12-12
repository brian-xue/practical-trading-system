import numpy as np
import pandas as pd

from pts.analysis import calendar_year_returns, sharpe_difference


def _series(seed, mean, n=2520):
    idx = pd.bdate_range("2010-01-01", periods=n)
    return pd.Series(np.random.default_rng(seed).normal(mean, 0.01, n), index=idx)


def test_identical_series_have_zero_difference():
    a = _series(1, 0.0004)
    t = sharpe_difference(a, a, n_boot=200)
    assert abs(t["difference"]) < 1e-12 and t["bootstrap_p"] == 1.0


def test_clear_difference_is_detected_and_noise_is_not():
    noise = _series(2, 0.0)
    a = noise + 0.001  # same shocks, much higher mean: strongly correlated, clearly better
    t = sharpe_difference(a, noise, n_boot=500)
    assert t["difference"] > 0 and t["bootstrap_p"] < 0.01 and t["jkm_p"] < 0.01
    t2 = sharpe_difference(_series(3, 0.0003), _series(4, 0.0003), n_boot=500)
    assert t2["bootstrap_p"] > 0.05


def test_calendar_years():
    idx = pd.bdate_range("2019-12-31", "2021-12-31")
    eq = pd.DataFrame({"x": np.linspace(100, 121, len(idx))}, index=idx)
    yrs = calendar_year_returns(eq)
    assert set(yrs) == {"2019", "2020", "2021"}
