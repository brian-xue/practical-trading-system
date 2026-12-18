"""C-1 primary family: event valuation, joint max-t inference and the calendar-time portfolio.

Pre-registration: ``docs/prereg/C1_PRIMARY_FAMILY.md``. This module is pure (no file or network
access); ``scripts/c1_primary.py`` builds its inputs and refuses real returns until the
pre-registration is frozen. Every piece is tested on synthetic data (``tests/test_c1_event.py``).

Pieces, in the order the run uses them:

``value_events``        per-event abnormal return from the entry open to the valuation point, by
                        exit class (exit bar, ticker change, late exit, stopped trading).
``position_paths``      daily hedged returns of each entered position, for the portfolio.
``joint_maxt``          studentized circular block bootstrap of calendar months, both hypotheses
                        resampled together; max-t family-wise p-values, Holm check, simultaneous
                        and marginal intervals, TOST on the studentized 90% interval.
``clustered_t``         issuer, month and two-way clustered t statistics (sensitivity).
``calendar_portfolio``  equal-notional, SPY-hedged daily portfolio under a PREDETERMINED
                        direction, with costs, break-even cost, turnover and drawdown.
``analytical_power``    planning power table and the chance of passing TOST (no data).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats

WINDOW = 21
LATE_EXIT_SESSIONS = 10
MARGIN = 0.005  # economic margin and TOST margin, 21-session abnormal return
ALPHA = 0.05
DIRECTIONS = {"long_event": 1.0, "short_event": -1.0}


# ----------------------------------------------------------------------------- valuation


@dataclass(frozen=True)
class Prices:
    """Session-indexed panels (rows: sessions, columns: symbols) cut at the end of discovery."""

    open: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame | None = None

    def __post_init__(self) -> None:
        if not self.open.index.equals(self.close.index):
            raise ValueError("open and close must share the session index")


def _first_valid_after(s: pd.Series, start: int, stop: int) -> int | None:
    v = s.iloc[start:stop].to_numpy()
    ok = np.flatnonzero(np.isfinite(v) & (v > 0))
    return start + int(ok[0]) if len(ok) else None


def _last_valid_through(s: pd.Series, start: int, stop: int) -> int | None:
    v = s.iloc[start : stop + 1].to_numpy()
    ok = np.flatnonzero(np.isfinite(v) & (v > 0))
    return start + int(ok[-1]) if len(ok) else None


def value_events(
    events: pd.DataFrame,
    px: Prices,
    bench: Prices,
    delisting_return: dict[str, float] | None = None,
    *,
    window: int = WINDOW,
    late: int = LATE_EXIT_SESSIONS,
) -> pd.DataFrame:
    """Abnormal return of each entered event.

    ``events`` columns: event_id, hypothesis, issuer, symbol (entered), successors (list of other
    symbols of the same issuer, may be empty), entry (Timestamp of the entry session).

    Valuation (pre-registration section 3), with P0 the stock open and B0 the SPY open at entry:
      exit_bar                close on the scheduled exit session x = entry + window - 1;
      ticker_change_followed  last close of the entered symbol, carried at the successor's
                              return from that session to x (valuation approximation);
      late_exit_gap           first close within ``late`` sessions after x, SPY at the same session;
      stopped_trading         last close times (1 + delisting return for the symbol); the proceeds
                              earn SPY afterwards, so the abnormal return stops accruing at the
                              last close.
    AR = stock return - SPY return over the same interval. Events are never dropped for their
    outcome; an event without an entry open is an input error (entry eligibility is ex ante).
    """
    delisting_return = delisting_return or {}
    idx = px.close.index
    pos = {d: i for i, d in enumerate(idx)}
    rows = []
    for e in events.itertuples(index=False):
        i0 = pos.get(pd.Timestamp(e.entry))
        if i0 is None:
            raise ValueError(f"{e.event_id}: entry session not in the price index")
        sym = e.symbol
        p0 = float(px.open.at[idx[i0], sym]) if sym in px.open else float("nan")
        b0 = float(bench.open.iloc[i0, 0])
        if not (np.isfinite(p0) and p0 > 0):
            raise ValueError(f"{e.event_id}: no entry open; entry eligibility must be decided ex ante")
        x = i0 + window - 1
        if x >= len(idx):
            raise ValueError(f"{e.event_id}: scheduled exit is past the price index (locked period?)")
        c = px.close[sym]
        cls, v_idx, p1, delist = None, None, None, 0.0
        if np.isfinite(c.iloc[x]) and c.iloc[x] > 0:
            cls, v_idx, p1 = "exit_bar", x, float(c.iloc[x])
        else:
            last = _last_valid_through(c, i0, x)
            for s2 in list(getattr(e, "successors", []) or []):
                if s2 not in px.close:
                    continue
                c2 = px.close[s2]
                if np.isfinite(c2.iloc[x]) and c2.iloc[x] > 0:
                    link = _first_valid_after(c2, last, x + 1) if last is not None else None
                    if link is not None and last is not None:
                        cls, v_idx = "ticker_change_followed", x
                        p1 = float(c.iloc[last]) * float(c2.iloc[x]) / float(c2.iloc[link])
                        break
            if cls is None:
                j = _first_valid_after(c, x + 1, min(x + 1 + late, len(idx)))
                if j is not None:
                    cls, v_idx, p1 = "late_exit_gap", j, float(c.iloc[j])
                else:
                    last = last if last is not None else i0
                    delist = float(delisting_return.get(sym, 0.0))
                    cls, v_idx = "stopped_trading", last
                    p1 = (
                        float(c.iloc[last]) * (1.0 + delist)
                        if np.isfinite(c.iloc[last])
                        else p0 * (1 + delist)
                    )
        b1 = float(bench.close.iloc[v_idx, 0])
        r, rb = p1 / p0 - 1.0, b1 / b0 - 1.0
        rows.append(
            {
                "event_id": e.event_id,
                "hypothesis": e.hypothesis,
                "issuer": e.issuer,
                "symbol": sym,
                "entry": idx[i0],
                "month": idx[i0].to_period("M"),
                "scheduled_exit": idx[x],
                "valuation_session": idx[v_idx],
                "exit_class": cls,
                "delisting_return": delist,
                "stock_return": r,
                "bench_return": rb,
                "ar": r - rb,
            }
        )
    return pd.DataFrame(rows)


def position_paths(valued: pd.DataFrame, px: Prices, bench: Prices, events: pd.DataFrame) -> pd.DataFrame:
    """Daily hedged (stock minus SPY) returns of each position, long direction, sessions from
    entry to the scheduled exit (or the valuation session for a late exit). Day one runs open to
    close; a stopped position earns zero abnormal after its last close (its delisting return is
    booked on that day); gaps carry the last close forward. Long format: event_id, session,
    hedged, entering (bool), exiting (bool)."""
    idx = px.close.index
    pos = {d: i for i, d in enumerate(idx)}
    succ = events.set_index("event_id")["successors"].to_dict() if "successors" in events else {}
    bo, bc = bench.open.iloc[:, 0].to_numpy(float), bench.close.iloc[:, 0].to_numpy(float)
    out = []
    for v in valued.itertuples(index=False):
        i0, x, vi = pos[v.entry], pos[v.scheduled_exit], pos[v.valuation_session]
        end = max(x, vi)
        c = px.close[v.symbol].to_numpy(float)
        val = np.full(end - i0 + 1, np.nan)
        stop_at = vi if v.exit_class == "stopped_trading" else None
        for k, i in enumerate(range(i0, end + 1)):
            if stop_at is not None and i > stop_at:
                break
            val[k] = c[i] if np.isfinite(c[i]) and c[i] > 0 else np.nan
        if v.exit_class == "ticker_change_followed":
            for s2 in succ.get(v.event_id, []) or []:
                c2 = px.close[s2].to_numpy(float) if s2 in px.close else None
                if c2 is None or not (np.isfinite(c2[x]) and c2[x] > 0):
                    continue
                last = int(np.flatnonzero(np.isfinite(val))[-1]) + i0
                link = next(j for j in range(last, x + 1) if np.isfinite(c2[j]) and c2[j] > 0)
                scale = c[last] / c2[link]
                for i in range(link, x + 1):
                    if np.isfinite(c2[i]) and c2[i] > 0:
                        val[i - i0] = c2[i] * scale
                break
        filled = pd.Series(val).ffill().to_numpy(copy=True)
        if stop_at is not None:
            k = stop_at - i0
            filled[k] = filled[k] * (1.0 + v.delisting_return)
        p0 = float(px.open.at[v.entry, v.symbol])
        prev_s, prev_b = p0, bo[i0]
        for k, i in enumerate(range(i0, end + 1)):
            if stop_at is not None and i > stop_at:
                hedged = 0.0
            else:
                s_now = filled[k]
                rs = s_now / prev_s - 1.0
                rb = bc[i] / prev_b - 1.0
                hedged = rs - rb
                prev_s = s_now
            prev_b = bc[i]
            out.append(
                {
                    "event_id": v.event_id,
                    "hypothesis": v.hypothesis,
                    "session": idx[i],
                    "hedged": hedged,
                    "entering": i == i0,
                    "exiting": i == end,
                }
            )
    return pd.DataFrame(out)


# ----------------------------------------------------------------------------- inference


def month_clustered_se(values: np.ndarray, months: np.ndarray) -> float:
    """Standard error of the mean with errors clustered by calendar month."""
    n = len(values)
    if n < 2:
        return float("nan")
    m = values.mean()
    df = pd.DataFrame({"g": months, "u": values - m})
    s = df.groupby("g")["u"].sum().to_numpy()
    g = len(s)
    adj = g / (g - 1) if g > 1 else 1.0
    return float(math.sqrt(adj * (s**2).sum()) / n)


def clustered_t(ar: pd.DataFrame) -> dict:
    """t of the mean abnormal return with issuer, month and two-way (issuer and month,
    Cameron-Gelbach-Miller) clustered errors; Bonferroni-adjusted two-sided p for k = 2 is added
    by the caller."""
    y = ar["ar"].to_numpy(float)
    n = len(y)
    m = y.mean()
    u = y - m

    def v(groups) -> float:
        s = pd.Series(u).groupby(groups).sum().to_numpy()
        g = len(s)
        return (g / (g - 1) if g > 1 else 1.0) * float((s**2).sum()) / n**2

    vi = v(ar["issuer"].astype(str).to_numpy())
    vm = v(ar["month"].astype(str).to_numpy())
    vim = v((ar["issuer"].astype(str) + "|" + ar["month"].astype(str)).to_numpy())
    v2 = vi + vm - vim
    if v2 <= 0:
        v2 = max(vi, vm)
    out = {"mean": m, "n": n}
    for name, var in (("issuer", vi), ("month", vm), ("two_way", v2)):
        se = math.sqrt(var)
        t = m / se if se > 0 else float("nan")
        out[name] = {"se": se, "t": t, "p_two_sided": float(2 * stats.norm.sf(abs(t)))}
    return out


@dataclass
class MaxTResult:
    hypotheses: list[str]
    estimate: dict[str, float]
    se: dict[str, float]
    t: dict[str, float]
    crit_maxt: float
    p_maxt: dict[str, float]
    p_marginal: dict[str, float]
    p_holm: dict[str, float]
    ci_simultaneous: dict[str, tuple[float, float]]
    ci_marginal: dict[str, tuple[float, float]]
    ci90_studentized: dict[str, tuple[float, float]]
    tost_equivalent: dict[str, bool]
    lower_bound_above_margin: dict[str, bool]
    draws: int
    block_months: int
    seed: int
    t_star_sd: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def holm(p: dict[str, float]) -> dict[str, float]:
    keys = sorted(p, key=lambda k: p[k])
    m = len(keys)
    out, running = {}, 0.0
    for r, k in enumerate(keys):
        running = max(running, min(1.0, (m - r) * p[k]))
        out[k] = running
    return out


def _two_way_var(
    y: np.ndarray, iss: np.ndarray, grp: np.ndarray, n_iss: int, n_grp: int
) -> tuple[float, float]:
    """(two-way, month-only) clustered variance of the mean: issuer codes ``iss`` in
    [0, n_iss), month (or drawn month instance) codes ``grp`` in [0, n_grp)."""
    n = len(y)
    u = y - y.mean()

    def part(codes: np.ndarray, size: int) -> float:
        s = np.bincount(codes, weights=u, minlength=size)
        g = int(np.count_nonzero(np.bincount(codes, minlength=size)))
        return (g / (g - 1) if g > 1 else 1.0) * float((s**2).sum()) / n**2

    vi = part(iss, n_iss)
    vm = part(grp, n_grp)
    vim = part(iss * n_grp + grp, n_iss * n_grp)
    v2 = vi + vm - vim
    return (v2 if v2 > 0 else max(vi, vm)), vm


def joint_maxt(
    ar: pd.DataFrame,
    *,
    months: pd.PeriodIndex | None = None,
    block_months: int = 3,
    draws: int = 10_000,
    seed: int = 20261218,
    margin: float = MARGIN,
    alpha: float = ALPHA,
) -> MaxTResult:
    """Studentized circular block bootstrap over calendar months, hypotheses resampled jointly.

    ``ar`` columns: hypothesis, month (Period M), issuer, ar. The sample months (``months``,
    default the span of the data) are cut into a circle; each draw picks ceil(M / block) block
    starts uniformly and takes, for every hypothesis at once, all events of the chosen months
    (with multiplicity). Shared months therefore carry both families' events together, which
    keeps their dependence. For each draw and hypothesis t* = (mean* - mean) / se*, with se* the
    same standard error computed on the draw: centring at the sample mean imposes the joint null
    on the bootstrap distribution of t (Romano and Wolf 2005), so the 95% quantile of max |t*|
    is the family-wise critical value.

    The standard error is month-clustered, in the sample and in every draw. Calendar blocks cannot
    see an issuer's persistent component across distant blocks, and studentizing the draws by an
    issuer-clustered error does not repair that (a drawn month that appears twice is counted as
    the same issuer cluster, which inflates se* and makes the test too liberal). Issuer
    persistence is handled by ``two_way_maxt`` and the decision rule of the pre-registration,
    section 5, which requires both procedures to agree."""
    hyps = sorted(ar["hypothesis"].unique())
    if months is None:
        lo, hi = ar["month"].min(), ar["month"].max()
        months = pd.period_range(lo, hi, freq="M")
    mpos = {m: i for i, m in enumerate(months)}
    M = len(months)
    nb = math.ceil(M / block_months)
    codes = {v: i for i, v in enumerate(pd.unique(ar["issuer"].astype(str)))}
    n_iss = len(codes)
    prep, est, se, t = {}, {}, {}, {}
    for h in hyps:
        g = ar[ar["hypothesis"] == h]
        mi = g["month"].map(mpos)
        if mi.isna().any():
            raise ValueError("an event month lies outside the sample months")
        order = np.argsort(mi.to_numpy(int), kind="stable")
        y = g["ar"].to_numpy(float)[order]
        mo = mi.to_numpy(int)[order]
        iss = g["issuer"].astype(str).map(codes).to_numpy(int)[order]
        cnt = np.bincount(mo, minlength=M)
        first = np.concatenate([[0], np.cumsum(cnt)[:-1]])
        prep[h] = (y, iss, cnt, first)
        est[h] = float(y.mean())
        _v2, vm = _two_way_var(y, iss, mo, n_iss, M)
        se[h] = math.sqrt(vm)
        t[h] = est[h] / se[h]
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, M, size=(draws, nb))
    offs = np.arange(block_months)
    tstar = {h: np.empty(draws) for h in hyps}
    for d in range(draws):
        sel = ((starts[d][:, None] + offs[None, :]) % M).ravel()[:M]
        for h in hyps:
            y, iss, cnt, first = prep[h]
            c = cnt[sel]
            n = int(c.sum())
            if n < 2:
                tstar[h][d] = 0.0
                continue
            inst = np.repeat(np.arange(M), c)  # drawn month instance of each event
            within = np.arange(n) - np.repeat(np.cumsum(c) - c, c)
            idx = np.repeat(first[sel], c) + within
            yy = y[idx]
            _v2, var = _two_way_var(yy, iss[idx], inst, n_iss, M)
            tstar[h][d] = (yy.mean() - est[h]) / math.sqrt(var) if var > 0 else 0.0
    T = np.column_stack([tstar[h] for h in hyps])
    maxabs = np.abs(T).max(axis=1)
    crit = float(np.quantile(maxabs, 1 - alpha))
    p_maxt = {h: float((1 + (maxabs >= abs(t[h])).sum()) / (draws + 1)) for h in hyps}
    p_marg = {h: float((1 + (np.abs(tstar[h]) >= abs(t[h])).sum()) / (draws + 1)) for h in hyps}
    ci_sim, ci_marg, ci90, tost, above = {}, {}, {}, {}, {}
    for h in hyps:
        q = np.quantile(tstar[h], [alpha / 2, 1 - alpha / 2, alpha, 1 - alpha])
        ci_sim[h] = (est[h] - crit * se[h], est[h] + crit * se[h])
        ci_marg[h] = (est[h] - q[1] * se[h], est[h] - q[0] * se[h])
        ci90[h] = (est[h] - q[3] * se[h], est[h] - q[2] * se[h])
        tost[h] = bool(ci90[h][0] > -margin and ci90[h][1] < margin)
        lo, hi = ci_sim[h]
        above[h] = bool(lo > margin or hi < -margin)
    return MaxTResult(
        hypotheses=hyps,
        estimate=est,
        se=se,
        t=t,
        crit_maxt=crit,
        p_maxt=p_maxt,
        p_marginal=p_marg,
        p_holm=holm(p_marg),
        ci_simultaneous=ci_sim,
        ci_marginal=ci_marg,
        ci90_studentized=ci90,
        tost_equivalent=tost,
        lower_bound_above_margin=above,
        draws=draws,
        block_months=block_months,
        seed=seed,
        t_star_sd={h: float(np.std(tstar[h])) for h in hyps},
    )


def two_way_maxt(ar: pd.DataFrame, *, alpha: float = ALPHA) -> dict:
    """Analytical max-t with issuer and month two-way clustered errors (sensitivity leg).

    Both hypotheses' mean scores are stacked; the 2 x 2 covariance of the two means is
    V_issuer + V_month - V_issuer_x_month (Cameron, Gelbach and Miller 2011), so shared issuers
    and shared months enter the cross-covariance. The family-wise critical value is the c with
    P(max |Z_h| <= c) = 1 - alpha for Z bivariate normal with that correlation; adjusted
    p_h = P(max |Z| >= |t_h|)."""
    hyps = sorted(ar["hypothesis"].unique())
    k = len(hyps)
    iss = ar["issuer"].astype(str).to_numpy()
    mon = ar["month"].astype(str).to_numpy()
    both = np.char.add(np.char.add(iss.astype(str), "|"), mon.astype(str))
    means, scores = {}, np.zeros((len(ar), k))
    for j, h in enumerate(hyps):
        mask = (ar["hypothesis"] == h).to_numpy()
        y = ar["ar"].to_numpy(float)
        means[h] = float(y[mask].mean())
        scores[mask, j] = (y[mask] - means[h]) / mask.sum()

    def cov(groups: np.ndarray) -> np.ndarray:
        _, inv = np.unique(groups, return_inverse=True)
        g = inv.max() + 1
        s = np.zeros((g, k))
        np.add.at(s, inv, scores)
        return (g / (g - 1) if g > 1 else 1.0) * s.T @ s

    V = cov(iss) + cov(mon) - cov(both)
    d = np.diag(V).copy()
    if (d <= 0).any():
        V = np.maximum(cov(iss), cov(mon))
        d = np.diag(V).copy()
    se = np.sqrt(d)
    R = V / np.outer(se, se)
    t = {h: means[h] / se[j] for j, h in enumerate(hyps)}
    mvn = stats.multivariate_normal(mean=np.zeros(k), cov=R, allow_singular=True)

    def p_max_le(c: float) -> float:
        return float(mvn.cdf(np.full(k, c), lower_limit=np.full(k, -c)))

    from scipy.optimize import brentq

    crit = float(brentq(lambda c: p_max_le(c) - (1 - alpha), 0.5, 10.0))
    return {
        "hypotheses": hyps,
        "estimate": means,
        "se": {h: float(se[j]) for j, h in enumerate(hyps)},
        "t": t,
        "correlation": float(R[0, 1]) if k == 2 else None,
        "crit_maxt": crit,
        "p_maxt": {h: float(1 - p_max_le(abs(t[h]))) for h in hyps},
        "ci_simultaneous": {
            h: (means[h] - crit * float(se[j]), means[h] + crit * float(se[j])) for j, h in enumerate(hyps)
        },
    }


def decide(boot: MaxTResult, tw: dict, *, alpha: float = ALPHA, margin: float = MARGIN) -> dict:
    """The registered decision per hypothesis (pre-registration, sections 5 and 6).

    A statistical effect is established only when the bootstrap max-t AND the two-way clustered
    max-t both give adjusted p < alpha with the same sign; when exactly one does, the result is
    "not established (procedures disagree)". Equivalence needs the bootstrap 90% interval AND the
    two-way 90% interval inside +/- margin."""
    z90 = stats.norm.ppf(1 - alpha)
    out = {}
    for h in boot.hypotheses:
        b_rej = boot.p_maxt[h] < alpha
        w_rej = tw["p_maxt"][h] < alpha
        same_sign = np.sign(boot.estimate[h]) == np.sign(tw["estimate"][h])
        est = boot.estimate[h]
        lo_w, hi_w = est - z90 * tw["se"][h], est + z90 * tw["se"][h]
        tost = bool(boot.tost_equivalent[h] and lo_w > -margin and hi_w < margin)
        if b_rej and w_rej and same_sign:
            stat = "established"
        elif b_rej or w_rej:
            stat = "not_established_procedures_disagree"
        else:
            stat = "not_established"
        lo_b, hi_b = boot.ci_simultaneous[h]
        lo_t, hi_t = tw["ci_simultaneous"][h]
        beyond = bool((min(lo_b, lo_t) > margin) or (max(hi_b, hi_t) < -margin))
        if stat == "established" and abs(est) >= margin:
            level = "level_2_economic_magnitude" + (
                "_interval_beyond_margin" if beyond else "_point_estimate_only"
            )
        elif stat == "established":
            level = "level_1_effect_below_margin"
        else:
            level = "none"
        outcome = (
            "continue" if level.startswith("level_2") else ("reject_equivalent" if tost else "inconclusive")
        )
        if stat == "established" and not level.startswith("level_2"):
            outcome = "detected_below_margin"
        out[h] = {
            "statistical": stat,
            "evidence_level": level,
            "tost_equivalent_both": tost,
            "outcome": outcome,
        }
    return out


# ----------------------------------------------------------------------------- portfolio


@dataclass(frozen=True)
class Costs:
    """Per side, as a fraction of the position's notional (pre-registration section 6)."""

    stock_half_spread: float = 0.0003
    impact_coef: float = 0.1  # square-root impact: coef * daily vol * sqrt(shares / ADV)
    spy_side: float = 0.0001
    borrow_annual: float = 0.003  # on the short leg
    notional: float = 25_000.0
    flat_stock_side: float | None = None  # stress: replaces spread and impact when set


