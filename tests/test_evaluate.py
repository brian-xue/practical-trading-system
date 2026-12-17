import numpy as np
import pandas as pd
import pytest

from pts import evaluate as ev


def _panel(n_dates=60, n_names=80, signal=0.3, seed=1):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2015-01-31", periods=n_dates, freq="ME")
    idx = pd.MultiIndex.from_product([dates, [f"S{i}" for i in range(n_names)]], names=["date", "symbol"])
    s = pd.Series(rng.normal(size=len(idx)), index=idx)
    y = signal * s + pd.Series(rng.normal(size=len(idx)), index=idx)
    return s, y


def test_nw_and_tost():
    rng = np.random.default_rng(0)
    x = rng.normal(0.0, 1.0, 2000)
    s = ev.nw_mean(x)
    assert abs(s["t"]) < 3 and s["lag"] == ev.default_lag(2000)
    assert ev.tost(x, margin=0.2)["equivalent"] is True
    assert ev.tost(x + 0.5, margin=0.2)["equivalent"] is False
    with pytest.raises(ValueError):
        ev.tost(x, 0)


def test_factor_alpha_recovers_alpha_and_beta():
    rng = np.random.default_rng(2)
    f = pd.DataFrame({"mkt": rng.normal(0, 0.01, 3000), "smb": rng.normal(0, 0.005, 3000)})
    r = 0.0004 + 1.2 * f["mkt"] - 0.3 * f["smb"] + rng.normal(0, 0.002, 3000)
    out = ev.factor_alpha(r, f)
    assert out["betas"]["mkt"] == pytest.approx(1.2, abs=0.02)
    assert out["alpha_ann"] == pytest.approx(0.0004 * 252, abs=0.03)
    assert out["alpha_t"] > 5


def test_ic_deciles_permutation():
    s, y = _panel()
    ic = ev.ic_summary(s, y)
    assert ic["mean"] > 0.2 and ic["t"] > 10
    d = ev.decile_table(s, y)
    assert d["monotonicity"] > 0.9 and d["spread"]["t"] > 5
    p = ev.permutation_test(s, y, n=100, seed=1)
    assert p["p"] == pytest.approx(1 / 101)
    s0, y0 = _panel(signal=0.0, seed=4)
    assert ev.permutation_test(s0, y0, n=100, seed=1)["p"] > 0.05
    with pytest.raises(ValueError):
        ev.permutation_test(s, y, n=20)


def test_build_vs_buy():
    rng = np.random.default_rng(3)
    etf = pd.Series(rng.normal(0.0003, 0.01, 2500))
    clone = 0.9 * etf + rng.normal(0, 0.001, 2500)
    out = ev.build_vs_buy(clone, pd.DataFrame({"IWM": etf}))
    assert out["adds_value"] is False and out["alternatives"]["IWM"]["correlation"] > 0.95


def test_benchmarks():
    s, y = _panel(n_dates=40, n_names=60)
    vol = pd.Series(np.abs(s.to_numpy()), index=s.index)
    comp = ev.composite_vol_high(vol, s)
    assert comp.between(-0.5, 0.5).all()
    feats = pd.DataFrame({"a": s, "noise": np.random.default_rng(9).normal(size=len(s))}, index=s.index)
    oos = ev.ridge_walkforward(feats, y, embargo=1, min_train=12)
    first_oos = oos.index.get_level_values(0).min()
    assert first_oos == s.index.get_level_values(0).unique()[13]
    assert ev.rank_ic(oos, y).mean() > 0.2


def test_spread_estimators_on_known_spread():
    rng = np.random.default_rng(5)
    n, spread = 3000, 0.02
    logp = np.cumsum(rng.normal(0, 0.01, n))
    mid = np.exp(logp)
    high = mid * np.exp(np.abs(rng.normal(0, 0.006, n))) * (1 + spread / 2)
    low = mid * np.exp(-np.abs(rng.normal(0, 0.006, n))) * (1 - spread / 2)
    side = rng.choice([-1, 1], n)
    close = mid * (1 + side * spread / 2)
    H, L, C = (pd.DataFrame({"X": v}) for v in (high, low, close))
    cs = ev.corwin_schultz(H, L)["X"].mean()
    ar = ev.abdi_ranaldo(C, H, L)["X"].mean()
    assert 0 < cs < 0.1 and 0.005 < ar < 0.04


def test_complete_months_drops_partial_final_month():
    import pandas as pd

    from pts.evaluate import complete_months

    m = pd.Series([0.01, 0.02, 0.03], index=pd.to_datetime(["2026-10-31", "2026-11-30", "2026-12-31"]))
    out = complete_months(m, "2026-12-11")
    assert list(out["series"].index.strftime("%Y-%m")) == ["2026-10", "2026-11"]
    assert out["dropped"] == ["2026-12-31"]
    # November 2026 ends on Monday 30 Nov; data ending that day keeps November
    assert complete_months(m.iloc[:2], "2026-11-30")["dropped"] == []
