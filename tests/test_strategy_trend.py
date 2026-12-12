import numpy as np
import pandas as pd

from pts.causality import check_causal
from pts.strategies.trend import fixed_weights, rebalance_dates, trend_vol_target_weights


def closes(synthetic):
    bars, _ = synthetic
    return bars.pivot(index="session", columns="symbol", values="close")


def test_weights_bounded_and_on_month_ends(synthetic):
    c = closes(synthetic)
    w = trend_vol_target_weights(c, target_vol=0.5)
    assert (w >= 0).all().all()
    assert (w.sum(axis=1) <= 1 + 1e-12).all()
    assert set(w.index) <= set(rebalance_dates(c.index))


def test_uptrend_held_downtrend_flat():
    idx = pd.bdate_range("2020-01-01", periods=400)
    rng = np.random.default_rng(1)
    up = 100 * np.exp(np.cumsum(0.002 + rng.normal(0, 0.005, 400)))
    down = 100 * np.exp(np.cumsum(-0.002 + rng.normal(0, 0.005, 400)))
    c = pd.DataFrame({"UP": up, "DOWN": down}, index=idx)
    w = trend_vol_target_weights(c)
    assert (w["UP"] > 0).all() and (w["DOWN"] == 0).all()


def test_trend_rule_is_causal(synthetic):
    c = closes(synthetic)
    probes = list(rebalance_dates(c.index)[-12:-1])
    assert check_causal(trend_vol_target_weights, c, probes) == []


def test_canary_detects_lookahead(synthetic):
    c = closes(synthetic)

    def leaky(close):
        nxt = close.shift(-1) / close - 1  # peeks at tomorrow
        w = (nxt > 0).astype(float) / close.shape[1]
        return w.loc[rebalance_dates(close.index)]

    probes = list(rebalance_dates(c.index)[-6:-1])
    assert check_causal(leaky, c, probes) != []


def test_fixed_weights_starts_on_first_session(synthetic):
    c = closes(synthetic)
    w = fixed_weights(c, {"SPY": 1.0})
    assert w.index[0] == c.index[0] and (w["SPY"] == 1.0).all()


def test_portfolio_sizing_hits_target_ex_ante_when_uncapped(synthetic):
    c = closes(synthetic)
    w = trend_vol_target_weights(c, sizing="portfolio", target_vol=0.05, max_gross=10.0)
    r = c.pct_change()
    hit = 0
    for t, row in w.iterrows():
        if row.sum() == 0:
            continue
        cov = r.loc[:t].tail(63).dropna().cov().to_numpy()
        vol = float(np.sqrt(row.to_numpy() @ cov @ row.to_numpy() * 252))
        assert abs(vol - 0.05) < 1e-9
        hit += 1
    assert hit > 0


def test_portfolio_sizing_respects_cap_and_is_causal(synthetic):
    c = closes(synthetic)
    w = trend_vol_target_weights(c, sizing="portfolio", target_vol=0.5)
    assert (w >= 0).all().all() and (w.sum(axis=1) <= 1 + 1e-12).all()
    probes = list(rebalance_dates(c.index)[-12:-1])

    def fn(close):
        return trend_vol_target_weights(close, sizing="portfolio")

    assert check_causal(fn, c, probes) == []