def side_costs(valued: pd.DataFrame, px: Prices, costs: Costs, *, adv_sessions: int = 20) -> pd.Series:
    """Stock-leg cost per side for each event (fraction of notional)."""
    if costs.flat_stock_side is not None:
        return pd.Series(costs.flat_stock_side, index=valued["event_id"])
    out = {}
    idx = px.close.index
    pos = {d: i for i, d in enumerate(idx)}
    for v in valued.itertuples(index=False):
        i0 = pos[v.entry]
        lo = max(0, i0 - adv_sessions)
        c = px.close[v.symbol].iloc[lo:i0]
        impact = 0.0
        if px.volume is not None and v.symbol in px.volume and len(c.dropna()) > 5:
            vol_sh = px.volume[v.symbol].iloc[lo:i0]
            adv = float((vol_sh * c).dropna().mean())
            sig = float(c.pct_change().std())
            if adv > 0 and np.isfinite(sig):
                impact = costs.impact_coef * sig * math.sqrt(costs.notional / adv)
        out[v.event_id] = costs.stock_half_spread + impact
    return pd.Series(out)


def calendar_portfolio(
    paths: pd.DataFrame,
    stock_side: pd.Series,
    direction: str,
    costs: Costs = Costs(),
    *,
    nw_lag: int = 3,
) -> dict:
    """Equal-notional SPY-hedged portfolio of one hypothesis under a predetermined direction.

    Daily return = mean over open positions of direction x hedged return, less costs on entry
    and exit days (stock side + SPY side per position traded) and daily borrow on the short leg,
    each divided by the number of open positions. Monthly returns compound daily ones. Reports
    gross and net monthly means with Newey-West t, break-even stock cost per side, annual
    turnover and maximum drawdown."""
    if direction not in DIRECTIONS:
        raise ValueError(f"direction must be one of {sorted(DIRECTIONS)}")
    sgn = DIRECTIONS[direction]
    p = paths.copy()
    p["ret"] = sgn * p["hedged"]
    p["sides"] = p["entering"].astype(int) + p["exiting"].astype(int)
    p["stock_cost"] = p["sides"] * p["event_id"].map(stock_side).fillna(0.0)
    p["spy_cost"] = p["sides"] * costs.spy_side
    p["borrow"] = costs.borrow_annual / 252.0
    g = p.groupby("session")
    n_open = g.size()
    gross = g["ret"].mean()
    stock_c = g["stock_cost"].sum() / n_open
    other_c = (g["spy_cost"].sum() + g["borrow"].sum()) / n_open
    sides_per = g["sides"].sum() / n_open
    net = gross - stock_c - other_c
    from pts import evaluate as ev

    def monthly(x: pd.Series) -> pd.Series:
        x.index = pd.to_datetime(x.index)
        return (1 + x).groupby(x.index.to_period("M")).prod() - 1

    mg, mn = monthly(gross.copy()), monthly(net.copy())
    s_g, s_n = ev.nw_mean(mg, nw_lag), ev.nw_mean(mn, nw_lag)
    denom = float(sides_per.mean())
    be = float((gross.mean() - other_c.mean()) / denom) if denom > 0 else None
    cum = (1 + net).cumprod()
    dd = float((cum / cum.cummax() - 1).min())
    turnover = float(252 * sides_per.mean() / 2)
    return {
        "direction": direction,
        "sessions": len(gross),
        "mean_open_positions": float(n_open.mean()),
        "gross_monthly": s_g,
        "net_monthly": s_n,
        "net_passes_nw_t_2": bool(s_n["t"] is not None and s_n["t"] >= 2.0),
        "break_even_stock_cost_per_side": be,
        "annual_turnover_one_way": turnover,
        "max_drawdown_net": dd,
        "mean_daily_cost": float((stock_c + other_c).mean()),
    }


