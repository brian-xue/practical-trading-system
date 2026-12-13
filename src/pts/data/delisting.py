"""Stocks whose price series ends: what likely happened, and assumed delisting returns
(Stage 1 audit, issue P0-2).

The member panel forward-fills a stock's last close after its series ends, so a holding
that was acquired or went bankrupt earns 0% until the next rebalance sells it at that price.
CRSP-style data would add a delisting return. We have no free delisting-return source, so
this module (1) sorts each ending into a likely cause from data the snapshot already holds,
and (2) applies pre-set delisting returns per cause, for sensitivity runs.

Classes, checked in this order (the rules were fixed before any audit result was seen):

    still_trading      the series ends within ``tail_sessions`` of the data's last session
    provider_gap       the fund still reported holding the stock more than ``gap_days``
                       after its last bar: a missing-price problem, not a delisting
    ticker_change      the stock's CUSIP (or one it shared a key with) feeds another key
                       whose bars start within ``successor_days`` after this one ends
    distress_like      last close < $1, or >= 80% below its 252-session high close, or
                       a final 21-session return of -30% or worse
    acquisition_like   final 21-session daily return volatility below 1.5% (prices pinned
                       to a deal price) and none of the distress signs
    unclassified       none of the above

The rules use only the price path up to the last bar and the fund holdings; nothing about
any strategy's holdings or returns. They are heuristics: the audit report lists examples
of each class so they can be checked by hand against SEC filings.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

CLASSES = (
    "still_trading",
    "provider_gap",
    "ticker_change",
    "distress_like",
    "acquisition_like",
    "unclassified",
)

# Assumed return from the last close to the delisting value, by class. "primary" follows
# Shumway (1997) and Shumway-Warther (1999): about -30% for NYSE/AMEX and -55% for Nasdaq
# performance delistings; most small caps here trade on Nasdaq, so distress gets -55% and
# endings we cannot classify get -30%. "none" is the Stage 1 behaviour.
SCENARIOS: dict[str, dict[str, float]] = {
    "none": {},
    "primary": {"distress_like": -0.55, "unclassified": -0.30},
    "severe": {"distress_like": -1.0, "unclassified": -0.55},
    "uniform_minus30": {"distress_like": -0.30, "unclassified": -0.30, "acquisition_like": -0.30},
}


def classify_endings(
    close_raw: pd.DataFrame,
    spells: pd.DataFrame,
    holdings: pd.DataFrame | None = None,
    *,
    tail_sessions: int = 5,
    gap_days: int = 45,
    successor_days: int = 30,
) -> pd.DataFrame:
    """One row per member symbol whose real bars end: symbol, last_session, last_close,
    ret_21, vol_21, drawdown_252, held_after_days, successor, cls."""
    sessions = close_raw.index
    members = [s for s in close_raw.columns if s in set(spells["symbol"])]
    cr = close_raw[members]
    last_pos = cr.notna().to_numpy()[::-1].argmax(axis=0)
    has_any = cr.notna().any().to_numpy()
    last_idx = len(sessions) - 1 - last_pos

    first_bar = cr.apply(lambda c: c.first_valid_index())
    key_cusips: dict[str, set] = {}
    last_held: dict[str, pd.Timestamp] = {}
    if holdings is not None and len(holdings):
        h = holdings.dropna(subset=["key"])
        key_cusips = {k: set(g["cusip"]) for k, g in h.groupby("key")}
        last_held = h.groupby("key")["report_date"].max().to_dict()
        cusip_keys: dict[str, set] = {}
        for k, cs in key_cusips.items():
            for c in cs:
                cusip_keys.setdefault(c, set()).add(k)
    rows = []
    for j, sym in enumerate(members):
        if not has_any[j]:
            continue
        li = int(last_idx[j])
        last = sessions[li]
        series = cr[sym].iloc[: li + 1].dropna()
        lc = float(series.iloc[-1])
        r = series.pct_change()
        ret_21 = float(series.iloc[-1] / series.iloc[-22] - 1) if len(series) > 21 else np.nan
        vol_21 = float(r.iloc[-21:].std()) if len(series) > 21 else np.nan
        hi = float(series.iloc[-252:].max())
        dd = float(lc / hi - 1) if hi > 0 else np.nan
        held_after = (last_held[sym] - last).days if sym in last_held else None
        successor = None
        for c in key_cusips.get(sym, ()):
            for k in cusip_keys.get(c, ()):
                if k == sym or k not in first_bar.index or pd.isna(first_bar[k]):
                    continue
                if 0 < (first_bar[k] - last).days <= successor_days:
                    successor = k
        if li >= len(sessions) - tail_sessions:
            cls = "still_trading"
        elif held_after is not None and held_after > gap_days:
            cls = "provider_gap"
        elif successor is not None:
            cls = "ticker_change"
        elif lc < 1.0 or (np.isfinite(dd) and dd <= -0.8) or (np.isfinite(ret_21) and ret_21 <= -0.3):
            cls = "distress_like"
        elif np.isfinite(vol_21) and vol_21 < 0.015:
            cls = "acquisition_like"
        else:
            cls = "unclassified"
        rows.append(
            {
                "symbol": sym,
                "last_session": last,
                "last_close": lc,
                "ret_21": ret_21,
                "vol_21": vol_21,
                "drawdown_252": dd,
                "held_after_days": held_after,
                "successor": successor,
                "cls": cls,
            }
        )
    cols = [
        "symbol",
        "last_session",
        "last_close",
        "ret_21",
        "vol_21",
        "drawdown_252",
        "held_after_days",
        "successor",
        "cls",
    ]
    return pd.DataFrame(rows, columns=cols)


def scenario_returns(endings: pd.DataFrame, scenario: str | dict) -> dict[str, float]:
    """symbol -> assumed delisting return under a named or given scenario."""
    table = SCENARIOS[scenario] if isinstance(scenario, str) else dict(scenario)
    bad = set(table) - set(CLASSES)
    if bad:
        raise ValueError(f"unknown ending classes {sorted(bad)}")
    e = endings[endings["cls"].isin(list(table))]
    return {r.symbol: float(table[r.cls]) for r in e.itertuples(index=False) if table[r.cls] != 0.0}


def apply_delisting_returns(
    close: pd.DataFrame, close_raw: pd.DataFrame, returns: dict[str, float]
) -> pd.DataFrame:
    """Forward-filled closes with each listed stock's value after its last bar set to
    last close x (1 + return). A return of -100% values the holding at zero."""
    out = close.copy()
    for sym, ret in returns.items():
        if sym not in out.columns:
            continue
        last = close_raw[sym].last_valid_index()
        if last is None:
            continue
        after = out.index > last
        if after.any():
            out.loc[after, sym] = float(close_raw.at[last, sym]) * (1.0 + float(ret))
    return out
