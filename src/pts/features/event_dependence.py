"""Dependence among event observations, measured without reading any return (Track C, C-0).

Event studies over-state their sample when events share dates (one market move hits them all),
when one issuer has many events, and when forward-return windows overlap. These helpers count those
features of an event list and turn them into design effects, effective sample sizes and minimum
detectable effects under stated correlation assumptions. The correlations are assumptions, not
estimates: C-0 reads no prices.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

SIC_DIVISIONS = (  # SEC SIC division by first two digits
    (1, 9, "agriculture"),
    (10, 14, "mining"),
    (15, 17, "construction"),
    (20, 39, "manufacturing"),
    (40, 49, "transport_utilities"),
    (50, 51, "wholesale"),
    (52, 59, "retail"),
    (60, 67, "finance"),
    (70, 89, "services"),
    (91, 99, "public_admin"),
)


def sic_division(sic) -> str:
    try:
        two = int(str(sic)[:2]) if len(str(int(sic))) == 4 else int(sic) // 100
    except (TypeError, ValueError):
        return "unknown"
    for lo, hi, name in SIC_DIVISIONS:
        if lo <= two <= hi:
            return name
    return "unknown"


def weighted_cluster_size(sizes: np.ndarray) -> float:
    """Sum m^2 / sum m: the cluster size an average observation sits in (Kish)."""
    sizes = np.asarray(sizes, dtype=float)
    return float((sizes**2).sum() / sizes.sum()) if sizes.sum() else 0.0


def overlap_pairs(sessions_by_issuer: dict, window: int) -> float:
    """Sum over same-issuer event pairs of the shared fraction of their forward windows.

    Two windows of `window` sessions starting d sessions apart share (1 - d / window) of their
    length; with no other source of correlation, that is the correlation of their returns.
    """
    tot = 0.0
    for s in sessions_by_issuer.values():
        s = np.sort(np.asarray(s))
        for i in range(len(s)):
            j = i + 1
            while j < len(s) and s[j] - s[i] < window:
                tot += 1 - (s[j] - s[i]) / window
                j += 1
    return tot


def dependence_profile(
    df: pd.DataFrame,
    *,
    window: int = 21,
    date_rhos: tuple[float, ...] = (0.02, 0.05, 0.10),
    sigma: float = 0.08,
    z: float = 2.8,
) -> dict:
    """`df` has one row per event: cik, session (integer index of the first tradable session) and
    month (period). Returns counts, cluster sizes, design effects and minimum detectable mean
    abnormal returns over `window` sessions.

    Date clustering: deff = 1 + (m_w - 1) rho, m_w the weighted number of events per session and
    rho an assumed correlation of same-day abnormal returns. Issuer overlap: deff = 1 + 2 P / n, P
    the summed window overlap of same-issuer pairs. The two are combined additively
    (deff_date + deff_issuer - 1), the usual approximation for two-way clustering.
    """
    n = len(df)
    if n == 0:
        return {"events": 0}
    per_issuer = df.groupby("cik").size()
    per_date = df.groupby("session").size()
    per_month = df.groupby("month").size()
    by_issuer = {k: g["session"].to_numpy() for k, g in df.groupby("cik")}
    pairs = overlap_pairs(by_issuer, window)
    same_issuer_overlap = 0
    for s in by_issuer.values():
        s = np.sort(s)
        if len(s) > 1:
            gap_prev = np.r_[np.inf, np.diff(s)]
            gap_next = np.r_[np.diff(s), np.inf]
            same_issuer_overlap += int(((gap_prev < window) | (gap_next < window)).sum())
    m_date = weighted_cluster_size(per_date.to_numpy())
    deff_issuer = 1 + 2 * pairs / n
    rows = {}
    for rho in date_rhos:
        deff_date = 1 + (m_date - 1) * rho
        deff = deff_date + deff_issuer - 1
        n_eff = n / deff
        rows[f"rho_{rho:g}"] = {
            "deff_date": round(deff_date, 2),
            "deff_two_way": round(deff, 2),
            "effective_n": round(n_eff, 1),
            "min_detectable_mean_car": round(z * sigma / math.sqrt(n_eff), 4),
        }
    top10 = per_date.sort_values(ascending=False).head(10).sum() / n
    return {
        "events": n,
        "issuers": int(per_issuer.size),
        "events_per_issuer": {
            "median": float(per_issuer.median()),
            "p90": float(per_issuer.quantile(0.9)),
            "max": int(per_issuer.max()),
        },
        "same_issuer_window_overlap_share": round(same_issuer_overlap / n, 4),
        "sessions_with_events": int(per_date.size),
        "events_per_session": {
            "mean": round(float(per_date.mean()), 2),
            "p90": float(per_date.quantile(0.9)),
            "max": int(per_date.max()),
            "weighted": round(m_date, 2),
        },
        "share_on_sessions_with_5plus": round(float(per_date[per_date >= 5].sum() / n), 4),
        "top10_sessions_share": round(float(top10), 4),
        "calendar_months": {
            "with_events": int(per_month.size),
            "median_events": float(per_month.median()),
            "share_months_under_10": round(float((per_month < 10).mean()), 4),
        },
        "deff_issuer_overlap": round(deff_issuer, 3),
        "by_assumed_same_day_correlation": rows,
        "naive_min_detectable_mean_car": round(z * sigma / math.sqrt(n), 4),
    }


def concentration(values: pd.Series) -> dict:
    """Shares, largest share and Herfindahl index of a categorical column."""
    s = values.fillna("unknown").value_counts(normalize=True)
    return {
        "groups": int(s.size),
        "largest": str(s.index[0]) if s.size else None,
        "largest_share": round(float(s.iloc[0]), 4) if s.size else None,
        "hhi": round(float((s**2).sum()), 4),
        "shares": {str(k): round(float(v), 4) for k, v in s.head(12).items()},
    }


def simultaneity(ev: pd.DataFrame, families: list[str], flag: str = "earnings", days: int = 1) -> dict:
    """For each family, the share of its 8-Ks that carry the flag item or fall within `days`
    calendar days of another 8-K from the same issuer that does."""
    out = {}
    flagged = ev[ev[flag]].groupby("cik")["filing_date"].apply(lambda s: np.sort(s.to_numpy()))
    tol = np.timedelta64(days, "D")
    for fam in families:
        g = ev[ev[fam]]
        if g.empty:
            out[fam] = None
            continue
        same = g[flag].to_numpy().copy()
        for i, (cik, d) in enumerate(zip(g["cik"], g["filing_date"], strict=False)):
            if same[i] or cik not in flagged.index:
                continue
            e = flagged[cik]
            j = np.searchsorted(e, d - tol)
            same[i] = j < len(e) and e[j] <= d + tol
        out[fam] = {"events": len(g), "with_earnings_share": round(float(same.mean()), 4)}
    return out


def timestamp_quality(ev: pd.DataFrame, session_days: pd.DatetimeIndex) -> dict:
    acc = ev["acceptance_local"]
    known = acc.dropna()
    midnight = (known.dt.hour == 0) & (known.dt.minute == 0) & (known.dt.second == 0)
    late = known[known.dt.hour >= 16]
    on_session = ev["filing_date"].dt.normalize().isin(session_days)
    return {
        "events": len(ev),
        "acceptance_missing_share": round(float(acc.isna().mean()), 4),
        "date_only_share": round(float(midnight.mean()), 4) if len(known) else None,
        "after_16_share": round(float(len(late) / len(known)), 4) if len(known) else None,
        "after_1730_share": round(float((known.dt.hour * 60 + known.dt.minute >= 1050).mean()), 4)
        if len(known)
        else None,
        "filed_on_non_session_day_share": round(float((~on_session).mean()), 4),
        "rule": "usable from the open of the first session after acceptance (after 16:00 -> next day)",
    }


def missing_events(ev: pd.DataFrame, member_years: pd.DataFrame, flag: str = "earnings") -> dict:
    """member_years: cik, year for each full year a company was a member. Counts member-years
    with no 8-K at all and with fewer than three earnings 8-Ks (four are expected)."""
    any8k = ev.groupby(["cik", "year"]).size().rename("n8k")
    earn = ev[ev[flag]].groupby(["cik", "year"]).size().rename("nearn")
    m = member_years.join(any8k, on=["cik", "year"]).join(earn, on=["cik", "year"]).fillna(0)
    return {
        "member_years": len(m),
        "no_8k_share": round(float((m["n8k"] == 0).mean()), 4) if len(m) else None,
        "under_3_earnings_8k_share": round(float((m["nearn"] < 3).mean()), 4) if len(m) else None,
        "by_year_under_3": m.groupby("year")
        .apply(lambda g: round(float((g["nearn"] < 3).mean()), 3))
        .to_dict()
        if len(m)
        else {},
    }
