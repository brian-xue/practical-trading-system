"""Helpers of scripts/stage1_audit.py (the real-data run needs the small-cap snapshot)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from stage1_audit import assign_bins, decile_table, dist_stats, nw_t, shuffle_within_date


def _panel(n_dates=24, n_names=60, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2020-01-31", periods=n_dates, freq="ME")
    idx = pd.MultiIndex.from_product([dates, [f"S{i:02d}" for i in range(n_names)]], names=["date", "symbol"])
    x = rng.normal(size=len(idx))
    fwd = 0.01 * x + rng.normal(0, 0.05, len(idx))
    df = pd.DataFrame({"x": x, "fwd": fwd, "dollar_vol_63": rng.uniform(-0.5, 0.5, len(idx))}, index=idx)
    df["fwd_excess"] = df["fwd"] - df.groupby(level="date")["fwd"].transform("mean")
    df["label"] = df.groupby(level="date")["fwd"].rank(pct=True)
    return df


def test_nw_t_matches_plain_t_without_lags_and_shrinks_with_autocorrelation():
    rng = np.random.default_rng(1)
    x = pd.Series(0.1 + rng.normal(size=200))
    plain = x.mean() / (x.std(ddof=0) / np.sqrt(len(x)))
    assert abs(nw_t(x, lags=0) - plain) < 1e-9
    ar = np.zeros(400)
    for i in range(1, 400):
        ar[i] = 0.8 * ar[i - 1] + rng.normal()
    y = pd.Series(0.3 + ar)
    assert abs(nw_t(y, lags=6)) < abs(nw_t(y, lags=0))


def test_shuffle_within_date_keeps_dates_and_pairs():
    df = _panel()
    sh = shuffle_within_date(df, ["label", "fwd_excess"], seed=3)
    for d in df.index.get_level_values("date").unique()[:3]:
        a, b = df.loc[d], sh.loc[d]
        assert sorted(a["label"]) == sorted(b["label"])  # same values within the month
        # label and fwd_excess move together: the pair (label, fwd_excess) set is unchanged
        assert set(zip(a["label"], a["fwd_excess"], strict=True)) == set(
            zip(b["label"], b["fwd_excess"], strict=True)
        )
    assert not np.allclose(df["label"], sh["label"])
    assert np.allclose(df["x"], sh["x"])  # features untouched


def test_assign_bins_and_deciles():
    df = _panel()
    b = assign_bins(df["x"], 10)
    counts = b.groupby(level="date").value_counts()
    assert counts.min() == 6 and counts.max() == 6
    t = decile_table(df, df["x"])
    assert set(t["deciles"]) == {str(k) for k in range(1, 11)}
    assert t["summary"]["top_minus_bottom_mean_excess"]["mean"] > 0


def test_dist_stats_trims_largest_returns():
    y = pd.Series([0.0] * 99 + [10.0])
    s = dist_stats(y)
    assert s["mean"] > 0.09 and s["mean_without_top_1pct"] == 0.0 and s["p_gain_100"] == 0.01
