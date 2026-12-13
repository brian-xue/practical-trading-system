"""H-7 price-identity audit: is a big one-day move in a stock's price series real, or two
companies' prices joined under one ticker (a "splice")?

Small caps move 50%+ in a day often (trial results, bankruptcies, buyouts), so size alone
says little. SEC fails-to-deliver rows give, for a CUSIP (the security's own ID) on a
settlement date, the previous day's closing price, unadjusted. Comparing the move across a
jump in that independent, CUSIP-keyed price with the move in our ticker-keyed series tells
the two apart:

    confirmed   both show the same move (within ``tol`` in log terms)
    split       they differ by a common split ratio: a real move plus a split inside the
                window (our bars are split-adjusted, fails prices are not); reverse splits
                are frequent in falling small caps, so this counts as real
    suspect     they disagree: the ticker's series likely joins another company's prices
    unverified  no fails price for this security on both sides of the jump
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# common forward and reverse split factors (a dense list would call any big gap a split)
_COMMON = (1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 35, 40, 50, 60, 75, 80, 100)
SPLIT_RATIOS = sorted({k for n in _COMMON for k in (n, 1 / n)})


def split_like(ratio: float, rel_tol: float = 0.03) -> bool:
    """True when ``ratio`` is within ``rel_tol`` of a split factor other than 1."""
    if not np.isfinite(ratio) or ratio <= 0:
        return False
    return any(abs(ratio / k - 1) <= rel_tol for k in SPLIT_RATIOS)


def find_jumps(close: pd.DataFrame, threshold: float = 0.5) -> pd.DataFrame:
    """Sessions where |log daily return| > threshold: key, session, prev_session, logret."""
    lc = np.log(close.where(close > 0))
    prev = lc.ffill().shift(1)
    r = lc - prev
    s = r.stack()
    s = s[s.abs() > threshold]
    out = s.rename("logret").reset_index()
    out.columns = ["session", "key", "logret"]
    return out[["key", "session", "logret"]]


def classify_jumps(
    jumps: pd.DataFrame,
    close: pd.DataFrame,
    ftd: pd.DataFrame,
    cusip_key: pd.DataFrame,
    window_days: int = 20,
    tol: float = 0.2,
) -> pd.DataFrame:
    """Add ``status`` (confirmed / split / suspect / unverified) and the evidence to jumps.

    ftd: settlement_date, cusip, price (unadjusted close of the previous trading day).
    cusip_key: cusip, key (several CUSIPs may feed one key)."""
    f = ftd.dropna(subset=["price"]).merge(cusip_key.drop_duplicates(), on="cusip")
    f = f[f["price"] > 0].copy()
    # the fails price is the close of the trading day before settlement
    sessions = close.index
    pos = sessions.searchsorted(f["settlement_date"].to_numpy(), side="left") - 1
    f = f[pos >= 0]
    f["price_session"] = sessions[pos[pos >= 0]]
    f = f.drop_duplicates(["key", "price_session"]).sort_values("price_session")
    by_key = {k: g for k, g in f.groupby("key")}
    rows = []
    for j in jumps.itertuples(index=False):
        g = by_key.get(j.key)
        rec = {"ftd_logret": np.nan, "bars_logret": np.nan, "diff": np.nan, "status": "unverified"}
        if g is not None:
            lo, hi = j.session - pd.Timedelta(days=window_days), j.session + pd.Timedelta(days=window_days)
            before = g[(g["price_session"] < j.session) & (g["price_session"] >= lo)]
            after = g[(g["price_session"] >= j.session) & (g["price_session"] <= hi)]
            if len(before) and len(after):
                b, a = before.iloc[-1], after.iloc[0]
                cb, ca = close.at[b["price_session"], j.key], close.at[a["price_session"], j.key]
                if np.isfinite(cb) and np.isfinite(ca) and cb > 0 and ca > 0:
                    fr, br = np.log(a["price"] / b["price"]), np.log(ca / cb)
                    d = fr - br
                    status = (
                        "confirmed" if abs(d) <= tol else ("split" if split_like(np.exp(d)) else "suspect")
                    )
                    rec = {"ftd_logret": fr, "bars_logret": br, "diff": d, "status": status}
        rows.append(rec)
    return pd.concat([jumps.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
