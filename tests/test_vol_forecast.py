import numpy as np
import pandas as pd
import pytest

from pts.forecast.evaluate import diebold_mariano, qlike
from pts.forecast.vol import daily_variance, forecast_vol, har_vol, realized_vol_forward
from pts.strategies.trend import rebalance_dates, trend_vol_target_weights


def garch_bars(n=2500, seed=3, steps=390, assets=("A", "B")):
    """Daily OHLC from GARCH(1,1) variance with a Brownian path inside each day, so the
    range proxy has a known truth and vol clusters the way real markets do."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-01", periods=n)
    out = {f: {} for f in ("open", "high", "low", "close")}
    true_var = {}
    for a in assets:
        omega, alpha, beta = 2e-6, 0.08, 0.90
        var = np.empty(n)
        var[0] = omega / (1 - alpha - beta)
        c_prev, o, h, lo, c = 100.0, [], [], [], []
        r_prev = 0.0
        for t in range(n):
            if t:
                var[t] = omega + alpha * r_prev**2 + beta * var[t - 1]
            gap = rng.normal(0, np.sqrt(0.2 * var[t]))
            path = np.log(c_prev) + gap + np.cumsum(rng.normal(0, np.sqrt(0.8 * var[t] / steps), steps))
            op = np.log(c_prev) + gap
            o.append(np.exp(op))
            h.append(np.exp(max(op, path.max())))
            lo.append(np.exp(min(op, path.min())))
            c.append(np.exp(path[-1]))
            r_prev = path[-1] - np.log(c_prev)
            c_prev = c[-1]
        for f, v in zip(("open", "high", "low", "close"), (o, h, lo, c), strict=True):
            out[f][a] = v
        true_var[a] = var
    frames = {f: pd.DataFrame(v, index=idx) for f, v in out.items()}
    return frames, pd.DataFrame(true_var, index=idx)


@pytest.fixture(scope="module")
def garch():
    return garch_bars()


def test_range_proxy_is_close_to_unbiased(garch):
    f, true_var = garch
    v = daily_variance(f["close"], "range", open_=f["open"], high=f["high"], low=f["low"])
    ratio = (v.iloc[1:].mean() / true_var.iloc[1:].mean()).to_numpy()
    # a discretely sampled path understates the true range (about -20% at 39 steps, -8% at 390)
    assert np.all((ratio > 0.85) & (ratio < 1.1)), ratio
    sq = daily_variance(f["close"])
    # and it is far less noisy than squared returns
    assert ((v - true_var).iloc[1:].abs().mean() < (sq - true_var).iloc[1:].abs().mean()).all()


def test_har_forecast_is_causal(garch):
    f, _ = garch
    v = daily_variance(f["close"])
    dates = rebalance_dates(f["close"].index)[-8:-1]
    full = har_vol(v, dates, min_obs=252)
    for t in dates:
        truncated = har_vol(v.loc[:t], pd.DatetimeIndex([t]), min_obs=252)
        assert np.allclose(full.loc[t], truncated.loc[t]), t


def test_har_beats_sample_vol_when_vol_clusters(garch):
    f, _ = garch
    c = f["close"]
    dates = rebalance_dates(c.index)
    realized = realized_vol_forward(c, dates) ** 2
    losses = {}
    for name, kw in {"sample": {}, "har": {"estimator": "har"}}.items():
        fc = forecast_vol(c, dates, kw.get("estimator", "sample"), min_obs=252) ** 2
        ok = fc.notna().all(axis=1) & realized.notna().all(axis=1)
        losses[name] = qlike(realized[ok], fc[ok]).mean(axis=1)
    both = pd.concat(losses, axis=1).dropna()
    assert both["har"].mean() < both["sample"].mean()


def test_diebold_mariano_sign_and_power():
    rng = np.random.default_rng(0)
    idx = pd.RangeIndex(300)
    base = pd.Series(rng.gamma(2, 1, 300), index=idx)
    better = base * 0.7
    res = diebold_mariano(better, base)
    assert res["mean_diff"] < 0 and res["p_value"] < 0.01
    same = diebold_mariano(base + rng.normal(0, 1e-3, 300), base)
    assert same["p_value"] > 0.01


def test_strategy_with_har_sizing_is_causal_and_bounded(garch):
    f, _ = garch
    c = f["close"]
    ohlc = {k: f[k] for k in ("open", "high", "low")}
    kw = dict(vol_estimator="har", vol_proxy="range", sizing="portfolio", target_vol=0.10)
    w = trend_vol_target_weights(c, ohlc=ohlc, **kw)
    assert (w >= 0).all().all() and (w.sum(axis=1) <= 1 + 1e-12).all()
    for t in rebalance_dates(c.index)[-5:-1]:
        trunc = trend_vol_target_weights(c.loc[:t], ohlc={k: v.loc[:t] for k, v in ohlc.items()}, **kw)
        assert np.allclose(w.loc[t], trunc.loc[t]), t


def test_sample_estimator_unchanged_by_new_options(garch):
    f, _ = garch
    c = f["close"]
    a = trend_vol_target_weights(c, sizing="portfolio")
    b = trend_vol_target_weights(c, sizing="portfolio", vol_estimator="sample", ohlc=None)
    pd.testing.assert_frame_equal(a, b)


def test_vol_tracking_scores_uncapped_decisions_only():
    from pts.analysis import vol_tracking

    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2020-01-01", periods=400)
    r = pd.Series(rng.normal(0, 0.10 / np.sqrt(252), 400), index=idx)
    dates = idx[[50, 100, 150, 200, 250]]
    dec = pd.DataFrame({"A": [0.5, 1.0, 0.5, 0.5, 0.5]}, index=dates)
    res = vol_tracking(r, dec, 0.10)
    assert res["decisions_scored"] == 4  # the capped one (gross 1.0) is left out
    assert abs(res["mean_log_ratio"]) < 0.3 and res["rms_log_ratio"] < 0.35
    loud = vol_tracking(r * 2, dec, 0.10)
    assert abs(loud["mean_log_ratio"] - res["mean_log_ratio"] - np.log(2)) < 1e-9