def direction_selected_diagnostic(estimate: float, long_res: dict, short_res: dict) -> dict:
    """In-sample direction chosen from the full-sample sign of the estimate (Brian's item 3B).

    sign(mean) x mean = |mean|, so this is biased upward and is NOT independent evidence of
    profitability; it is reported only as an economic feasibility diagnostic, and a direction
    chosen this way is frozen before any prospective evaluation (item 3D)."""
    chosen = "long_event" if estimate >= 0 else "short_event"
    res = long_res if chosen == "long_event" else short_res
    return {
        "chosen_direction": chosen,
        "selected_from_full_sample": True,
        "independent_evidence_of_profitability": False,
        "label": "in-sample economic feasibility diagnostic (direction chosen on the same data)",
        "net_monthly": res["net_monthly"],
        "break_even_stock_cost_per_side": res["break_even_stock_cost_per_side"],
    }


# ----------------------------------------------------------------------------- planning


def analytical_power(
    n: int,
    effects: tuple[float, ...] = (0.0025, 0.005, 0.0075, 0.01),
    *,
    sigma: float = 0.08,
    allowance: float = 1.5,
    k: int = 2,
    alpha: float = ALPHA,
    margin: float = MARGIN,
) -> dict:
    """Normal-approximation planning numbers for one hypothesis (no data read).

    se = sigma x allowance / sqrt(n). Power to reject zero at family level alpha with Bonferroni
    over k (a conservative stand-in for max-t), chance that the simultaneous interval lies wholly
    beyond the margin, and the chance of passing TOST (90% interval inside +/- margin) when the
    true effect is zero."""
    se = sigma * allowance / math.sqrt(n)
    z = stats.norm.ppf(1 - alpha / (2 * k))
    zt = stats.norm.ppf(1 - alpha)
    rows = {}
    for d in effects:
        mu = d / se
        rows[f"{d:.4f}"] = {
            "power_reject_zero": float(stats.norm.sf(z - mu) + stats.norm.cdf(-z - mu)),
            "prob_interval_beyond_margin": float(stats.norm.sf(margin / se + z - mu)),
        }
    c = margin / se - zt
    p_tost0 = float(max(0.0, 2 * stats.norm.cdf(c) - 1)) if c > 0 else 0.0
    return {
        "n": n,
        "se": se,
        "sigma": sigma,
        "allowance": allowance,
        "k": k,
        "critical_z": float(z),
        "by_true_effect": rows,
        "prob_tost_pass_at_zero": p_tost0,
    }
