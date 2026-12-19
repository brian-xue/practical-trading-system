"""Synthetic data for the B-1 pipelines (tests and ``scripts/b1_run.py synthetic``).

Every generator plants a known effect, so the pipeline can be checked for false positives
(zero effect), power (positive), sign (negative), and for telling apart a feature that only
looks associated with the outcome from one that adds information beyond the baseline.
No real filing, price or return is read.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SESSIONS = pd.bdate_range("2016-01-04", "2021-12-31")


def _filings(rng, n_firms: int, years=range(2015, 2022), season_share: float = 0.8) -> pd.DataFrame:
    """One 10-K a year per firm (fiscal year ends mostly December, some September and June) and
    three 10-Qs; usable sessions 30-80 days after the period end, some filings amended."""
    rows = []
    fye = rng.choice([12, 9, 6], size=n_firms, p=[season_share, 0.12, 1 - season_share - 0.12])
    for i in range(n_firms):
        cik = 1000 + i
        for y in years:
            for q in range(4):
                month = (fye[i] - 3 * q - 1) % 12 + 1
                yr = y if month <= fye[i] else y - 1
                pe = pd.Timestamp(yr, month, 1) + pd.offsets.MonthEnd(0)
                form = "10-K" if q == 0 else "10-Q"
                lag = int(rng.integers(55, 80)) if form == "10-K" else int(rng.integers(30, 45))
                usable = SESSIONS[min(SESSIONS.searchsorted(pe + pd.Timedelta(days=lag)), len(SESSIONS) - 1)]
                rows.append(
                    {
                        "cik": cik,
                        "accession": f"{cik}-{y}-{q}",
                        "base_form": form,
                        "report_date": pe,
                        "usable_session": usable,
                        "is_amendment": False,
                    }
                )
    f = pd.DataFrame(rows).sort_values(["cik", "usable_session"]).reset_index(drop=True)
    amend = f.sample(frac=0.03, random_state=int(rng.integers(1 << 30))).copy()
    amend["accession"] = amend["accession"] + "-A"
    amend["is_amendment"] = True
    amend["usable_session"] = amend["usable_session"] + pd.Timedelta(days=20)
    return pd.concat([f, amend], ignore_index=True)


N_INDUSTRIES = 11


def industry_of(cik) -> np.ndarray:
    return np.asarray(cik) % N_INDUSTRIES


def b1a_filings(
    seed: int, n_firms: int = 300, issuer_signal_sd: float = 0.0, industry_signal_sd: float = 0.0
) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """Filings with a B-1a similarity value (some missing, amendments without one) and the
    month-end formation sessions 2017-2021. ``issuer_signal_sd`` / ``industry_signal_sd`` add a
    persistent firm or industry offset to the similarity (validation scenarios; drawn from a
    separate stream, so the defaults reproduce the original worlds exactly)."""
    rng = np.random.default_rng(seed)
    f = _filings(rng, n_firms)
    f["cosine_nostop"] = np.where(f["is_amendment"], np.nan, rng.beta(8, 2, len(f)))
    f.loc[rng.random(len(f)) < 0.08, "cosine_nostop"] = np.nan  # missing sections
    if issuer_signal_sd or industry_signal_sd:
        extra = np.random.default_rng([seed, 11])
        firm = pd.Series(extra.normal(0, issuer_signal_sd or 0.0, n_firms), index=1000 + np.arange(n_firms))
        ind = extra.normal(0, industry_signal_sd or 0.0, N_INDUSTRIES)
        off = f["cik"].map(firm).to_numpy() + ind[industry_of(f["cik"].to_numpy())]
        f["cosine_nostop"] = np.clip(f["cosine_nostop"] + off, 0.01, 0.999)
    dates = pd.DatetimeIndex(
        [SESSIONS[SESSIONS <= d][-1] for d in pd.date_range("2017-01-31", "2021-12-31", freq="ME")]
    )
    return f, dates


def b1a_returns(
    seed: int,
    sig: pd.DataFrame,
    gamma: float,
    n_firms: int = 300,
    issuer_sd: float = 0.004,
    market_sd: float = 0.04,
    noise_sd: float = 0.08,
    industry_sd: float = 0.0,
    vol_regime: bool = False,
) -> pd.DataFrame:
    """Monthly panel: label (next-month return), eight price controls, four fundamental controls
    (some missing, as for financials), and returns that load ``gamma`` on the signal.
    ``industry_sd``: a common monthly shock per industry; ``vol_regime``: the idiosyncratic and
    market volatility move together through a persistent regime (log AR(1)) with a 2020 spike.
    Both are drawn from a separate stream, so the defaults reproduce the original worlds."""
    rng = np.random.default_rng(seed + 1)
    ciks = 1000 + np.arange(n_firms)
    issuer = pd.Series(rng.normal(0, issuer_sd, n_firms), index=ciks)
    dates = sorted(sig["date"].unique())
    mkt = pd.Series(rng.normal(0.008, market_sd, len(dates)), index=dates)
    extra = np.random.default_rng([seed, 12])
    ind_shock = extra.normal(0, industry_sd, (len(dates), N_INDUSTRIES)) if industry_sd else None
    scale = np.ones(len(dates))
    if vol_regime:
        lv = np.zeros(len(dates))
        for t in range(1, len(dates)):
            lv[t] = 0.9 * lv[t - 1] + extra.normal(0, 0.25)
        spike = np.array(
            [
                (pd.Timestamp(d) >= pd.Timestamp("2020-02-28"))
                & (pd.Timestamp(d) <= pd.Timestamp("2020-05-29"))
                for d in dates
            ]
        )
        scale = np.exp(lv) * np.where(spike, 2.5, 1.0)
    ind = industry_of(ciks)
    rows = []
    for ti, d in enumerate(dates):
        g = pd.DataFrame({"date": d, "cik": ciks})
        g = g.merge(sig[sig["date"] == d][["cik", "signal"]], on="cik", how="left")
        s = g["signal"].fillna(0).to_numpy()
        for k in range(8):
            g[f"p{k}"] = 0.3 * s + rng.uniform(-0.5, 0.5, n_firms)
        for k in range(4):
            g[f"f{k}"] = rng.uniform(-0.5, 0.5, n_firms)
        fin = ciks % 7 == 0
        g.loc[fin, [f"f{k}" for k in range(4)]] = np.nan
        g["fwd"] = (
            mkt[d] * scale[ti] + issuer.to_numpy() + gamma * s + rng.normal(0, noise_sd, n_firms) * scale[ti]
        )
        if ind_shock is not None:
            g["fwd"] += ind_shock[ti, ind]
        g["label"] = g["fwd"]
        rows.append(g)
    return pd.concat(rows, ignore_index=True)


def b1b_world(
    seed: int,
    mode: str,
    n_firms: int = 300,
    effect: float = 0.25,
    firm_mean_sd: float = 0.35,
    mkt_sd: float = 0.06,
    industry_sd: float = 0.0,
    feature_issuer_sd: float = 0.0,
    feature_industry_sd: float = 0.0,
    gone_frac: float | None = None,
    link: pd.Series | None = None,
    link_rho: float = 0.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Daily returns and 10-K filings with a raw new-sentence share.

    Each firm's log volatility = firm mean + common market factor + AR(1) firm part. After each
    10-K a firm-specific volatility shift J (sd 0.3) applies to the next 63 sessions. ``mode``:
    zero (new share unrelated), positive (new share = effect * J + noise), negative (= -effect *
    J + noise), lagged (new share is a noisy cohort rank of the firm's volatility before the filing,
    which the HAR inputs already hold: strongly associated with the outcome, and sometimes
    significant against the linear HAR in sample because a rank is a nonlinear transform, but
    with no out-of-sample forecast value). In the lagged
    world firms share one mean volatility and there is no persistent market factor, so the HAR
    inputs hold everything the past says about the next 63 sessions; with a permanent firm mean,
    a cohort rank of past volatility would carry real extra information (it separates the firm
    part from the market part), which would make the world mislabelled.

    Validation knobs (defaults reproduce the original worlds): ``firm_mean_sd`` (persistent issuer
    volatility level), ``mkt_sd`` (market volatility swings), ``industry_sd`` (a persistent industry
    volatility factor), ``feature_issuer_sd`` / ``feature_industry_sd`` (a persistent firm or
    industry part of the new share, unrelated to the outcome), ``gone_frac`` (firms that stop
    trading), ``link`` / ``link_rho`` (the new share correlates at ``link_rho`` with a standardised
    value per 10-K accession, e.g. the B-1a similarity of the same filing)."""
    rng = np.random.default_rng(seed)
    extra = np.random.default_rng([seed, 13])
    T = len(SESSIONS)
    firm_mean = rng.normal(np.log(0.017), firm_mean_sd, n_firms)
    mkt = np.zeros(T)
    for t in range(1, T):
        mkt[t] = 0.985 * mkt[t - 1] + rng.normal(0, mkt_sd)
    if mode == "lagged":
        firm_mean[:] = np.log(0.017)
        mkt[:] = 0.0
    mkt[(SESSIONS >= "2020-03-01") & (SESSIONS <= "2020-05-31")] += 0.9  # a common crisis shock
    own = np.zeros((T, n_firms))
    for t in range(1, T):
        own[t] = 0.97 * own[t - 1] + rng.normal(0, 0.08, n_firms)
    logvol = firm_mean[None, :] + mkt[:, None] + own
    if industry_sd:
        indf = np.zeros((T, N_INDUSTRIES))
        for t in range(1, T):
            indf[t] = 0.985 * indf[t - 1] + extra.normal(0, industry_sd, N_INDUSTRIES)
        logvol += indf[:, industry_of(1000 + np.arange(n_firms))]
    f = _filings(rng, n_firms, years=range(2016, 2022))
    tenk = f[(f["base_form"] == "10-K") & ~f["is_amendment"]].copy()
    jumps = rng.normal(0, 0.3, len(tenk))
    col = {c: i for i, c in enumerate(1000 + np.arange(n_firms))}
    pos = SESSIONS.searchsorted(tenk["usable_session"].to_numpy())
    for p, c, j in zip(pos, tenk["cik"], jumps, strict=True):
        logvol[p + 1 : p + 64, col[c]] += j
    noise = rng.normal(0, 0.3, len(tenk))
    r = np.exp(logvol) * rng.standard_normal((T, n_firms))
    if mode == "positive":
        raw = effect * jumps / 0.3 + noise
    elif mode == "negative":
        raw = -effect * jumps / 0.3 + noise
    elif mode == "lagged":
        # the realised variance the HAR inputs already contain (22 sessions to the origin)
        prior = np.array(
            [
                np.log(np.mean(r[max(p - 21, 0) : p + 1, col[c]] ** 2))
                for p, c in zip(pos, tenk["cik"], strict=True)
            ]
        )
        raw = (prior - prior.mean()) / prior.std() + 0.3 * noise
    else:
        raw = noise
    if link is not None and link_rho:
        z = tenk["accession"].map(link).to_numpy(float)
        z = np.where(np.isfinite(z), z, extra.standard_normal(len(z)))
        raw = raw + 0.3 * link_rho * z - (1 - np.sqrt(1 - link_rho**2)) * noise
    if feature_issuer_sd:
        raw = (
            raw
            + tenk["cik"]
            .map(pd.Series(extra.normal(0, feature_issuer_sd, n_firms), index=1000 + np.arange(n_firms)))
            .to_numpy()
        )
    if feature_industry_sd:
        raw = raw + extra.normal(0, feature_industry_sd, N_INDUSTRIES)[industry_of(tenk["cik"].to_numpy())]
    f["new_share"] = np.nan
    f.loc[tenk.index, "new_share"] = raw
    returns = pd.DataFrame(r, index=SESSIONS, columns=1000 + np.arange(n_firms))
    k_gone = max(1, n_firms // 50) if gone_frac is None else max(1, round(gone_frac * n_firms))
    gone = rng.choice(n_firms, size=k_gone, replace=False)  # some firms stop trading
    for g in gone:
        returns.iloc[int(rng.integers(T // 2, T)) :, g] = np.nan
    return f, returns
